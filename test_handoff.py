import importlib.util
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('bridge', HERE / 'server.py')
bridge = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bridge)

class HandoffTest(unittest.TestCase):
    def test_submit_and_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'drafts').mkdir()
            draft = 'a' * 32
            (root / 'drafts' / (draft + '.json')).write_text(json.dumps({'shots':[{'action':'A bird walks'}]}))
            calls = []
            def fake_request(url, path, payload=None):
                calls.append((path, payload))
                return {'job': 7, 'state':'running'}
            with patch.object(bridge, 'STATE', root), patch.object(bridge, 'director_url', return_value='http://127.0.0.1:1234/'), patch.object(bridge, 'request_director', side_effect=fake_request):
                first = bridge.h3_render(draft)
                second = bridge.h3_render(draft)
                self.assertEqual(first['job_id'], second['job_id'])
                self.assertEqual(sum(path == 'render' for path, _ in calls), 1)
                self.assertTrue(next(payload for path,payload in calls if path == 'render')['handoff'])
                self.assertEqual(bridge.h3_status(draft)['job'], 7)

if __name__ == '__main__': unittest.main()
