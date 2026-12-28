"""Compile and render H3 drafts inside the existing WanGP environment."""
import fcntl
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


def compile_prompts(plan):
    import h3_direction
    prompts = []
    for number, shot in enumerate(plan['shots'], 1):
        visual = ' '.join(x.strip() for x in [shot.get('subjects') or plan['cast'],
                          shot.get('scene') or plan['setting'], shot['camera'], shot['action']] if x.strip())
        prompt, _, _, _ = h3_direction.compile_shot(shot, visual, None, 0, number, preview=True)
        prompts.append(prompt)
    return prompts


def main():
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
