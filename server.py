"""Local MCP bridge for the existing Director H3 renderer."""
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid

from mcp.server.fastmcp import FastMCP
from pydantic import BaseModel, Field

HERE = Path(__file__).resolve().parent
STATE = Path(os.environ.get('H3_MCP_STATE', HERE / 'state'))
PYTHON = Path(os.environ.get('H3_PYTHON', HERE.parent.parent / 'experiments/environments/wangp/bin/python'))
WORKER = HERE / 'worker.py'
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
    plan = dict(model='h3', format=orientation, preset=preset, cast=cast, setting=setting,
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


@mcp.tool()
def h3_render(draft_id: str) -> dict:
    """Start an explicitly approved prepared draft. Returns a job ID."""
    draft = STATE / 'drafts' / (valid_id(draft_id) + '.json')
    read(draft)
    STATE.mkdir(parents=True, exist_ok=True)
    with (STATE / 'admission.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        jobs = STATE / 'jobs'
        jobs.mkdir(exist_ok=True)
        for path in jobs.glob('*.json'):
            previous = read(path)
            if previous.get('draft_id') == draft_id and previous.get('state') == 'running':
                try:
                    os.kill(previous['pid'], 0)
                    return dict(job_id=previous['job_id'], state='running')
                except ProcessLookupError:
                    previous.update(state='failed', error='Worker exited unexpectedly')
                    path.write_text(json.dumps(previous))
        job_id = uuid.uuid4().hex
        status = jobs / (job_id + '.json')
        state = dict(job_id=job_id, draft_id=draft_id, state='running', stage='Starting renderer')
        status.write_text(json.dumps(state))
        try:
            process = subprocess.Popen([str(PYTHON), str(WORKER), 'render', str(status), str(draft)],
                                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                       stderr=(jobs / (job_id + '.log')).open('a'), start_new_session=True)
        except OSError as exc:
            state.update(state='failed', error=str(exc))
            status.write_text(json.dumps(state))
            raise ValueError(f'Unable to start renderer: {exc}') from exc
        # Worker can update immediately, so retain its state while adding PID.
        current = read(status)
        current['pid'] = process.pid
        from worker import save
        save(status, current)
    return dict(job_id=job_id, state=current['state'])


@mcp.tool()
def h3_status(job_id: str) -> dict:
    """Get render progress, failure details or final output path."""
    path = STATE / 'jobs' / (valid_id(job_id) + '.json')
    state = read(path)
    if state.get('state') == 'running' and state.get('pid'):
        try:
            os.kill(state['pid'], 0)
        except ProcessLookupError:
            state.update(state='failed', error='Worker exited unexpectedly. Check the job log.')
            from worker import save
            save(path, state)
    return state


if __name__ == '__main__':
    mcp.run(transport='stdio')
