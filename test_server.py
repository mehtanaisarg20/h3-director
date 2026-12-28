import asyncio
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import types
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('h3server', HERE / 'server.py')
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.old_state = server.STATE
        server.STATE = Path(self.temp.name)
        self.addCleanup(setattr, server, 'STATE', self.old_state)

    def test_compile_and_validate(self):
        draft = server.h3_prepare([server.Shot(action='A bird walks.', dialogue='1: Hello', speaker1='Bird'),
                                   server.Shot(action='It stops.', sound='N/A')], cast='A blue bird')
        self.assertIn('Bird says (S1)', draft['prompts'][0])
        self.assertIn('<Picture 1>', draft['prompts'][1])
        self.assertIn('overall_soundscape: N/A', draft['prompts'][1])
        self.assertFalse((server.STATE / 'jobs').exists())
        with self.assertRaises(ValueError):
            server.h3_prepare([server.Shot(action='Walk', seconds=6)])
        with self.assertRaises(ValueError):
            server.h3_prepare([server.Shot(action='Walk', dialogue='hello')])

    def test_save_editable_project(self):
        folder = server.STATE / 'exports'
        draft_id = 'a' * 32
        draft = server.STATE / 'drafts' / (draft_id + '.json')
        draft.parent.mkdir()
        plan = {'model': 'h3', 'shots': [{'action': 'Wave', 'mode': 'image', 'image': 'private',
                                        'sheetIds': ['a'], 'h3': {'lines': '1: Hello'}}],
                'characterSheet': {'id': 'a', 'image': 'private'}, 'h3Loras': [{'file': 'style', 'weight': .8}]}
        draft.write_text(json.dumps(plan))
        with patch.dict(os.environ, H3_PROJECTS_DIR=str(folder)), patch.object(server, 'director_url') as launch:
            receipt = server.h3_save(draft_id, '../../Bird')
            path = Path(receipt['project_path'])
            self.assertEqual(path.parent, folder)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(path.read_text()), plan)
            self.assertNotIn('private', json.dumps(receipt))
            path.write_text('{}')
            other = Path(server.h3_save(draft_id, '../../Bird')['project_path'])
            self.assertEqual(path.read_text(), '{}')
            self.assertEqual(json.loads(other.read_text()), plan)
            with self.assertRaises(ValueError):
                server.h3_save('../draft')
            with self.assertRaises(ValueError):
                server.h3_save('b' * 32)
            launch.assert_not_called()
            self.assertFalse((server.STATE / 'jobs').exists())

    def test_mcp_discovery(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        async def check():
            params = StdioServerParameters(command=str(HERE / '.venv/bin/python'), args=[str(HERE / 'server.py')])
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    self.assertEqual({t.name for t in tools.tools}, {'h3_options', 'h3_prepare', 'h3_save', 'h3_render', 'h3_status'})
        asyncio.run(check())


if __name__ == '__main__':
    unittest.main()
