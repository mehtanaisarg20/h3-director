import base64
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import worker
import h3_loras
import character_sheet

class ReferenceTests(unittest.TestCase):
    def test_compiled_references_and_loras(self):
        with tempfile.TemporaryDirectory() as tmp:
            asset = Path(tmp) / 'ref.safetensors'
            asset.touch()
            image = io.BytesIO()
            Image.new('RGB', (4, 4), 'red').save(image, format='PNG')
            data = 'data:image/png;base64,' + base64.b64encode(image.getvalue()).decode()
            shots = [dict(action='walk', camera='', mode='image', image=data, seconds=5),
                     dict(action='stop', camera='', mode='continue', seconds=5, omitSheet=True, sheetIds=[])]
            plan = dict(shots=shots, cast='', setting='', model='h3', characterSheet=dict(id='a', name='A', image=data, identity='red coat', visual=True), requestedLoras=[dict(name='style',weight=.8,fade_on_sheet=False)],h3SheetLoraPercent=50)
            with patch.dict(character_sheet.ASSETS, {'h3': asset}), patch.object(h3_loras, 'available', return_value=['/models/style.safetensors']):
                result = worker.compile_prompts(plan)
            self.assertIn('subject_definitions:', result['prompts'][0])
            self.assertNotIn('subject_definitions:', result['prompts'][1])
            self.assertEqual(result['effective_loras'][0][0]['weight'], .4)
            self.assertEqual(result['effective_loras'][1][0]['weight'], .8)
            self.assertIn('<Picture 1>', result['prompts'][0])

    def test_missing_lora_rejected(self):
        plan = dict(shots=[], cast='', setting='', model='h3', requestedLoras=[dict(name='missing',weight=1,fade_on_sheet=False)], h3SheetLoraPercent=50)
        with patch.object(h3_loras,'available',return_value=[]), self.assertRaises(ValueError):
            worker.compile_prompts(plan)

if __name__ == '__main__': unittest.main()
