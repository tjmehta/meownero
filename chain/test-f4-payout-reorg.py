#!/usr/bin/env python3
"""TJS-224 independent F4 verification: maturity boundary, restarts and a real
multi-node reorganization that orphans pool-paid blocks.

Adversarial release assurance harness. It runs the TJS-187 candidate P2Pool
binary unchanged (hash pinned by the wrapper) against two real selected 9/90
daemons in one isolated container, one real RandomX stratum miner (the writer's
local_miner.py, hash recorded), real wallet RPC and real TCP P2P between the
daemons (--add-exclusive-node). No fixed difficulty on either daemon. Private
wallet files stay in /private tmpfs and are never copied out.

Phases
  1 pool payout on A: pool0 (wallet W0) + pool1 (wallet W1) on daemon A, one
    miner on pool0 until A reaches POOL_TARGET_HEIGHT and the miner has at
    least one 100000-difficulty sidechain share (bounded budget); W0 must hold
    pool coinbases and total emission must equal the wallets' balances.
  2 pool restart: both pools stopped and restarted; a fresh stratum login must
    deliver a job at A's current height.
  3 exact maturity boundary on A (sink-paid confirmations, real RandomX PoW,
    unchanged DAA under permitted future timestamps): at daemon height
    h1+59 the first coinbase is still locked and a transfer is refused; at
    h1+60 exactly that coinbase is unlocked. Then decoy maturity, an unrelayed
    signed spend is built and kept, and a real spend to W1 is relayed and mined.
  4 private heavier chain on B (--offline): timestamp-steered DAA, real PoW,
    until B's cumulative work exceeds A's and B is longer than A.
  5 reorganization by real P2P: A restarted without --offline as a peer of B,
    B restarted as a peer of A (pools stay up across A's restart). A must
    adopt B's tip; every pool-paid block and the spend block must be orphaned.
    Pools must survive; a fresh stratum login must get a job on the new tip and
    the miner must find a block on the new chain.
  6 wallets after orphaning: W0 drops the orphaned receipts and holds only
    post-reorg receipts; W1's received payment is gone; a spend of the
    orphaned funds is refused by the wallet; the daemon rejects the pre-signed
    spend of the orphaned coinbase; wallet close/reopen is consistent; the sink
    wallet sees exactly B's coinbases; chain emission/fee totals reconcile.

Every check is recorded PASS/FAIL in result.json; hard preconditions assert.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request

sys.path.insert(0, '/writer')           # writer's local_miner.py, hash recorded by wrapper
from local_miner import Miner, RandomX  # noqa: E402

WORK = Path('/work'); BIN = Path('/node/build/release/bin'); PRIVATE = Path('/private')
P2POOL = '/pool/build-local/p2pool'; RXLIB = '/pool/build-local/librandomx.so'
A = 19081; B = 29081                    # RPC ports; p2p = rpc-1, zmq-rpc = rpc+1, zmq-pub = rpc+2
REWARD = 9_000_000_000_000; UNLOCK = 60; RING = 16; FTL = 7200
POOL_TARGET_HEIGHT = int(os.environ.get('MEOW_POOL_TARGET_HEIGHT', '6'))
POOL_PHASE_BUDGET = int(os.environ.get('MEOW_POOL_PHASE_SECONDS', '360'))
PASSWORD = 'local-test-only'
procs = {}; tolerated = set(); stop_event = threading.Event(); rx = None; threads = []; live_miners = []
result = {'scope': 'TJS-224 independent verification; two real selected 9/90 daemons, real P2P reorg, '
                   'TJS-187 candidate P2Pool unchanged, real RandomX, native DAA, no fixed difficulty',
          'checks': {}, 'phase': 'start', 'result': 'PENDING'}


def log(**kw):
    print(json.dumps(kw), flush=True)


def snapshot():
    result['miners'] = [{'name': m.name, 'hashes': m.hashes, 'accepted': len(m.accepted), 'attempts': len(m.attempts),
                         'shares_ge_100000': sum(r['meets_100000'] for r in m.accepted), 'error': m.error} for m in live_miners]
    (WORK / 'result.json.tmp').write_text(json.dumps(result, indent=2) + '\n')
    (WORK / 'result.json.tmp').replace(WORK / 'result.json')


def check(name, condition, detail=None):
    result['checks'][name] = 'PASS' if condition else 'FAIL'
    if detail is not None:
        result.setdefault('check_details', {})[name] = detail
    log(check=name, result=result['checks'][name])
    snapshot()
    return bool(condition)


def rpc(port, method, params=None, timeout=90):
    data = json.dumps({'jsonrpc': '2.0', 'id': '0', 'method': method, 'params': params or {}}).encode()
    req = urllib.request.Request(f'http://127.0.0.1:{port}/json_rpc', data, {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        res = json.load(response)
    if res.get('error'):
        raise RuntimeError((method, res['error']))
    return res['result']


def rpc_error(port, method, params=None):
    """Return the JSON-RPC error object (None if the call unexpectedly succeeded)."""
    data = json.dumps({'jsonrpc': '2.0', 'id': '0', 'method': method, 'params': params or {}}).encode()
    req = urllib.request.Request(f'http://127.0.0.1:{port}/json_rpc', data, {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as response:
        res = json.load(response)
    return res.get('error')


def rest(port, path, params):
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}', json.dumps(params).encode(), {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=90) as response:
        return json.load(response)


def start(name, cmd):
    with (WORK / (name + '.stdout.log')).open('a') as out:
        procs[name] = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=out, stderr=subprocess.STDOUT)
    return procs[name]


def stop(name):
    proc = procs.pop(name)
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill(); proc.wait()
    (WORK / (name + '.exit')).write_text(str(proc.returncode) + '\n')
    assert proc.returncode == 0, (name, proc.returncode)


def wait(condition, label, seconds=180):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        for name, p in procs.items():
            if p.poll() is not None:
                if name in tolerated:
                    result.setdefault('unexpected_exits', {})[name] = p.returncode
                else:
                    raise AssertionError((name, 'exited', p.returncode))
        try:
            if condition():
                return
        except (OSError, ValueError):
            pass
        time.sleep(.5)
    raise TimeoutError(label)


def daemon(name, port, offline, peer=None):
    cmd = [str(BIN / 'monerod'), '--data-dir', str(WORK / ('node-' + name)), '--non-interactive', '--no-igd',
           '--disable-dns-checkpoints', '--check-updates', 'disabled', '--max-concurrency', '1',
           '--p2p-bind-ip', '127.0.0.1', '--p2p-bind-port', str(port - 1),
           '--rpc-bind-ip', '127.0.0.1', '--rpc-bind-port', str(port), '--rpc-ssl', 'disabled',
           '--zmq-rpc-bind-ip', '127.0.0.1', '--zmq-rpc-bind-port', str(port + 1), '--zmq-pub', f'tcp://127.0.0.1:{port + 2}',
           '--log-level', '1', '--log-file', str(WORK / ('daemon-' + name + '.log'))]
    cmd += ['--offline'] if offline else ['--allow-local-ip', '--add-exclusive-node', f'127.0.0.1:{peer}']
    result.setdefault('daemon_commands', []).append(cmd)
    start('daemon-' + name, cmd)
    wait(lambda: rpc(port, 'get_info')['height'] >= 1, 'daemon ' + name, seconds=240)


def wallet(name, port, daemon_port=A):
    path = PRIVATE / name; path.mkdir(mode=0o700, exist_ok=True)
    start('wallet-' + name, [str(BIN / 'monero-wallet-rpc'), '--wallet-dir', str(path), '--rpc-bind-ip', '127.0.0.1',
                             '--rpc-bind-port', str(port), '--disable-rpc-login', '--rpc-ssl', 'disabled',
                             '--daemon-address', f'http://127.0.0.1:{daemon_port}', '--trusted-daemon', '--log-level', '0',
                             '--max-concurrency', '1', '--log-file', str(WORK / ('wallet-' + name + '.log'))])
    wait(lambda: rpc(port, 'get_version')['version'] > 0, 'wallet ' + name)


def open_wallet(name, port):
    rpc(port, 'open_wallet', {'filename': name, 'password': PASSWORD})
    rpc(port, 'refresh')


def pool(index, address):
    data = WORK / ('pool' + str(index)); data.mkdir(exist_ok=True)
    start('pool' + str(index), [P2POOL, '--wallet', address, '--host', '127.0.0.1', '--rpc-port', str(A), '--zmq-port', str(A + 2),
                                '--p2p', f'127.0.0.1:{21000 + index}', '--stratum', f'127.0.0.1:{22000 + index}',
                                '--addpeers', f'127.0.0.1:{21001 - index}', '--data-dir', str(data), '--light-mode',
                                '--full-validation', '--no-color', '--no-cache', '--loglevel', '4'])


def start_pools(addresses):
    pool(0, addresses['w0']); pool(1, addresses['w1'])
    for i in range(2):
        wait(lambda i=i: connectable(22000 + i), 'stratum ' + str(i), seconds=240)
    time.sleep(3)   # explicit pool peer handshake


def connectable(port):
    with socket.create_connection(('127.0.0.1', port), timeout=.3):
        return True


def incoming(port):
    return sorted((r['txid'], r['height'], r['amount'], r['type']) for r in rpc(port, 'get_transfers', {'in': True}).get('in', []))


def read_varint(blob, offset):
    n = shift = 0
    while True:
        b = blob[offset]; offset += 1; n |= (b & 127) << shift
        if b < 128:
            return n, offset
        shift += 7
        assert shift < 64


def varint(n):
    out = bytearray()
    while n >= 128:
        out.append((n & 127) | 128); n >>= 7
    out.append(n); return out


def timestamp_blob(encoded, timestamp):
    blob = bytearray.fromhex(encoded); offset = 0
    for _ in range(2):
        _, offset = read_varint(blob, offset)
    _, end = read_varint(blob, offset)
    blob[offset:end] = varint(timestamp)
    return blob, offset + len(varint(timestamp)) + 32


def mine_block(port, address, timestamp, node):
    """Real RandomX PoW on the daemon's own template; submit_block is the sole oracle."""
    template = rpc(port, 'get_block_template', {'wallet_address': address})
    assert template['seed_hash'] == rx.seed, ('RandomX epoch changed', template['seed_hash'])
    full, full_nonce = timestamp_blob(template['blocktemplate_blob'], timestamp)
    hashing, hash_nonce = timestamp_blob(template['blockhashing_blob'], timestamp)
    difficulty = template['difficulty']
    found = []; errors = []; counts = [0, 0]; finished = threading.Event(); guard = threading.Lock()
    started = time.monotonic(); deadline = started + 1200

    def search(index):
        vm = rx.vm(); local = bytearray(hashing)
        try:
            for nonce in range(index, 5000000, 2):
                if finished.is_set() or time.monotonic() >= deadline:
                    break
                local[hash_nonce:hash_nonce + 4] = nonce.to_bytes(4, 'little')
                digest = rx.digest(vm, local); counts[index] += 1
                if int.from_bytes(digest, 'little') * difficulty <= (1 << 256) - 1:
                    with guard:
                        if not found:
                            found.append((nonce, digest)); finished.set()
                    break
        except Exception as error:
            errors.append(repr(error)); finished.set()
        finally:
            rx.lib.randomx_destroy_vm(vm)
    workers = [threading.Thread(target=search, args=(i,)) for i in range(2)]
    for w in workers:
        w.start()
    for w in workers:
        w.join()
    assert not errors, errors
    assert found, ('block PoW budget exceeded', node, template['height'], difficulty)
    nonce, digest = found[0]; full[full_nonce:full_nonce + 4] = nonce.to_bytes(4, 'little')
    assert rpc(port, 'submit_block', [full.hex()])['status'] == 'OK'
    header = rpc(port, 'get_last_block_header')['block_header']
    assert header['height'] == template['height'] and header['nonce'] == nonce, (header, template['height'], nonce)
    row = {'node': node, 'height': template['height'], 'difficulty': difficulty, 'timestamp': timestamp, 'nonce': nonce,
           'pow_hash': digest.hex(), 'hash': header['hash'], 'cumulative_difficulty': header['cumulative_difficulty'],
           'hashes': sum(counts), 'elapsed_seconds': round(time.monotonic() - started, 2), 'num_txes': header['num_txes']}
    result.setdefault('mined_blocks', []).append(row)
    if len(result['mined_blocks']) % 10 == 0 or node != 'A':
        log(mined=node, height=row['height'], difficulty=difficulty, hashes=row['hashes'], cumulative=row['cumulative_difficulty'])
    snapshot()
    return row


