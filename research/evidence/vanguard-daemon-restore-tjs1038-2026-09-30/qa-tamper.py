#!/usr/bin/env python3
"""Independent hash-consistent tip-binding controls for TJS-1038."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[3]
VERIFY = ROOT / 'vanguard/verify-daemon-restore.py'
BAD_HASH = '0' * 64


def write_events(path, events):
    path.write_text(''.join(json.dumps(event, separators=(',', ':')) + '\n'
                            for event in events))


def mutate_equal_wrong_tip(work):
    result_path = work / 'run1/public/result.json'
    result = json.loads(result_path.read_text())
    assert result['final_tip'][1] != BAD_HASH
    for tip in result['confirmed']['tips']:
        tip[1] = BAD_HASH
    result['final_tip'][1] = BAD_HASH
    result_path.write_text(json.dumps(result, indent=2) + '\n')

    events_path = work / 'run1/public/events.jsonl'
    events = [json.loads(line) for line in events_path.read_text().splitlines()]
    event = next(row for row in events if row['event'] == 'restored_spend_confirmed')
    for tip in event['state']['tips']:
        tip[1] = BAD_HASH
    event['block'] = BAD_HASH
    write_events(events_path, events)


def mutate_event_state_only(work):
    events_path = work / 'run1/public/events.jsonl'
    events = [json.loads(line) for line in events_path.read_text().splitlines()]
    event = next(row for row in events if row['event'] == 'restored_spend_confirmed')
    for tip in event['state']['tips']:
        tip[1] = BAD_HASH
    write_events(events_path, events)


def rehash(work):
    manifest = work / 'MANIFEST.sha256'
    manifest.write_text(''.join(
        f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(work)}\n'
        for path in sorted(work.rglob('*'))
        if path.is_file() and path != manifest))
    return hashlib.sha256(manifest.read_bytes()).hexdigest()


def main():
    source, destination = map(Path, sys.argv[1:3])
    scratch = os.environ.get('PAPERCLIP_RUN_SCRATCH_DIR') or os.environ.get('PAPERCLIP_SCRATCH_DIR')
    rows = []
    with tempfile.TemporaryDirectory(dir=scratch) as directory:
        for name, mutate in (('equal-wrong-confirmed-tip', mutate_equal_wrong_tip),
                             ('event-state-only', mutate_event_state_only)):
            work = Path(directory) / name
            shutil.copytree(source, work)
            mutate(work)
            manifest_sha256 = rehash(work)
            manifest = subprocess.run(['sha256sum', '-c', 'MANIFEST.sha256'],
                                      cwd=work, capture_output=True, text=True)
            verified = subprocess.run([sys.executable, '-B', str(VERIFY), str(work)],
                                      capture_output=True, text=True)
            rows.append({'case': name, 'manifest_sha256': manifest_sha256,
                         'manifest_exit': manifest.returncode,
                         'verifier_exit': verified.returncode,
                         'verifier_stdout': verified.stdout.strip(),
                         'verifier_stderr_tail': verified.stderr.strip().splitlines()[-1]
                         if verified.stderr.strip() else ''})
    destination.write_text(json.dumps(rows, indent=2) + '\n')
    for row in rows:
        print(f"{row['case']}: manifest exit {row['manifest_exit']}; "
              f"verifier exit {row['verifier_exit']}; "
              f"{row['verifier_stderr_tail'] or row['verifier_stdout']}")
    assert all(row['manifest_exit'] == 0 for row in rows)


if __name__ == '__main__':
    main()
