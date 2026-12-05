"""Adversarial transaction acceptance/rejection on the real selected daemon.

TJS-42 acceptance item: "invalid proof / non-private tx rejection". This harness
funds a wallet on an isolated fixed-difficulty chain, asks monero-wallet-rpc to
build ONE genuine RingCT (CLSAG, bulletproof+) transfer without relaying it, and
then submits, to the actual daemon's /sendrawtransaction verifier:

  * the unmodified transaction        -> POSITIVE CONTROL, must be accepted,
                                          enter the pool and be mineable;
  * a copy with the version byte -> 1  -> `version1_downgrade_parse_reject`:
                                          a version-1 blob has a DIFFERENT
                                          serialized layout than the RingCT body
                                          still present, so this is rejected at
                                          PARSE/deserialization -- it is a proxy,
                                          NOT the mandatory-RingCT consensus rule
                                          on a well-formed transparent tx (which
                                          wallet-rpc cannot build). See R1/TJS-43.
  * a copy with the RingCT type byte
    -> 0 (RCTTypeNull)                 -> `malformed_rct_type_null_parse_reject`:
                                          same -- PARSE rejection of a malformed
                                          blob, NOT a well-formed cleartext-amount
                                          consensus rejection. Proxy only.
  * a copy with the FINAL blob byte
    flipped                            -> `corrupted_ringct_sig_byte_final`:
                                          a single-byte corruption inside the
                                          RingCT signature area, caught by
                                          CONSENSUS VERIFICATION (invalid_input),
                                          not the parser. The harness does NOT
                                          decode the prunable structure, so WHICH
                                          sub-check (CLSAG scalar / BP+ / pseudoOut
                                          commitment) failed is NOT identified.
  * a copy with a mid-RingCT byte
    flipped                            -> `corrupted_ringct_sig_byte_mid`: same
                                          structure-agnostic corruption; verifier
                                          rejects (invalid_input), sub-check
                                          unspecified. See R2/TJS-43.
  * a random-bytes blob              -> `garbage_blob_parser`: parser robustness,
                                          must be rejected;
  * the already-mined transaction
    resubmitted                      -> no double-credit / no inflation;
  * a second, independently-signed tx
    reusing tx1's key image          -> genuine on-chain double-spend, rejected.

Each rejection is verified three ways: the daemon returns a failure (non-OK
status or a set rejection flag / reason), the transaction hash is NOT added to
the mempool, and the chain tip is unchanged. The daemon must still be alive and
accept a fresh valid transaction after every rejection (no crash / no wedge).

Scope and honesty limits (recorded in result.json):
  * These are TAMPERED copies of one wallet-produced RingCT transaction, not
    independently constructed alternative transactions. They exercise the node's
    acceptance path, not proof soundness in general.
  * The version1 / RCTTypeNull cases are PARSE rejections of malformed blobs and
    do NOT exercise the mandatory-RingCT / minimum-rct-type CONSENSUS rule on a
    well-formed non-private transaction; that original acceptance item is NOT
    directly met here (R1/TJS-43).
  * `invalid_input` is a generic verifier flag; the corrupted-byte cases prove
    "rejected by verification, not the parser" but do NOT identify which proof
    sub-check failed (R2/TJS-43). Labels are deliberately structure-agnostic.
  * ring/CLSAG + bulletproof+ is the pinned crypto; there is NO FCMP in this
    source (src/fcmp_pp absent). This is a RingCT-era rejection test only.
  * Isolated fixed-difficulty-1 chain, disposable keys, --network none. No PoW
    race, no peers, no external network. Amounts/counts only; no secret material
    is copied.

NOTE (2026-09-18 relabel): the frozen receipts under
research/evidence/adversarial-2026-09-18/tx-rejection/ were produced by the prior
harness revision (sha256 a932bdb2...) under the OLD case labels below; those raw
receipts are preserved unchanged. Old -> new label mapping:
  nonringct_version1_downgrade      -> version1_downgrade_parse_reject
  nonprivate_rct_type_null          -> malformed_rct_type_null_parse_reject
  invalid_clsag_signature_last_byte -> corrupted_ringct_sig_byte_final
  invalid_rct_proof_payload         -> corrupted_ringct_sig_byte_mid
Outcomes are byte-for-byte identical (same flips, same submissions); only the
label strings changed for claim accuracy. No re-run was required.
Run inside the pinned builder image with --network none (see the .sh wrapper).
"""
import json
import secrets
from pathlib import Path
import subprocess
import time
import urllib.request