def info(port):
    i = rpc(port, 'get_info')
    return {'height': i['height'], 'cumulative_difficulty': i['cumulative_difficulty'], 'top_hash': i['top_block_hash'],
            'difficulty': i['difficulty'], 'synchronized': i.get('synchronized'), 'offline': i.get('offline')}


def mine_pool(m, port, seconds, stop_when):
    stop_event.clear()
    t = threading.Thread(target=m.mine, args=(rx, stop_event)); t.start(); threads.append(t)
    started = time.monotonic()
    try:
        while time.monotonic() - started < seconds and not stop_event.is_set():
            time.sleep(5); snapshot()
            height = rpc(port, 'get_info')['height']
            shares = sum(r['meets_100000'] for r in m.accepted)
            log(phase=result['phase'], elapsed=round(time.monotonic() - started), hashes=m.hashes, stratum_accepted=len(m.accepted),
                shares_ge_100000=shares, height=height)
            if stop_when(height, shares):
                break
    finally:
        stop_event.set(); t.join(timeout=90)
    assert not t.is_alive()
    return round(time.monotonic() - started)


try:
    daemon('A', A, offline=True)
    i = rpc(A, 'get_info'); assert i['target'] == 90 and i['mainnet'] and i['height'] == 1
    genesis = rpc(A, 'get_block_header_by_height', {'height': 0})['block_header']['hash']
    result['genesis'] = genesis
    addresses = {}
    for name, port in [('w0', 19100), ('w1', 19101), ('sink', 19102)]:
        wallet(name, port)
        rpc(port, 'create_wallet', {'filename': name, 'password': PASSWORD, 'language': 'English'})
        addresses[name] = rpc(port, 'get_address')['address']
        rpc(port, 'close_wallet'); stop('wallet-' + name)
    assert len(set(addresses.values())) == 3
    result['addresses'] = addresses

    # ---- phase 1: pool payout to the miner's own wallet ----
    result['phase'] = '1_pool_payout'; snapshot()
    start_pools(addresses)
    m = Miner(22000, 'miner0'); live_miners.append(m)
    assert m.job['algo'] == 'rx/0' and m.job['height'] == 1 and m.job['seed_hash'] == genesis, m.job
    rx = RandomX(RXLIB, genesis)
    seconds = mine_pool(m, A, POOL_PHASE_BUDGET, lambda h, s: h >= POOL_TARGET_HEIGHT and s >= 1)
    assert m.error is None, m.error
    m.close()
    pool_log = (WORK / 'pool0.stdout.log').read_text(errors='replace')
    result['pool_phase'] = {'seconds': seconds, 'hashes': m.hashes, 'stratum_accepted': len(m.accepted),
                            'shares_ge_100000': sum(r['meets_100000'] for r in m.accepted),
                            'pool0_share_found_lines': len(re.findall(r'SHARE FOUND', pool_log)),
                            'pool0_mainchain_block_lines': len(re.findall(r'found a mainchain block', pool_log)),
                            'pool0_old_template_rollbacks': len(re.findall(r'using old block template', pool_log))}
    tipA = rpc(A, 'get_last_block_header')['block_header']
    paid = []
    for h in range(1, tipA['height'] + 1):
        block = rpc(A, 'get_block', {'height': h}); mtx = json.loads(block['json'])['miner_tx']
        paid.append({'height': h, 'hash': block['block_header']['hash'], 'difficulty': block['block_header']['difficulty'],
                     'timestamp': block['block_header']['timestamp'], 'miner_tx_hash': block['block_header']['miner_tx_hash'],
                     'vouts': [v['amount'] for v in mtx['vout']], 'unlock_time': mtx['unlock_time']})
    result['pool_blocks'] = paid
    wallet('w0', 19100); open_wallet('w0', 19100)
    wallet('w1', 19101); open_wallet('w1', 19101)
    w0 = incoming(19100); w1 = incoming(19101)
    bal0 = rpc(19100, 'get_balance'); bal1 = rpc(19101, 'get_balance')
    emission = rpc(A, 'get_coinbase_tx_sum', {'height': 0, 'count': rpc(A, 'get_info')['height']})
    check('pool_payout_to_own_wallet', bool(w0) and bal0['balance'] == sum(r[2] for r in w0) and bal0['unlocked_balance'] == 0
          and all(any(p['miner_tx_hash'] == r[0] for r in w0 + w1) for p in paid),
          {'w0_incoming': w0, 'w1_incoming': w1, 'w0_balance': bal0, 'w1_balance': bal1})
    check('pool_era_emission_reconciles', emission['emission_amount'] == tipA['height'] * REWARD and emission['fee_amount'] == 0
          and bal0['balance'] + bal1['balance'] == emission['emission_amount'], emission)
    assert w0, 'W0 must hold a pool coinbase for the remaining phases'

    # ---- phase 2: pool restart ----
    result['phase'] = '2_pool_restart'; snapshot()
    stop('pool1'); stop('pool0')
    start_pools(addresses)
    m2 = Miner(22000, 'miner0-after-pool-restart'); live_miners.append(m2)
    target = rpc(A, 'get_info')['height']; deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        with m2.lock:
            jh = m2.job['height']
        if jh == target:
            break
        time.sleep(1)
    check('pool_restart_job_at_tip', jh == target, {'job_height': jh, 'A_height': target})
    m2.close()

    # ---- phase 3: exact maturity boundary, then decoy maturity and spends ----
    result['phase'] = '3_maturity_boundary'; snapshot()
    h1 = min(r[1] for r in w0); hk = max(r[1] for r in w0)
    first_amount = sum(r[2] for r in w0 if r[1] == h1)
    clock = {'ts': int(time.time()) + FTL - 300}

    def confirm():
        row = mine_block(A, addresses['sink'], clock['ts'], 'A'); clock['ts'] += 1
        return row

    def expected_unlocked(height):
        return sum(r[2] for r in w0 if r[1] + UNLOCK <= height)

    while rpc(A, 'get_info')['height'] < h1 + UNLOCK - 1:
        confirm()
    height = rpc(A, 'get_info')['height']; assert height == h1 + UNLOCK - 1
    rpc(19100, 'refresh'); locked = rpc(19100, 'get_balance')
    refusal = rpc_error(19100, 'transfer', {'destinations': [{'address': addresses['w1'], 'amount': first_amount // 2}],
                                            'priority': 1, 'ring_size': RING})
    check('locked_one_block_before_maturity', locked['unlocked_balance'] == expected_unlocked(height) == 0
          and locked['blocks_to_unlock'] == hk + UNLOCK - height and refusal is not None,
          {'height': height, 'balance': locked, 'transfer_error': refusal})
    confirm()
    height = rpc(A, 'get_info')['height']; assert height == h1 + UNLOCK
    rpc(19100, 'refresh'); unlocked = rpc(19100, 'get_balance')
    check('unlocked_exactly_at_60', unlocked['unlocked_balance'] == expected_unlocked(height) == first_amount
          and unlocked['blocks_to_unlock'] == hk + UNLOCK - height,
          {'height': height, 'first_paid_height': h1, 'first_amount': first_amount, 'balance': unlocked})
    result['maturity'] = {'first_paid_height': h1, 'last_paid_height': hk, 'unlock_window': UNLOCK}
    while rpc(A, 'get_info')['height'] < h1 + UNLOCK + RING + 12:
        confirm()
    rpc(19100, 'refresh')
    amount = 4_000_000_000_000
    unrelayed = rpc(19100, 'transfer', {'destinations': [{'address': addresses['w1'], 'amount': amount}], 'priority': 1,
                                        'ring_size': RING, 'do_not_relay': True, 'get_tx_hex': True})
    assert unrelayed['tx_blob'] and unrelayed['fee'] > 0
    spend = rpc(19100, 'transfer', {'destinations': [{'address': addresses['w1'], 'amount': amount}], 'priority': 1,
                                    'ring_size': RING, 'get_tx_hex': True})
    assert spend['tx_hash'] != unrelayed['tx_hash']
    in_pool = [t['id_hash'] for t in (rest(A, '/get_transaction_pool', {}).get('transactions') or [])]
    assert spend['tx_hash'] in in_pool, in_pool
    row = confirm()
    block = rpc(A, 'get_block', {'height': row['height']})
    assert spend['tx_hash'] in json.loads(block['json'])['tx_hashes']
    rpc(19100, 'refresh'); rpc(19101, 'refresh')
    b0 = rpc(19100, 'get_balance'); b1 = rpc(19101, 'get_balance')
    check('spend_after_maturity_mined', b1['balance'] == amount and b0['balance'] == bal0['balance'] - amount - spend['fee'],
          {'w0': b0, 'w1': b1, 'spend_txid': spend['tx_hash'], 'fee': spend['fee'], 'block': row['height']})
    result['spend_before_reorg'] = {'txid': spend['tx_hash'], 'amount': amount, 'fee': spend['fee'],
                                    'block_height': row['height'], 'block_hash': row['hash']}
    result['unrelayed_signed_tx'] = {'txid': unrelayed['tx_hash'], 'fee': unrelayed['fee'],
                                     'tx_blob_sha256': hashlib.sha256(bytes.fromhex(unrelayed['tx_blob'])).hexdigest(),
                                     'tx_blob': unrelayed['tx_blob']}
    A_before = info(A); result['A_before_reorg'] = A_before
    snapshot()

    # ---- phase 4: private heavier chain on B ----
    result['phase'] = '4_private_heavier_chain_B'; snapshot()
    daemon('B', B, offline=True)
    assert rpc(B, 'get_block_header_by_height', {'height': 0})['block_header']['hash'] == genesis
    target_cum = A_before['cumulative_difficulty'] + 1
    hold = min(20000, max(2000, target_cum // 100))
    ts1 = int(time.time()) - 1_000_000; prev_ts = None
    while True:
        b = rpc(B, 'get_info')
        if b['cumulative_difficulty'] >= target_cum and b['height'] > A_before['height'] + 1:
            break
        assert b['height'] < 2000, 'private chain budget exceeded'
        next_diff = rpc(B, 'get_block_template', {'wallet_address': addresses['sink']})['difficulty']
        cum_after = b['cumulative_difficulty'] + next_diff
        # next_difficulty ~= ceil(cumulative * 90 / (ts - ts1)); steer toward `hold`, monotone, historical.
        ts = ts1 if b['height'] == 1 else max(prev_ts + 1, ts1 + (cum_after * 90 + hold - 1) // hold)
        assert ts < int(time.time()) + FTL - 300
        mine_block(B, addresses['sink'], ts, 'B'); prev_ts = ts
    B_chain = info(B); B_blocks = [r for r in result['mined_blocks'] if r['node'] == 'B']
    result['B_chain'] = dict(B_chain, blocks=len(B_blocks), hashes=sum(r['hashes'] for r in B_blocks), hold_difficulty=hold,
                             max_difficulty=max(r['difficulty'] for r in B_blocks))
    check('B_strictly_heavier_and_longer', B_chain['cumulative_difficulty'] > A_before['cumulative_difficulty']
          and B_chain['height'] > A_before['height'], {'A': A_before, 'B': B_chain})
    snapshot()

    # ---- phase 5: reorganization over real P2P; pools stay up across A's restart ----
    result['phase'] = '5_reorg_p2p'; snapshot()
    stop('daemon-B')
    stop('daemon-A'); daemon('A', A, offline=False, peer=B - 1)
    daemon('B', B, offline=False, peer=A - 1)
    tolerated.update({'pool0', 'pool1'})
    t0 = time.monotonic()
    wait(lambda: rpc(A, 'get_info')['top_block_hash'] == B_chain['top_hash'], 'A adopts B chain by P2P', seconds=600)
    A_after = info(A); reorg_seconds = round(time.monotonic() - t0, 1)
    orphaned = {}
    for p in paid + [{'height': result['spend_before_reorg']['block_height'], 'hash': result['spend_before_reorg']['block_hash']}]:
        hdr = rpc(A, 'get_block_header_by_hash', {'hash': p['hash']})['block_header']
        orphaned[p['hash']] = hdr['orphan_status']
    log_a = (WORK / 'daemon-A.log').read_text(errors='replace')
    result['reorg'] = {'A_after': A_after, 'seconds_to_adopt': reorg_seconds, 'orphan_status': orphaned,
                       'reorg_depth_blocks': A_before['height'] - 1,
                       'A_log_reorganize_lines': re.findall(r'REORGANIZE[^\n]*', log_a)[:5],
                       'A_log_peer_lines': len(re.findall(r'\[127\.0\.0\.1:' + str(B - 1), log_a))}
    check('p2p_reorg_orphans_every_paid_block', A_after['top_hash'] == B_chain['top_hash'] and all(orphaned.values())
          and rpc(A, 'get_block_header_by_height', {'height': h1})['block_header']['hash'] != paid[0]['hash'],
          {'A_after': A_after, 'orphaned': len(orphaned)})
    alive = {n: procs[n].poll() for n in ('pool0', 'pool1')}
    check('pools_alive_after_daemon_restart_and_reorg', all(v is None for v in alive.values()), alive)
    if all(v is None for v in alive.values()):
        try:
            wait(lambda: rpc(A, 'get_info')['synchronized'], 'A synchronized after reorg', seconds=180)
        except TimeoutError as error:
            result['reorg']['A_synchronized_timeout'] = repr(error)
        m3 = Miner(22000, 'miner0-after-reorg'); live_miners.append(m3)
        target = rpc(A, 'get_info')['height']; deadline = time.monotonic() + 180
        while time.monotonic() < deadline:
            with m3.lock:
                jh = m3.job['height']
            if jh == target:
                break
            time.sleep(1)
        check('pool_job_on_new_tip_after_reorg', jh == target, {'job_height': jh, 'A_height': target, 'A': info(A)})
        if jh == target:
            mine_pool(m3, A, 300, lambda h, s: h > target)
            new_tip = info(A)
            check('pool_block_found_on_new_chain', new_tip['height'] > target and m3.error is None and
                  rpc(B, 'get_info')['top_block_hash'] == new_tip['top_hash'],
                  {'A': new_tip, 'B': info(B), 'miner_error': m3.error})
        m3.close()
        pool_log = (WORK / 'pool0.stdout.log').read_text(errors='replace')
        after = pool_log.split('miner0-after-reorg', 1)[-1] if 'miner0-after-reorg' in pool_log else ''
        result['reorg']['pool0_after_reorg'] = {'old_template_rollbacks_total': len(re.findall(r'using old block template', pool_log)),
                                                'bootstrap_lookup_warnings_total': len(re.findall(r"couldn't get mainchain difficulty", pool_log)),
                                                'error_lines': re.findall(r'[^\n]*(?:ERROR|PANIC|Meownero)[^\n]*', pool_log)[-5:]}
    snapshot()

    # ---- phase 6: wallets after orphaning ----
    result['phase'] = '6_wallets_after_orphaning'; snapshot()
    result['reorg']['A_mempool_after_reorg'] = [t['id_hash'] for t in (rest(A, '/get_transaction_pool', {}).get('transactions') or [])]
    rpc(19100, 'refresh'); rpc(19101, 'refresh')
    in0 = incoming(19100); in1 = incoming(19101)
    b0 = rpc(19100, 'get_balance'); b1 = rpc(19101, 'get_balance')
    orphan_txids = {r[0] for r in w0} | {result['spend_before_reorg']['txid']}
    post_blocks = rpc(A, 'get_info')['height'] - B_chain['height']
    check('w0_orphaned_receipts_removed', not (orphan_txids & {r[0] for r in in0}), {'incoming_after': in0})
    check('w0_balance_is_post_reorg_receipts_only', b0['balance'] == post_blocks * REWARD and
          all(r[1] >= B_chain['height'] for r in in0), {'balance': b0, 'post_reorg_pool_blocks': post_blocks})
    check('w1_received_payment_orphaned', b1['balance'] == 0 and not in1, {'balance': b1, 'incoming': in1})
    refusal = rpc_error(19100, 'transfer', {'destinations': [{'address': addresses['w1'], 'amount': amount}], 'priority': 1, 'ring_size': RING})
    check('w0_spend_of_orphaned_funds_refused', refusal is not None, refusal)
    raw = rest(A, '/send_raw_transaction', {'tx_as_hex': result['unrelayed_signed_tx']['tx_blob'], 'do_not_relay': False})
    check('daemon_rejects_presigned_spend_of_orphaned_coinbase', raw.get('status') != 'OK', raw)
    rpc(19100, 'close_wallet'); open_wallet('w0', 19100)
    b0r = rpc(19100, 'get_balance')
    check('w0_reopen_consistent', b0r['balance'] == b0['balance'] and incoming(19100) == in0, b0r)
    wallet('sink', 19102); open_wallet('sink', 19102)
    bs = rpc(19102, 'get_balance'); ins = incoming(19102)
    check('sink_wallet_sees_exactly_B_coinbases', bs['balance'] == (B_chain['height'] - 1) * REWARD and len(ins) == B_chain['height'] - 1
          and all(r[1] < B_chain['height'] for r in ins), {'balance': bs, 'receipts': len(ins)})
    final = rpc(A, 'get_info'); sums = rpc(A, 'get_coinbase_tx_sum', {'height': 0, 'count': final['height']})
    check('post_reorg_emission_reconciles', sums['emission_amount'] == (final['height'] - 1) * REWARD and sums['fee_amount'] == 0
          and sums['emission_amount'] == bs['balance'] + b0['balance'] + b1['balance'], sums)
    result['A_final'] = info(A); result['B_final'] = info(B)
    result['result'] = 'PASS_F4_REORG_MATURITY_RESTART' if all(v == 'PASS' for v in result['checks'].values()) else 'FAIL'
    result['phase'] = 'complete'
    log(result=result['result'], checks=result['checks'])
except BaseException as error:
    result['result'] = 'FAIL'; result['failure_type'] = type(error).__name__; result['failure'] = repr(error)[:2000]
    raise
finally:
    stop_event.set()
    for t in threads:
        t.join(timeout=90)
    for m in live_miners:
        m.close()
    if rx and all(not t.is_alive() for t in threads):
        rx.close()
    cleanup = []
    for name in list(procs)[::-1]:
        try:
            stop(name)
        except Exception as e:
            cleanup.append(str(e))
    result['cleanup_errors'] = cleanup; snapshot()
    if cleanup:
        raise RuntimeError(cleanup)
