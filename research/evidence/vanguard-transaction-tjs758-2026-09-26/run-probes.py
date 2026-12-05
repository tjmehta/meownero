from pathlib import Path
import fcntl, hashlib, json, os, shlex, subprocess, time

REPO = Path('<repo>')
OUT = Path(__file__).resolve().parent / 'adversarial'
UP = REPO / 'build/vanguard-src/monero-fcmp'
TARGET = UP / 'build/vanguard/tests/vanguard_transaction'
IMAGE = 'sha256:10a15debf7142412a29cb4cd77fd1bdfa6081b24b94a867b3c19e62ec7061c3e'
flags = dict(line.split(' = ', 1) for line in (TARGET/'CMakeFiles/vanguard_transaction_tests.dir/flags.make').read_text().splitlines() if ' = ' in line)
compile_cmd = ['/usr/bin/c++'] + sum((shlex.split(flags[k]) for k in ('CXX_DEFINES', 'CXX_INCLUDES', 'CXX_FLAGS')), []) + ['-c', '/qa/probe.cpp', '-o', '/qa/probe.o']
link_cmd = shlex.split((TARGET/'CMakeFiles/vanguard_transaction_tests.dir/link.txt').read_text())
link_cmd[link_cmd.index('CMakeFiles/vanguard_transaction_tests.dir/transaction_tests.cpp.o')] = '/qa/probe.o'
link_cmd[link_cmd.index('-o')+1] = '/qa/probe'
(OUT/'build.sh').write_text('set -eu\ncd /src/build/vanguard/tests/vanguard_transaction\n'+shlex.join(compile_cmd)+'\n'+shlex.join(link_cmd)+'\n')
receipt = {'source_sha256': hashlib.sha256((OUT/'probe.cpp').read_bytes()).hexdigest(), 'commands':[], 'metrics':{}}
with open('/tmp/meownero-swarm-20260912-heavy.lock','a') as lock:
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    mem = dict(line.split(':',1) for line in Path('/proc/meminfo').read_text().splitlines())
    assert int(mem['MemAvailable'].split()[0])*1024 >= 5*1024**3
    for stage in ('build','run1','run2'):
        if stage == 'build':
            action = 'bash /qa/build.sh'
        else:
            action = f'mkdir /qa/{stage}; cd /qa/{stage}; /qa/probe /tmp/qa-chain'
        script = f"trap 'cat /sys/fs/cgroup/memory.peak > /qa/{stage}.memory; cat /sys/fs/cgroup/memory.events > /qa/{stage}.memory-events' EXIT\n" + action
        name = f'tjs758-probe-{os.getpid()}-{stage}'
        cmd = ['docker','run','--rm','--name',name,'--pull=never','--network=none','--cpus=2','--memory=4g','--memory-swap=4g','--pids-limit=256','--ulimit','core=0','-u',f'{os.getuid()}:{os.getgid()}','-v',f'{UP}:/src:ro','-v',f'{OUT}:/qa','-w','/qa',IMAGE,'bash','-euc',script]
        receipt['commands'].append(cmd)
        started = time.monotonic()
        with (OUT/f'{stage}.log').open('w') as log:
            try:
                result = subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=900)
                code = result.returncode
            except subprocess.TimeoutExpired:
                subprocess.run(['docker','rm','-f',name],stdout=subprocess.DEVNULL)
                code = 124
        receipt['metrics'][stage] = {'exit':code,'wall_seconds':time.monotonic()-started}
        (OUT/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
        if code: raise SystemExit(f'{stage} failed: {code}')
    receipt['binary_sha256'] = hashlib.sha256((OUT/'probe').read_bytes()).hexdigest()
    (OUT/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
print('QA probes passed in two independent executions')