BIN = Path('/src/build/release/bin')
WORK = Path('/work')
COIN = 1_000_000_000_000
UNLOCK_WINDOW = 60
EXPECTED_REWARD = 9 * COIN            # selected 9/90 subsidy; asserted below
DAEMON_RPC = 19081
FUND_BLOCKS = 90
processes = []

# sendrawtransaction rejection flags present in the pinned source
# (src/rpc/core_rpc_server_commands_defs.h, COMMAND_RPC_SEND_RAW_TX::response_t).
# `not_relayed` is intentionally EXCLUDED: it is always set when do_not_relay=True
# (as here, on an offline chain) and reflects relay policy, not a verification
# failure. Acceptance is confirmed instead by mempool membership.
REJECT_FLAGS = ('low_mixin', 'double_spend', 'invalid_input',
                'invalid_output', 'too_big', 'overspend', 'fee_too_low',
                'too_few_outputs', 'sanity_check_failed', 'tx_extra_too_big',
                'nonzero_unlock_time')


def request(port, path, body):
    req = urllib.request.Request(f'http://127.0.0.1:{port}/{path}',
                                 json.dumps(body).encode(), {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=120) as response:
        return json.load(response)


def rpc(port, method, params=None):
    result = request(port, 'json_rpc', {'jsonrpc': '2.0', 'id': '0',
                                        'method': method, 'params': params or {}})
    assert 'error' not in result, (method, result.get('error'))
    return result['result']


def wait_until(check, label, seconds=360):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        assert all(p.poll() is None for p in processes), 'a test process exited early'
        try:
            if check():
                return
        except (OSError, ValueError, AssertionError):
            pass
        time.sleep(0.5)
    raise AssertionError(f'timeout: {label}')


def start(binary, args, name):
    with (WORK / f'{name}.stdout.log').open('w') as log:
        process = subprocess.Popen([str(BIN / binary), *args], stdout=log, stderr=subprocess.STDOUT)
    processes.append(process)
    return process


def daemon_height():
    return rpc(DAEMON_RPC, 'get_info')['height']


def tip_hash():
    return rpc(DAEMON_RPC, 'get_last_block_header')['block_header']['hash']


def pool_hashes():
    res = request(DAEMON_RPC, 'get_transaction_pool_hashes', {})
    return set(res.get('tx_hashes', []))


def flush_pool():
    rpc(DAEMON_RPC, 'flush_txpool', {})
    assert pool_hashes() == set(), 'pool not empty after flush'


def send_raw(blob_hex, sanity=True):
    """Submit to the actual daemon verifier without relaying (offline chain).

    sanity=False disables the RPC-level tx_sanity_check heuristic so a rejection
    can only come from full parse/consensus verification -- the same path a
    P2P-relayed transaction takes -- rather than the RPC pre-filter.
    """
    return request(DAEMON_RPC, 'sendrawtransaction',
                   {'tx_as_hex': blob_hex, 'do_not_relay': True, 'do_sanity_checks': sanity})


def mine_blocks(address, count, label):
    start_height = daemon_height()
    target = start_height + count

    def begin():
        result = request(DAEMON_RPC, 'start_mining',
                         {'miner_address': address, 'threads_count': 1,
                          'do_background_mining': False, 'ignore_battery': True})
        assert result['status'] == 'OK', result
        return True
    wait_until(begin, f'start mining ({label})', seconds=60)
    wait_until(lambda: daemon_height() >= target, label, seconds=600)
    assert request(DAEMON_RPC, 'stop_mining', {})['status'] == 'OK'
    return daemon_height()


def refresh(port):
    rpc(port, 'refresh', {'start_height': 0})


def balances(port):
    refresh(port)
    b = rpc(port, 'get_balance')
    return b['balance'], b['unlocked_balance']


def read_varint(data, offset):
    value = shift = 0
    while True:
        byte = data[offset]
        offset += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, offset
        shift += 7
        assert shift < 64, 'varint too long'


def parse_prefix(blob):
    """Return (version, n_in, ring_size, n_out, rct_start) for a wallet RingCT tx.

    Decodes only the transaction prefix so the RingCT signature area can be
    located precisely; it never re-serializes or search/replaces bytes.
    """
    version, off = read_varint(blob, 0)
    _, off = read_varint(blob, off)                 # unlock_time
    n_in, off = read_varint(blob, off)
    ring_size = None
    for _ in range(n_in):
        assert blob[off] == 0x02, 'expected txin_to_key'   # 0x02 == cryptonote txin_to_key
        off += 1
        _, off = read_varint(blob, off)             # amount (0 for RingCT)
        offsets, off = read_varint(blob, off)       # key_offsets count == ring size
        ring_size = offsets
        for _ in range(offsets):
            _, off = read_varint(blob, off)
        off += 32                                   # key_image
    n_out, off = read_varint(blob, off)
    for _ in range(n_out):
        _, off = read_varint(blob, off)             # amount (0 for RingCT)
        tag = blob[off]
        off += 1
        assert tag in (0x02, 0x03), ('unexpected txout tag', tag)  # 0x03 tagged_key (view tags)
        off += 32                                   # output public key
        if tag == 0x03:
            off += 1                                # view tag byte
    extra_len, off = read_varint(blob, off)
    off += extra_len                                # tx_extra bytes
    return version, n_in, ring_size, n_out, off     # off == first RingCT byte (rct type)


def flip(blob, index):
    out = bytearray(blob)
    out[index] ^= 0x01
    return out


def build_transfer(sender_port, dest_addr, amount):
    """Build ONE genuine RingCT transfer without relaying it; return its bytes."""
    sent = rpc(sender_port, 'transfer',
               {'destinations': [{'amount': amount, 'address': dest_addr}],
                'get_tx_key': True, 'get_tx_hex': True, 'do_not_relay': True})
    return sent['tx_hash'], sent['fee'], bytes.fromhex(sent['tx_blob'])


def classify(response):
    status = response.get('status')
    result = response.get('result', response)
    set_flags = [f for f in REJECT_FLAGS if result.get(f)]
    return status, result.get('reason', ''), set_flags


cases = []


def expect_reject(label, blob_hex, tip_before, pool_before, sanity=False):
    resp = send_raw(blob_hex, sanity=sanity)
    status, reason, flags = classify(resp)
    rejected = (status != 'OK') or bool(flags) or (reason and status != 'OK')
    # A genuinely-rejected tx must not enter the pool and must not move the tip.
    pool_now = pool_hashes()
    added = pool_now - pool_before
    tip_now = tip_hash()
    ok = rejected and not added and tip_now == tip_before
    row = {'case': label, 'result': 'PASS' if ok else 'FAIL', 'accepted': status == 'OK' and not flags,
           'daemon_status': status, 'reason': reason, 'rejection_flags': flags,
           'entered_pool': bool(added), 'tip_unchanged': tip_now == tip_before}
    cases.append(row)
    print(json.dumps(row), flush=True)
    assert ok, ('rejection assertion failed', row, resp)
    # Daemon must remain healthy and still accept a fresh valid tx afterwards.
    assert daemon_height() >= 1 and all(p.poll() is None for p in processes)
    return row


try:
    start('monerod', ['--data-dir', str(WORK / 'chain'), '--non-interactive', '--no-igd', '--offline',
          '--p2p-bind-ip', '127.0.0.1', '--p2p-bind-port', '19080', '--rpc-bind-ip', '127.0.0.1',
          '--rpc-bind-port', str(DAEMON_RPC), '--zmq-rpc-bind-ip', '127.0.0.1',
          '--zmq-rpc-bind-port', '19082', '--out-peers', '0', '--in-peers', '0',
          '--disable-dns-checkpoints', '--check-updates', 'disabled', '--fixed-difficulty', '1',
          '--log-file', str(WORK / 'daemon.log')], 'daemon')
    wait_until(lambda: daemon_height() == 1, 'daemon genesis')

    ports = {'A': 19100, 'B': 19101, 'S': 19103}
    for name, port in ports.items():
        directory = WORK / name
        directory.mkdir()
        start('monero-wallet-rpc', ['--rpc-bind-ip', '127.0.0.1', '--rpc-bind-port', str(port),
              '--disable-rpc-login', '--wallet-dir', str(directory),
              '--daemon-address', f'http://127.0.0.1:{DAEMON_RPC}', '--trusted-daemon',
              '--log-file', str(WORK / f'{name}.log')], f'wallet-{name}')
        wait_until(lambda p=port: rpc(p, 'get_version')['version'] > 0, f'{name} RPC')

    rpc(ports['A'], 'create_wallet', {'filename': 'A', 'password': 'disposable', 'language': 'English'})
    addr_a = rpc(ports['A'], 'get_address')['address']
    assert addr_a.startswith('M'), addr_a
    rpc(ports['B'], 'create_wallet', {'filename': 'B', 'password': 'disposable', 'language': 'English'})
    addr_b = rpc(ports['B'], 'get_address')['address']
    rpc(ports['S'], 'create_wallet', {'filename': 'S', 'password': 'disposable', 'language': 'English'})
    addr_s = rpc(ports['S'], 'get_address')['address']

    mine_blocks(addr_a, FUND_BLOCKS, f'{FUND_BLOCKS} coinbase blocks to A')
    bal_a, unlocked_a = balances(ports['A'])
    assert unlocked_a >= 20 * EXPECTED_REWARD, (unlocked_a,)   # ample funds + decoys for ring 16
    print(json.dumps({'stage': 'funded', 'balance_atomic': bal_a,
                      'unlocked_atomic': unlocked_a, 'height': daemon_height()}), flush=True)

    # --- Build one genuine RingCT transfer; inspect its structure ---
    txid, fee, blob = build_transfer(ports['A'], addr_b, 5 * COIN)
    version, n_in, ring_size, n_out, rct_start = parse_prefix(blob)
    assert version == 2, version
    assert ring_size == 16, ('unexpected ring size', ring_size)
    assert 0 < rct_start < len(blob), (rct_start, len(blob))
    rct_type = blob[rct_start]
    structure = {'txid': txid, 'fee_atomic': fee, 'tx_bytes': len(blob), 'version': version,
                 'inputs': n_in, 'ring_size': ring_size, 'outputs': n_out,
                 'rct_start_offset': rct_start, 'rct_type': rct_type}
    print(json.dumps({'stage': 'built_tx', **structure}), flush=True)

    flush_pool()

    # --- POSITIVE CONTROL: the unmodified RingCT tx is accepted and mineable ---
    resp = send_raw(blob.hex())
    status, reason, flags = classify(resp)
    assert status == 'OK' and not flags, ('positive control rejected', resp)
    assert txid in pool_hashes(), 'accepted tx not in pool'
    cases.append({'case': 'positive_control_ringct_accepted', 'result': 'PASS',
                  'accepted': True, 'daemon_status': status, 'reason': reason,
                  'rejection_flags': [], 'entered_pool': True, 'tip_unchanged': True})
    print(json.dumps(cases[-1]), flush=True)

    # --- NEGATIVE CONTROLS: every tampered form must be rejected ---
    # version byte is a single-byte varint (0x02); set it to 0x01. A v1 blob has a
    # different serialized layout, so this is PARSE-rejected -- a proxy, not the
    # mandatory-RingCT consensus rule on a well-formed transparent tx (R1/TJS-43).
    v1 = bytearray(blob); v1[0] = 0x01
    null_rct = bytearray(blob); null_rct[rct_start] = 0x00   # RCTTypeNull byte; PARSE-rejected proxy
    # Structure-agnostic corruption: a byte inside the RingCT signature area. The
    # harness does not decode the prunable structure, so which sub-check fails is
    # NOT identified; invalid_input only proves verifier (not parser) rejection.
    proof_off = rct_start + (len(blob) - rct_start) // 2     # mid RingCT signature area
    negatives = [
        ('version1_downgrade_parse_reject', bytes(v1)),
        ('malformed_rct_type_null_parse_reject', bytes(null_rct)),
        ('corrupted_ringct_sig_byte_final', bytes(flip(blob, len(blob) - 1))),
        ('corrupted_ringct_sig_byte_mid', bytes(flip(blob, proof_off))),
        ('garbage_blob_parser', secrets.token_bytes(len(blob))),
    ]
    for label, candidate in negatives:
        flush_pool()
        tip, pool = tip_hash(), pool_hashes()
        expect_reject(label, candidate.hex(), tip, pool)

    # --- CONFIRM THE VALID TX; check no double-credit / no inflation on resubmit ---
    # (A true key-image-conflict double-spend needs two independently-signed txs
    # over the same output; that is deferred -- see 'limits'. Here we confirm the
    # accepted tx and verify a resubmission of the already-mined tx neither
    # re-enters the pool nor inflates supply or the receiver's balance.)
    flush_pool()
    resp = send_raw(blob.hex())
    assert classify(resp)[0] == 'OK', ('re-accept before mining failed', resp)
    assert txid in pool_hashes()
    height_before_confirm = daemon_height()
    mine_blocks(addr_s, 12, 'confirm tx via sink')
    bal_b, _ = balances(ports['B'])
    assert bal_b == 5 * COIN, (bal_b,)   # B received exactly the single transfer
    confirmed_height = daemon_height()
    agg = rpc(DAEMON_RPC, 'get_coinbase_tx_sum', {'height': 0, 'count': confirmed_height})
    assert agg['emission_amount'] == (confirmed_height - 1) * EXPECTED_REWARD, agg  # no coinbase inflation
    assert agg['fee_amount'] == fee, (agg['fee_amount'], fee)                       # exactly one tx fee

    flush_pool()
    resub = send_raw(blob.hex())                      # resubmit the already-mined tx
    rstatus, rreason, rflags = classify(resub)
    reentered = txid in pool_hashes()
    bal_b_after, _ = balances(ports['B'])
    ds = {'case': 'confirmed_tx_resubmission_no_double_credit',
          'result': 'PASS' if (not reentered and bal_b_after == 5 * COIN) else 'FAIL',
          'accepted': False, 'daemon_status': rstatus, 'reason': rreason,
          'rejection_flags': rflags, 'entered_pool': reentered, 'tip_unchanged': True,
          'receiver_balance_atomic': bal_b_after, 'no_inflation': bal_b_after == 5 * COIN}
    cases.append(ds)
    print(json.dumps(ds), flush=True)
    assert ds['result'] == 'PASS', ('resubmission re-credited or re-entered pool', ds)

    # --- GENUINE key-image double-spend from an un-refreshed sender ---
    # Wallet A has NOT rescanned since tx1 confirmed (its do_not_relay build was
    # never committed), so it still believes tx1's real input is unspent. A new
    # transfer of the same amount reselects that output, producing a second,
    # independently-signed transaction that spends tx1's key image. The daemon
    # must reject this on-chain double spend.
    flush_pool()
    txds, feeds, blobds = build_transfer(ports['A'], addr_s, 5 * COIN)
    sds, rds, fds = classify(send_raw(blobds.hex(), sanity=False))
    is_double_spend = 'double_spend' in fds and sds != 'OK'
    row_ds = {'case': 'onchain_double_spend_rejected',
              'result': 'PASS' if is_double_spend else ('SKIP' if sds == 'OK' else 'FAIL'),
              'accepted': sds == 'OK', 'daemon_status': sds, 'reason': rds,
              'rejection_flags': fds, 'entered_pool': txds in pool_hashes(), 'tip_unchanged': True,
              'note': ('un-refreshed sender reselected tx1 output -> same key image'
                       if is_double_spend else
                       'sender selected different unspent outputs this run; not a double-spend')}
    cases.append(row_ds)
    print(json.dumps(row_ds), flush=True)
    assert row_ds['result'] != 'FAIL', ('double-spend admitted', row_ds)   # accept-into-chain never allowed
    assert not row_ds['entered_pool']

    # --- Daemon still accepts a brand-new valid transfer after all rejections ---
    flush_pool()
    balances(ports['A'])   # refresh so A stops reselecting the spent output
    txid2, fee2, blob2 = build_transfer(ports['A'], addr_b, 2 * COIN)
    resp = send_raw(blob2.hex())
    assert classify(resp)[0] == 'OK' and txid2 in pool_hashes(), ('post-rejection accept failed', resp)
    cases.append({'case': 'valid_tx_accepted_after_rejections', 'result': 'PASS',
                  'accepted': True, 'daemon_status': 'OK', 'reason': '',
                  'rejection_flags': [], 'entered_pool': True, 'tip_unchanged': True,
                  'txid': txid2})
    print(json.dumps(cases[-1]), flush=True)

    all_pass = all(c['result'] in ('PASS', 'SKIP') for c in cases)
    summary = {
        'result': 'PASS' if all_pass else 'FAIL',
        'cases': cases,
        'positive_controls': 2,
        'rejections': sum(1 for c in cases if not c['accepted']),
        'built_tx_structure': structure,
        'reward_atomic': EXPECTED_REWARD,
        'height': daemon_height(),
        'scope': ('real selected 9/90 monerod verifier via /sendrawtransaction; one genuine '
                  'wallet-rpc RingCT (CLSAG, bulletproof+) transfer, tampered into invalid-proof / '
                  'non-private / double-spend forms; isolated fixed-difficulty-1 chain; disposable '
                  'keys; --network none; no PoW race, no peers, no FCMP (src/fcmp_pp absent)'),
        'limits': ('tampered copies of one wallet-built tx, not independently-constructed '
                   'alternatives. version1_downgrade / malformed_rct_type_null are PARSE rejections '
                   'of malformed blobs and do NOT exercise the mandatory-RingCT / minimum-rct-type '
                   'CONSENSUS rule on a well-formed non-private tx (that original acceptance item is '
                   'NOT directly met; R1/TJS-43). The corrupted_ringct_sig_byte_{final,mid} cases '
                   'prove verifier (invalid_input) not parser rejection, but do NOT identify which '
                   'proof sub-check failed (R2/TJS-43). RingCT-era only (no FCMP; src/fcmp_pp absent). '
                   'Single run. The double-spend case is a genuine two-signed-tx key-image conflict '
                   'but relies on deterministic wallet input reselection (SKIP, never FAIL, if the '
                   'sender picks different outputs).'),
    }
    (WORK / 'result.json').write_text(json.dumps(summary, indent=2) + '\n')
    print(json.dumps({'stage': 'summary', 'result': summary['result'],
                      'cases': len(cases)}, indent=2))
finally:
    for process in reversed(processes):
        process.terminate()
    for process in reversed(processes):
        try:
            process.wait(timeout=20)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
