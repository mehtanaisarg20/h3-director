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

    def test_mcp_discovery(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        async def check():
            params = StdioServerParameters(command=str(HERE / '.venv/bin/python'), args=[str(HERE / 'server.py')])
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    self.assertEqual({t.name for t in tools.tools}, {'h3_options', 'h3_prepare', 'h3_render', 'h3_status'})
        asyncio.run(check())


if __name__ == '__main__':
    unittest.main()
