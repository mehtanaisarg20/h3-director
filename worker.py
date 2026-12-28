"""Compile and render H3 drafts inside the existing WanGP environment."""
import fcntl
import base64
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import traceback

HERE = Path(__file__).resolve().parent
DIRECTOR = Path(os.environ.get('H3_DIRECTOR_DIR', HERE.parent)).resolve()
sys.path.insert(0, str(DIRECTOR))


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix='.status-')
    try:
        with os.fdopen(fd, 'w') as handle:
            json.dump(value, handle)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def options():
    import h3_loras
    import character_sheet
    return {'loras': [Path(x).name for x in h3_loras.available()],
            'character_reference_available': character_sheet.available()['h3'],
            'upload_formats': ['PNG', 'JPEG', 'WEBP']}


def compile_prompts(plan):
    import h3_direction
    import character_sheet
    import h3_loras
    from PIL import Image
    for entry in [s for s in plan['shots'] if s.get('image')] + ([plan['characterSheet'], *plan['characterSheet'].get('additional', [])] if plan.get('characterSheet') else []):
        raw = base64.b64decode(entry['image'].split(',', 1)[1], validate=True)
        if len(raw) > 20 * 1024 * 1024:
            raise ValueError('Image exceeds 20 MiB')
        with Image.open(io.BytesIO(raw)) as img:
            fmt = img.format
            img.verify()
        if fmt not in ('PNG', 'JPEG', 'WEBP'):
            raise ValueError('Use a PNG, JPEG, or WebP image')
        entry['image'] = 'data:image/' + {'PNG':'png','JPEG':'jpeg','WEBP':'webp'}[fmt] + ';base64,' + base64.b64encode(raw).decode()
    available = h3_loras.available()
    slots = []
    for item in plan.pop('requestedLoras', []):
        name = item['name'].casefold()
        exact = [p for p in available if Path(p).name.casefold() == name or Path(p).stem.casefold() == name]
        matches = exact or [p for p in available if name in Path(p).stem.casefold()]
        if len(matches) != 1:
            raise ValueError('LoRA is missing or ambiguous: ' + item['name'])
        slots.append({'file':matches[0], 'weight':item['weight'], 'fadeOnSheet':item['fade_on_sheet']})
    h3_loras.settings(slots)
    plan['h3Loras'] = slots
    sheet = character_sheet.prepare(plan, plan['shots'])
    prompts, effective = [], []
    for number, shot in enumerate(plan['shots'], 1):
        visual = ' '.join(x.strip() for x in [shot.get('subjects') or plan['cast'],
                          shot.get('scene') or plan['setting'], shot['camera'], shot['action']] if x.strip())
        prompt, _, _, _ = h3_direction.compile_shot(shot, visual, None, 0, number, preview=True)
        use_sheet = bool(sheet and not shot.get('omitSheet'))
        if use_sheet:
            _, identity, _ = character_sheet.selected(sheet, shot)
            prompt = character_sheet.describe('h3', identity, shot, prompt)
        prompts.append(prompt)
        effective.append([{'name':Path(slot['file']).name, 'weight':slot['weight'] * (plan['h3SheetLoraPercent'] / 100 if use_sheet else 1), 'fade_on_sheet':slot['fadeOnSheet'] and use_sheet} for slot in slots])
    return {'plan': plan, 'prompts':prompts, 'effective_loras':effective, 'warnings':h3_loras.reference_warning(slots)}


def main():
    if sys.argv[1] == 'options':
        print(json.dumps(options()))
        return
    if sys.argv[1] == 'prepare':
        print(json.dumps(compile_prompts(json.load(sys.stdin))))
        return
    status_path, draft_path = map(Path, sys.argv[2:4])
    with (status_path.parent.parent / 'admission.lock').open('a') as admission:
        fcntl.flock(admission, fcntl.LOCK_EX)
        state = json.loads(status_path.read_text())
    def report(**fields):
        state.update({key: str(value) if isinstance(value, Path) else value for key, value in fields.items()})
        save(status_path, state)
    try:
        import director
        plan = json.loads(draft_path.read_text())
        root = DIRECTOR / 'runs' / 'director'
        root.mkdir(parents=True, exist_ok=True)
        with (root.parent / '.lock').open('a') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise RuntimeError('Another local render is using the engine. Try again after it finishes.')
            director.render(plan, len(plan['shots']), root, 0, report)
        report(state='complete', stage='Render complete')
    except BaseException as exc:
        report(state='failed', error=str(exc) or type(exc).__name__)
        traceback.print_exc(file=sys.stderr)


if __name__ == '__main__':
    main()
