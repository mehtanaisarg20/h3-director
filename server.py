"""Local MCP bridge for the existing Director H3 renderer."""
import fcntl
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid
import time
import tempfile
import urllib.request
import urllib.error

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

HERE = Path(__file__).resolve().parent
STATE = Path(os.environ.get('H3_MCP_STATE', HERE / 'state'))
PYTHON = Path(os.environ.get('H3_PYTHON', HERE.parent.parent / 'experiments/environments/wangp/bin/python'))
WORKER = HERE / 'worker.py'
DIRECTOR = Path(os.environ.get('H3_DIRECTOR_DIR', HERE.parent))
ADDRESS = DIRECTOR / 'runs' / 'director-address.json'
mcp = FastMCP('H3 Director')


class Shot(BaseModel, extra="forbid"):
    action: str = Field(description='Visible actions, in order')
    camera: str = Field(default='', description='Framing and camera movement')
    seconds: int = 5
    mode: str = Field(default='continue', description='text for a fresh shot, continue for previous frame')
    subjects: str = ''
    scene: str = ''
    sound: str = ''
    dialogue: str = Field(default='', description='One turn per line, starting with 1: or 2:')
    speaker1: str = ''
    speaker2: str = ''
    language: str = 'English'
    music: str = ''
    seed: int = Field(default=42, ge=0, lt=2**31)
    first_frame: str | None = None
    characters: list[str] | None = None


class Character(BaseModel):
    id: str
    name: str = ''
    image: str
    identity: str = ''
    turnaround: bool = False

class Lora(BaseModel):
    name: str
    weight: float = 1.0
    fade_on_sheet: bool = False


def worker_call(action, payload=None):
    result = subprocess.run([str(PYTHON), str(WORKER), action], input=json.dumps(payload), capture_output=True, text=True, timeout=60)
    if result.returncode:
        lines = result.stderr.strip().splitlines()
        raise ValueError(lines[-1] if lines else 'Director helper failed')
    return json.loads(result.stdout)


def image_value(ref):
    # Only explicit paths and opaque IDs produced by the Director upload page are accepted.
    if ref.startswith('upload:'):
        ref = str(DIRECTOR / 'runs' / 'h3-uploads' / (valid_id(ref[7:]) + '.json'))
        item = read(Path(ref))
        return item['image']
    path = Path(ref)
    if not path.is_absolute():
        raise ValueError('Image must be an explicit absolute path or upload ID')
    raw = path.read_bytes()
    if len(raw) > 20 * 1024 * 1024:
        raise ValueError('Image exceeds 20 MiB')
    return 'data:application/octet-stream;base64,' + base64.b64encode(raw).decode()


@mcp.tool()
def h3_options() -> dict:
    """List available H3 LoRAs, reference support, and the optional Director upload page."""
    options = worker_call('options')
    options['upload_url'] = director_url() + 'h3-upload.html'
    return options


def valid_id(value):
    if not re.fullmatch(r'[0-9a-f]{32}', value):
        raise ValueError('Invalid identifier')
    return value


def read(path):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        raise ValueError('Unknown draft or job ID') from None


@mcp.tool()
def h3_prepare(shots: list[Shot], cast: str = '', setting: str = '', orientation: str = 'landscape', preset: str = 'balanced', characters: list[Character] | None = None, loras: list[Lora] | None = None, sheet_lora_percent: int = 50) -> dict:
    """Prepare text-only H3 shots and preview the exact compiled prompts. Does not render."""
    if not shots:
        raise ValueError('Provide at least one shot')
    if orientation not in ('landscape', 'portrait') or preset not in ('balanced', 'quality', 'direct768', 'cinematic', 'ultra'):
        raise ValueError('Invalid orientation or render preset')
    characters = characters or []
    loras = loras or []
    if not 0 <= sheet_lora_percent <= 100 or len({c.id for c in characters}) != len(characters) or any(not c.id.strip() for c in characters):
        raise ValueError('Invalid sheet strength or duplicate character ID')
    refs = [dict(id=c.id, name=c.name, image=image_value(c.image), identity=c.identity, turnaround=c.turnaround) for c in characters]
    ids = {c.id for c in characters}
    result = []
    for i, shot in enumerate(shots):
        if not shot.action.strip() or shot.seconds not in (4, 5, 10):
            raise ValueError(f'Shot {i+1} needs an action and duration of 4, 5 or 10 seconds')
        mode = 'image' if shot.first_frame else ('text' if i == 0 and shot.mode == 'continue' else shot.mode)
        if (mode == 'image' and not shot.first_frame) or shot.first_frame == '':
            raise ValueError(f'Shot {i+1} needs a first_frame path or upload ID')
        if mode not in ('text', 'continue', 'image') or (i == 0 and mode == 'continue'):
            raise ValueError(f'Shot {i+1} has an invalid opening mode')
        if shot.characters is not None and (len(set(shot.characters)) != len(shot.characters) or any(c not in ids for c in shot.characters)):
            raise ValueError(f'Invalid character selection for shot {i+1}')
        result.append(dict(action=shot.action, camera=shot.camera, seconds=shot.seconds, mode=mode,
                           seed=shot.seed, subjects=shot.subjects, scene=shot.scene, sound=shot.sound,
                           h3=dict(lines=shot.dialogue, person1=shot.speaker1, person2=shot.speaker2,
                                   language=shot.language, music=shot.music)))
        if shot.first_frame:
            result[-1]['image'] = image_value(shot.first_frame)
        if shot.characters is not None:
            result[-1]['sheetIds'] = shot.characters
            result[-1]['omitSheet'] = not shot.characters
    plan = dict(model='h3', format='wide' if orientation == 'landscape' else 'portrait', preset=preset, cast=cast, setting=setting,
                shots=result, audio=[], autoPrompt=False, pauseOnFlag=False, minutes=0)
    if refs:
        plan['characterSheet'] = dict(refs[0], visual=True, additional=refs[1:])
    plan['requestedLoras'] = [x.model_dump() for x in loras]
    plan['h3SheetLoraPercent'] = sheet_lora_percent
    if not PYTHON.is_file():
        raise ValueError('WanGP Python environment is missing. Check the Director installation.')
    compiled = worker_call('prepare', plan)
    plan = compiled['plan']
    prompts = compiled['prompts']
    draft_id = uuid.uuid4().hex
    path = STATE / 'drafts' / (draft_id + '.json')
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(plan, f)
    summary = json.loads(json.dumps(plan))
    for shot in summary['shots']:
        if 'image' in shot: shot['image'] = '[opening image saved in draft]'
    if summary.get('characterSheet'):
        for c in [summary['characterSheet'], *summary['characterSheet'].get('additional', [])]: c['image'] = '[reference image saved in draft]'
    return dict(draft_id=draft_id, prompts=prompts, storyboard=summary, effective_loras=compiled['effective_loras'], warnings=compiled['warnings'])


