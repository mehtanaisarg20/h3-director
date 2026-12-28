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

    def test_submission_duplicate_and_status(self):
        draft = server.h3_prepare([server.Shot(action='A bird walks.')])
        class Process:
            pid = os.getpid()
        with patch.object(server.subprocess, 'Popen', return_value=Process()) as popen:
            job = server.h3_render(draft['draft_id'])
            again = server.h3_render(draft['draft_id'])
            self.assertEqual(job['job_id'], again['job_id'])
            self.assertEqual(popen.call_count, 1)
        status = server.h3_status(job['job_id'])
        self.assertEqual(status['state'], 'running')
        status.update(state='complete', output='/tmp/video.mp4')
        (server.STATE / 'jobs' / (job['job_id'] + '.json')).write_text(json.dumps(status))
        self.assertEqual(server.h3_status(job['job_id'])['output'], '/tmp/video.mp4')
        with self.assertRaises(ValueError):
            server.h3_status('../invalid')

    def test_worker_progress_and_failure(self):
        import worker
        draft = server.STATE / 'draft.json'
        draft.write_text(json.dumps({'shots': [{}]}))
        status = server.STATE / 'jobs' / 'job.json'
        status.parent.mkdir()
        status.write_text(json.dumps({'state': 'running', 'pid': os.getpid()}))
        def render(plan, count, root, budget, report):
            report(shot=1, stage='Rendering')
            self.assertEqual(json.loads(status.read_text())['shot'], 1)
            report(output='/tmp/finished.mp4')
        with patch.dict(sys.modules, {'director': types.SimpleNamespace(render=render)}), \
             patch.object(sys, 'argv', ['worker.py', 'render', str(status), str(draft)]), \
             patch.object(worker, 'DIRECTOR', server.STATE):
            worker.main()
        self.assertEqual(json.loads(status.read_text())['state'], 'complete')
        def fail(*args):
            raise RuntimeError('simulated failure')
        with patch.dict(sys.modules, {'director': types.SimpleNamespace(render=fail)}), \
             patch.object(sys, 'argv', ['worker.py', 'render', str(status), str(draft)]), \
             patch.object(worker, 'DIRECTOR', server.STATE), \
             patch('traceback.print_exc'):
            worker.main()
        self.assertEqual(json.loads(status.read_text())['error'], 'simulated failure')

    def test_mcp_discovery(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        async def check():
            params = StdioServerParameters(command=str(HERE / '.venv/bin/python'), args=[str(HERE / 'server.py')])
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    tools = await session.list_tools()
                    self.assertEqual({t.name for t in tools.tools}, {'h3_prepare', 'h3_render', 'h3_status'})
        asyncio.run(check())


if __name__ == '__main__':
    unittest.main()
