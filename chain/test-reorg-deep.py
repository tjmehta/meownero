"""Deeper reorganizations and a sustained partition, on the real selected daemon.

TJS-42 acceptance item: "sustained partition/rejoin and deeper reorganizations".
The existing chain/test-reorg.py proves a depth-3 fork selection; this harness
exercises the same chain-selection code path at greater rollback depths (6 and
12) and models a sustained partition by building each side's branch under
monotonic historical timestamps before delivering the heavier one.

Delivery model: two isolated daemons, blocks moved by explicit get_block /
submit_block RPC (no P2P, no transactions). At floor-1 difficulty every block
carries cumulative work 1, so a strictly-heavier branch is a strictly-LONGER
branch; this is stated, not hidden. For each scenario the harness asserts:

  * a shorter (lesser-work) competing branch does NOT replace the main chain;
  * an equal-work competing branch does NOT replace it (first-seen retained);
  * a strictly-heavier branch DOES replace it, reorganizing to the full depth;
  * every displaced block is flagged orphan;
  * cumulative work == height+1 and emission == height*reward on both nodes;
  * a daemon restart preserves the selected tip and cumulative work.

Modes:
  regtest  -- --regtest --fixed-difficulty 1, generateblocks (fast).
  mainnet  -- native DAA held at floor 1 by 120 s historical timestamps and
              get_block_template/submit_block; exercises the shipped difficulty
              code, not a fixed-difficulty override.

Scope: fixed-difficulty-1, empty blocks, disposable fixture address, --network
none. No FCMP, no PoW race, no transaction load. Deeper reorg == longer branch
here; this does not measure reorg under real variable difficulty.
"""
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.request

WORK = Path('/work')
ADDRESS = 'M9Lds8CcBgCJbqSiUvYfS3BfhEdxZmv8pDt25oW1LzxrZv9Uq6ARagiFViMGUE3gJk5VPWingCXVf1p2tyAy6SUeSLMMvfc'
MODE = sys.argv[1]
REWARD = 9_000_000_000_000        # selected 9/90 subsidy (9 MEOW); asserted via emission below
# (main-side blocks, attacker-side blocks): attacker strictly heavier -> reorg
# depth == main-side blocks. Bounded to keep the offline run cheap.
SCENARIOS = [(6, 7), (12, 13)]
BASE_TIME = int(time.time()) - 1_000_000
processes = {}