def director_url():
    def discover():
        try:
            info = json.loads(ADDRESS.read_text())
            url = info['url']
            if not re.fullmatch(r'http://127\.0\.0\.1:[0-9]+/', url):
                return None
            with urllib.request.urlopen(url + 'status', timeout=2) as response:
                json.load(response)
            return url
        except (OSError, ValueError, KeyError):
            return None
    url = discover()
    if url:
        return url
    subprocess.Popen([str(PYTHON), str(DIRECTOR / 'launch.py'), '--no-browser'],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(100):
        time.sleep(.1)
        url = discover()
        if url:
            return url
    raise ValueError('Director did not start. Open Director and retry.')


def request_director(url, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {'Origin': url.rstrip('/'), 'X-Director': '1', 'Content-Type': 'application/json'}
    try:
        with urllib.request.urlopen(urllib.request.Request(url + path, data=data, headers=headers), timeout=10) as response:
            return json.load(response)
    except urllib.error.HTTPError as exc:
        try:
            detail = json.load(exc).get('error', str(exc))
        except (ValueError, AttributeError):
            detail = str(exc)
        raise ValueError(detail) from exc


def same_job(record, url, status):
    return (record.get('url') == url and record.get('director_job') == status.get('job')
            and record.get('started') is not None and record['started'] == status.get('started'))


def reference_summary(plan):
    sheet = plan.get('characterSheet') or {}
    refs = [sheet, *sheet.get('additional', [])] if sheet.get('visual') else []
    return [{'shot': i, 'first_frame': shot.get('mode') == 'image' and bool(shot.get('image')),
             'character_sheets': sum(1 for ref in refs if not shot.get('omitSheet')
                                     and ('sheetIds' not in shot or ref['id'] in shot['sheetIds']))}
            for i, shot in enumerate(plan['shots'], 1)]


@mcp.tool()
def h3_save(draft_id: str, title: str = 'H3 project') -> dict:
    """Save the reviewed draft as an editable Director JSON project without rendering. Title is a filename label only."""
    draft = STATE / 'drafts' / (valid_id(draft_id) + '.json')
    plan = read(draft)
    folder = Path(os.environ.get('H3_PROJECTS_DIR') or Path.home() / 'Documents' / 'H3 Director').expanduser()
    if not folder.is_absolute():
        raise ValueError('Set H3_PROJECTS_DIR to an absolute directory')
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    label = re.sub(r'[^\w -]+', '-', title)[:48].strip(' -') or 'H3 project'
    prefix = label + time.strftime(' %Y-%m-%d %H%M%S-')
    output = tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', prefix=prefix,
                                         suffix='.json', dir=folder, delete=False)
    try:
        with output:
            json.dump(plan, output, ensure_ascii=False)
    except Exception:
        Path(output.name).unlink(missing_ok=True)
        raise
    return {'project_path': output.name, 'shots': len(plan['shots']),
            'message': 'Saved without rendering. Use Open project in Director to edit this file.'}


@mcp.tool()
def h3_render(draft_id: str) -> dict:
    """Submit an approved draft to Director. End the turn and do not poll automatically."""
    draft_id = valid_id(draft_id)
    plan = read(STATE / 'drafts' / (draft_id + '.json'))
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / 'admission.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        url = director_url()
        jobs = STATE / 'jobs'
        jobs.mkdir(exist_ok=True)
        record = jobs / (draft_id + '.json')
        current = request_director(url, 'status')
        if record.exists() and current.get('state') == 'running' and same_job(read(record), url, current):
            status = current
        else:
            status = request_director(url, 'render', {'plan': plan, 'limit': len(plan['shots']), 'handoff': True, 'unload': False})
            record.write_text(json.dumps({'director_job': status['job'], 'url': url, 'started': status['started']}))
    return {'job_id': draft_id, 'state': status['state'], 'director_url': url,
            'director_job': status['job'], 'submitted_references': reference_summary(plan),
            'message': 'Render submitted. End this turn and monitor in Director.'}


@mcp.tool()
def h3_status(job_id: str) -> dict:
    """Get Director progress only when explicitly requested by the user."""
    record = read(STATE / 'jobs' / (valid_id(job_id) + '.json'))
    current = request_director(record['url'], 'status')
    if not same_job(record, record['url'], current):
        raise ValueError('Director is showing a different job. Open Director for its current status.')
    return current


if __name__ == '__main__':
    mcp.run(transport='stdio')
