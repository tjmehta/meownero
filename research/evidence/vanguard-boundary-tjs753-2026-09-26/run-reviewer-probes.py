#!/usr/bin/env python3
"""Reviewer-only build/run, using unchanged archived boundary and prepared libs."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import time

p = argparse.ArgumentParser()
p.add_argument('--candidate', type=Path, required=True)
p.add_argument('--src', type=Path, required=True)
p.add_argument('--out', type=Path, required=True)
a = p.parse_args()
here = Path(__file__).resolve().parent
up = a.src.resolve() / 'monero-fcmp'
out = a.out.resolve()
candidate = a.candidate.resolve()
pin = json.loads((candidate/'vanguard/source-lock.json').read_text())
assert not out.exists(), 'new output required'
with open('/tmp/meownero-swarm-20260912-heavy.lock', 'a') as lock:
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    mem = dict(line.split(':', 1) for line in Path('/proc/meminfo').read_text().splitlines())
    available = int(mem['MemAvailable'].split()[0])*1024
    free_disk = shutil.disk_usage(here).free
    assert min(available, free_disk) >= 5*1024**3
    out.mkdir()
    shutil.copy2(here/'reviewer-probes.cpp', out/'reviewer-probes.cpp')
    build = up/'build/vanguard/tests/vanguard_boundary'
    flags_path = build/'CMakeFiles/vanguard_boundary_tests.dir/flags.make'
    link_path = build/'CMakeFiles/vanguard_boundary_tests.dir/link.txt'
    flags = dict(line.split(' = ',1) for line in flags_path.read_text().splitlines() if ' = ' in line)
    args = shlex.split(flags['CXX_DEFINES']+' '+flags['CXX_INCLUDES']+' '+flags['CXX_FLAGS'])
    commands = [['/usr/bin/c++', *args, '-c', '/out/reviewer-probes.cpp', '-o', '/out/probes.o'],
                ['/usr/bin/c++', *args, '-c', '/candidate/vanguard/boundary/verify.cpp', '-o', '/out/verify.o']]
    link = shlex.split(link_path.read_text())
    replacements = {'CMakeFiles/vanguard_boundary_tests.dir/boundary_tests.cpp.o':'/out/probes.o',
                    'CMakeFiles/vanguard_boundary_tests.dir/verify.cpp.o':'/out/verify.o',
                    'vanguard_boundary_tests':'/out/reviewer-probes'}
    commands.append([replacements.get(s,s) for s in link])
    script = '\n'.join(shlex.join(c) for c in commands)
    script += '\ncat /sys/fs/cgroup/memory.peak > /out/build.memory\ncat /sys/fs/cgroup/memory.events > /out/build.memory-events\n'
    receipt = {'preflight':{'available_memory_bytes':available,'free_disk_bytes':free_disk},
               'candidate':subprocess.check_output(['git','-C',str(candidate),'rev-parse','HEAD'],text=True).strip(),
               'candidate_source_sha256':{str(f.relative_to(candidate)):hashlib.sha256(f.read_bytes()).hexdigest()
                  for f in sorted((candidate/'vanguard/boundary').iterdir())},
               'probe_sha256':hashlib.sha256((out/'reviewer-probes.cpp').read_bytes()).hexdigest(),
               'commands':[], 'metrics':{}}
    shutil.copy2(flags_path,out/'flags.make')
    shutil.copy2(link_path,out/'candidate-link.txt')
    def run(stage, script, cap):
        argv = ['docker','run','--rm','--pull=never','--network=none','--cpus=2',
                '--memory='+cap,'--memory-swap='+cap,'--pids-limit=256','--ulimit','core=0',
                '-u',f'{os.getuid()}:{os.getgid()}', '-v',f'{up}:/src:ro',
                '-v',f'{candidate}:/candidate:ro','-v',f'{out}:/out',
                '-e','HOME=/tmp','-w','/src/build/vanguard/tests/vanguard_boundary',
                pin['builder']['image_id'],'bash','-euc',script]
        receipt['commands'].append(argv)
        start = time.monotonic()
        with (out/(stage+'.docker.log')).open('w') as log:
            result = subprocess.run(argv,stdout=log,stderr=subprocess.STDOUT,timeout=1200)
        receipt['metrics'][stage] = {'wall_seconds':time.monotonic()-start,'exit':result.returncode}
        (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        if result.returncode: raise SystemExit(stage+' failed')
    run('build',script,'4g')
    receipt['binary_sha256'] = hashlib.sha256((out/'reviewer-probes').read_bytes()).hexdigest()
    run('run', '/out/reviewer-probes /src/tests/data > /out/results.tsv 2> /out/results.stderr\ncat /sys/fs/cgroup/memory.peak > /out/run.memory\ncat /sys/fs/cgroup/memory.events > /out/run.memory-events\n','512m')
    (out/'MANIFEST.sha256').write_text(''.join(f'{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n'
        for f in sorted(out.iterdir()) if f.is_file() and f.name != 'MANIFEST.sha256'))
    print((out/'results.stderr').read_text().splitlines()[-1])