def rpc(node, method, params=None, reject=False):
    body = {'jsonrpc': '2.0', 'id': '0', 'method': method,
            'params': {} if params is None else params}
    req = urllib.request.Request(f'http://127.0.0.1:{19081 + node * 100}/json_rpc',
                                 json.dumps(body).encode(), {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=90) as response:
        result = json.load(response)
    if reject:
        assert 'error' in result, ('unexpected acceptance', method, result)
        return result['error']
    assert 'error' not in result, (method, result)
    return result['result']


def start(node):
    with (WORK / f'n{node}.stdout.log').open('a') as log:
        processes[node] = subprocess.Popen([
            '/src/build/release/bin/monerod', '--data-dir', str(WORK / f'n{node}'),
            *(['--regtest', '--keep-fakechain', '--fixed-difficulty', '1'] if MODE == 'regtest' else []),
            '--offline', '--non-interactive', '--no-igd', '--disable-dns-checkpoints',
            '--check-updates', 'disabled',
            '--p2p-bind-ip', '127.0.0.1', '--p2p-bind-port', str(19080 + node * 100),
            '--rpc-bind-ip', '127.0.0.1', '--rpc-bind-port', str(19081 + node * 100),
            '--zmq-rpc-bind-ip', '127.0.0.1', '--zmq-rpc-bind-port', str(19082 + node * 100),
            '--log-file', str(WORK / f'n{node}.log')], stdout=log, stderr=subprocess.STDOUT)
    for _ in range(120):
        assert processes[node].poll() is None, 'daemon exited'
        try:
            rpc(node, 'get_info')
            return
        except OSError:
            time.sleep(0.5)
    raise AssertionError('daemon startup timeout')


def stop(node):
    p = processes.pop(node)
    p.terminate()
    try:
        assert p.wait(timeout=20) == 0
    except subprocess.TimeoutExpired:
        p.kill()
        p.wait()
        raise


def tip(node):
    h = rpc(node, 'get_last_block_header')['block_header']
    return h['height'], h['hash'], h['wide_cumulative_difficulty']


def read_varint(data, offset):
    value = shift = 0
    while True:
        byte = data[offset]
        offset += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, offset
        shift += 7
        assert shift < 64


def varint(value):
    result = bytearray()
    while value >= 128:
        result.append((value & 127) | 128)
        value >>= 7
    result.append(value)
    return result


def generate(node, count):
    if MODE == 'regtest':
        return rpc(node, 'generateblocks', {'wallet_address': ADDRESS, 'amount_of_blocks': count})['blocks']
    hashes = []
    for _ in range(count):
        template = rpc(node, 'get_block_template', {'wallet_address': ADDRESS})
        # Monotonic historical 120 s timestamps keep the *real* DAA at floor 1.
        assert template['difficulty'] == 1, template['difficulty']
        blob = bytearray.fromhex(template['blocktemplate_blob'])
        _, offset = read_varint(blob, 0)
        _, offset = read_varint(blob, offset)
        _, end = read_varint(blob, offset)
        blob[offset:end] = varint(BASE_TIME + template['height'] * 120)
        assert rpc(node, 'submit_block', [blob.hex()])['status'] == 'OK'
        hashes.append(tip(node)[1])
    return hashes


def deliver(source, destination, hashes):
    for block_hash in hashes:
        blob = rpc(source, 'get_block', {'hash': block_hash})['blob']
        assert rpc(destination, 'submit_block', [blob])['status'] == 'OK'


def invariants(node):
    height = tip(node)[0]
    assert int(tip(node)[2], 16) == height + 1, 'cumulative work != height+1'
    supply = rpc(node, 'get_coinbase_tx_sum', {'height': 0, 'count': height + 1})
    assert supply['emission_amount'] == height * REWARD, supply
    assert supply['fee_amount'] == 0


results = []
try:
    start(0)
    start(1)
    base = generate(0, 65 if MODE == 'regtest' else 738)
    deliver(0, 1, base)
    assert tip(0) == tip(1)

    for main_n, atk_n in SCENARIOS:
        root = tip(0)
        # Sustained partition: both sides extend their own tip independently.
        main_branch = generate(0, main_n)
        atk_branch = generate(1, atk_n)
        main_tip = tip(0)
        assert main_tip[0] == root[0] + main_n

        # (1) Shorter attacker prefix must NOT replace the heavier main chain.
        deliver(1, 0, atk_branch[:main_n - 1])
        assert tip(0) == main_tip, 'shorter branch replaced main chain'
        # (2) Equal-work attacker prefix must NOT replace it (first-seen wins).
        deliver(1, 0, atk_branch[main_n - 1:main_n])
        assert tip(0) == main_tip, 'equal-work branch replaced main chain'
        # (3) Strictly-heavier attacker branch MUST reorganize to full depth.
        deliver(1, 0, atk_branch[main_n:])
        assert tip(0) == tip(1)
        assert tip(0)[0] == root[0] + atk_n
        for block_hash in main_branch:
            assert rpc(0, 'get_block_header_by_hash',
                       {'hash': block_hash})['block_header']['orphan_status'], 'displaced block not orphaned'
        for node in (0, 1):
            invariants(node)
        row = {'mode': MODE, 'reorg_depth': main_n, 'attacker_blocks': atk_n,
               'root_height': root[0], 'final_height': tip(0)[0],
               'shorter_retained': True, 'equal_work_retained': True,
               'heavier_reorged': True, 'orphaned': main_n}
        results.append(row)
        print(json.dumps(row), flush=True)

    # Restart preserves the deepest selected tip and cumulative work.
    before = tip(0)
    stop(0)
    start(0)
    assert tip(0) == before, 'restart changed selected chain/work'
    print(json.dumps({'restart_preserved_tip': True, 'height': before[0]}), flush=True)

    summary = {
        'result': 'PASS',
        'mode': MODE,
        'scenarios': results,
        'max_reorg_depth': max(main_n for main_n, _ in SCENARIOS),
        'restart_preserved': True,
        'reward_atomic': REWARD,
        'scope': ('two isolated daemons; explicit RPC block delivery; empty blocks; '
                  + ('regtest fixed-difficulty 1' if MODE == 'regtest'
                     else 'native DAA held at floor 1 by 120 s historical timestamps')
                  + '; heavier branch == longer branch at floor-1 work; no P2P, no transactions, no FCMP'),
    }
    (WORK / f'result-{MODE}.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({'stage': 'summary', 'mode': MODE, 'result': 'PASS',
                      'max_reorg_depth': summary['max_reorg_depth']}))
finally:
    for node in list(processes):
        stop(node)
