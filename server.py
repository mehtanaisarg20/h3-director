"""Local MCP bridge for the existing Director H3 renderer."""
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid
import time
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


class Shot(BaseModel):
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
def h3_prepare(shots: list[Shot], cast: str = '', setting: str = '', orientation: str = 'landscape', preset: str = 'balanced') -> dict:
    """Prepare text-only H3 shots and preview the exact compiled prompts. Does not render."""
    if not shots:
        raise ValueError('Provide at least one shot')
    if orientation not in ('landscape', 'portrait') or preset not in ('balanced', 'quality', 'direct768', 'cinematic', 'ultra'):
        raise ValueError('Invalid orientation or render preset')
    result = []
    for i, shot in enumerate(shots):
        if not shot.action.strip() or shot.seconds not in (4, 5, 10):
            raise ValueError(f'Shot {i+1} needs an action and duration of 4, 5 or 10 seconds')
        mode = 'text' if i == 0 and shot.mode == 'continue' else shot.mode
        if mode not in ('text', 'continue') or (i == 0 and mode != 'text'):
            raise ValueError(f'Shot {i+1} has an invalid opening mode')
        result.append(dict(action=shot.action, camera=shot.camera, seconds=shot.seconds, mode=mode,
                           seed=shot.seed, subjects=shot.subjects, scene=shot.scene, sound=shot.sound,
                           h3=dict(lines=shot.dialogue, person1=shot.speaker1, person2=shot.speaker2,
                                   language=shot.language, music=shot.music)))
    plan = dict(model='h3', format='wide' if orientation == 'landscape' else 'portrait', preset=preset, cast=cast, setting=setting,
                shots=result, audio=[], autoPrompt=False, pauseOnFlag=False, minutes=0)
    if not PYTHON.is_file():
        raise ValueError('WanGP Python environment is missing. Check the Director installation.')
    completed = subprocess.run([str(PYTHON), str(WORKER), 'prepare'], input=json.dumps(plan),
                               capture_output=True, text=True, timeout=60)
    if completed.returncode:
        detail = completed.stderr.strip().splitlines()
        raise ValueError('Could not compile H3 prompts: ' + (detail[-1] if detail else 'worker failed'))
    prompts = json.loads(completed.stdout)
    draft_id = uuid.uuid4().hex
    path = STATE / 'drafts' / (draft_id + '.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as f:
        json.dump(plan, f)
    return dict(draft_id=draft_id, prompts=prompts, storyboard=plan)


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
        if record.exists():
            prior = read(record)
            if prior.get('director_job') == current.get('job') and current.get('state') == 'running':
                return {'job_id': draft_id, 'state': 'running', 'director_url': url}
        status = request_director(url, 'render', {'plan': plan, 'limit': len(plan['shots']), 'handoff': True, 'unload': False})
        record.write_text(json.dumps({'director_job': status['job'], 'url': url}))
    return {'job_id': draft_id, 'state': status['state'], 'director_url': url,
            'message': 'Render submitted. End this turn and monitor in Director.'}


@mcp.tool()
def h3_status(job_id: str) -> dict:
    """Get Director progress only when explicitly requested by the user."""
    record = read(STATE / 'jobs' / (valid_id(job_id) + '.json'))
    current = request_director(record['url'], 'status')
    if current.get('job') != record['director_job']:
        raise ValueError('Director is showing a different job. Open Director for its current status.')
    return current


if __name__ == '__main__':
    mcp.run(transport='stdio')
