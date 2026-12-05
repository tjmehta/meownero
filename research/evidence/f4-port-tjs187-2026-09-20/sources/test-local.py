#!/usr/bin/env python3
"""Real local pool integration. Private wallet files stay in /private tmpfs."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from local_miner import Miner, RandomX

parser = argparse.ArgumentParser()
parser.add_argument('--seconds', type=int, default=0)
args = parser.parse_args()
WORK = Path('/work'); BIN = Path('/node/build/release/bin'); PRIVATE = Path('/private')
procs = {}; miners = []; threads = []; stop_event = threading.Event(); rx = None
result = {'scope': 'local selected 9/90; native DAA; actual RandomX/P2Pool; no fixed difficulty', 'checks': {}, 'result': 'PENDING'}

def rpc(port, method, params=None):
    data = json.dumps({'jsonrpc':'2.0','id':'0','method':method,'params':params or {}}).encode()
    req = urllib.request.Request(f'http://127.0.0.1:{port}/json_rpc', data, {'Content-Type':'application/json'})
    with urllib.request.urlopen(req, timeout=60) as response: res = json.load(response)
    if res.get('error'): raise RuntimeError((method, res['error']))
    return res['result']

def start(name, cmd):
    with (WORK / (name+'.stdout.log')).open('a') as log:
        procs[name] = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT)
    return procs[name]

def stop(name):
    proc = procs.pop(name)
    if proc.poll() is None:
        proc.terminate()
        try: proc.wait(timeout=30)
        except subprocess.TimeoutExpired: proc.kill(); proc.wait()
    (WORK/(name+'.exit')).write_text(str(proc.returncode)+'\n')
    assert proc.returncode == 0, (name, proc.returncode)

def wait(check, label, seconds=180):
    deadline = time.monotonic()+seconds
    while time.monotonic()<deadline:
        for name,p in procs.items(): assert p.poll() is None, (name,'exited',p.returncode)
        try:
            if check(): return
        except (OSError, ValueError): pass
        time.sleep(.5)
    raise TimeoutError(label)

def wallet(name, port):
    path=PRIVATE/name;path.mkdir(mode=0o700,exist_ok=True)
    start('wallet-'+name,[str(BIN/'monero-wallet-rpc'),'--wallet-dir',str(path),'--rpc-bind-ip','127.0.0.1','--rpc-bind-port',str(port),'--disable-rpc-login','--rpc-ssl','disabled','--daemon-address','http://127.0.0.1:19081','--trusted-daemon','--log-level','0','--max-concurrency','1','--log-file',str(WORK/('wallet-'+name+'.log'))])
    wait(lambda: rpc(port,'get_version')['version']>0,'wallet '+name)

def pool(index, address):
    data=WORK/('pool'+str(index));data.mkdir(exist_ok=True)
    start('pool'+str(index),['/pool/build-local/p2pool','--wallet',address,'--host','127.0.0.1','--rpc-port','19081','--zmq-port','19083','--p2p',f'127.0.0.1:{21000+index}','--stratum',f'127.0.0.1:{22000+index}','--addpeers',f'127.0.0.1:{21001-index}','--data-dir',str(data),'--light-mode','--full-validation','--no-color','--no-cache','--loglevel','4'])

def connectable(port):
    with socket.create_connection(('127.0.0.1',port),timeout=.3): return True

def read_varint(blob, offset):
    n = shift = 0
    while True:
        b = blob[offset]; offset += 1; n |= (b & 127) << shift
        if b < 128: return n, offset
        shift += 7
        assert shift < 64

def varint(n):
    out = bytearray()
    while n >= 128: out.append((n & 127) | 128); n >>= 7
    out.append(n); return out

def timestamp_blob(encoded, timestamp):
    blob = bytearray.fromhex(encoded); offset = 0
    for _ in range(2): _, offset = read_varint(blob, offset)
    _, end = read_varint(blob, offset)
    blob[offset:end] = varint(timestamp)
    return blob, offset + len(varint(timestamp)) + 32

def mine_confirmation(address, timestamp):
    template = rpc(19081, 'get_block_template', {'wallet_address': address})
    assert template['seed_hash'] == rx.seed
    full, full_nonce = timestamp_blob(template['blocktemplate_blob'], timestamp)
    hashing, hash_nonce = timestamp_blob(template['blockhashing_blob'], timestamp)
    difficulty = template['difficulty']
    found=[];errors=[];counts=[0,0];finished=threading.Event();guard=threading.Lock()
    started=time.monotonic();deadline=started+1200
    def search(index):
        vm=rx.vm();local=bytearray(hashing)
        try:
            for nonce in range(index,5000000,2):
                if finished.is_set() or time.monotonic()>=deadline:break
                local[hash_nonce:hash_nonce+4]=nonce.to_bytes(4,'little')
                digest=rx.digest(vm,local);counts[index]+=1
                if int.from_bytes(digest,'little')*difficulty<=(1<<256)-1:
                    with guard:
                        if not found:found.append((nonce,digest));finished.set()
                    break
        except Exception as error:
            errors.append(type(error).__name__);finished.set()
        finally:rx.lib.randomx_destroy_vm(vm)
    workers=[threading.Thread(target=search,args=(i,)) for i in range(2)]
    for worker in workers:worker.start()
    while any(worker.is_alive() for worker in workers):
        for worker in workers:worker.join(timeout=5)
        result['confirmation_search']={'height':template['height'],'difficulty':difficulty,
            'hashes':sum(counts),'elapsed_seconds':round(time.monotonic()-started,2),'limit_seconds':1200}
        snapshot()
    assert not errors,errors
    assert found,'confirmation PoW budget exceeded'
    nonce,digest=found[0];full[full_nonce:full_nonce+4]=nonce.to_bytes(4,'little')
    assert rpc(19081,'submit_block',[full.hex()])['status']=='OK'
    row={'height':template['height'],'difficulty':difficulty,'nonce':nonce,'timestamp':timestamp,
         'pow_hash':digest.hex(),'block_blob':full.hex(),'hashes':sum(counts),'elapsed_seconds':round(time.monotonic()-started,2)}
    result.setdefault('confirmation_blocks',[]).append(row)
    snapshot()
    print(json.dumps({'phase':result.get('phase'),'accepted_height':template['height'],'difficulty':difficulty,'hashes':sum(counts)}),flush=True)

def incoming(port):
    return sorted((r['txid'],r['height'],r['amount'],r['type']) for r in rpc(port,'get_transfers',{'in':True}).get('in',[]))

def snapshot():
    result['miners']=[{'name':m.name,'hashes':m.hashes,'accepted':m.accepted,'attempts':m.attempts,'error':m.error,'duplicate':m.duplicate} for m in miners]
    (WORK/'result.json.tmp').write_text(json.dumps(result,indent=2)+'\n')
    (WORK/'result.json.tmp').replace(WORK/'result.json')

try:
    start('daemon',[str(BIN/'monerod'),'--data-dir',str(WORK/'chain'),'--offline','--non-interactive','--no-igd','--disable-dns-checkpoints','--check-updates','disabled','--max-concurrency','1','--p2p-bind-ip','127.0.0.1','--p2p-bind-port','19080','--rpc-bind-ip','127.0.0.1','--rpc-bind-port','19081','--rpc-ssl','disabled','--zmq-rpc-bind-ip','127.0.0.1','--zmq-rpc-bind-port','19082','--zmq-pub','tcp://127.0.0.1:19083','--log-level','1','--log-file',str(WORK/'daemon.log')])
    wait(lambda: rpc(19081,'get_info')['height']==1,'fresh daemon')
    info=rpc(19081,'get_info'); assert info['target']==90 and info['mainnet']
    addresses=[];seeds=[]
    for i in range(2):
        name=str(i);port=19100+i
        wallet(name,port)
        rpc(port,'create_wallet',{'filename':'wallet','password':'local-test-only','language':'English'})
        addresses.append(rpc(port,'get_address')['address'])
        seeds.append(rpc(port,'query_key',{'key_type':'mnemonic'})['key'])
        assert len(seeds[-1].split())==25
        rpc(port,'close_wallet');stop('wallet-'+name)
    assert addresses[0]!=addresses[1]
    for i in range(2):pool(i,addresses[i])
    for i in range(2):wait(lambda i=i:connectable(22000+i),'stratum '+str(i),seconds=240)
    # Let the explicit pool peer handshake finish before opening miners.
    time.sleep(3)
    miners=[Miner(22000+i,'miner'+str(i)) for i in range(2)]
    assert miners[0].job['seed_hash']==miners[1].job['seed_hash']
    assert all(m.job['algo']=='rx/0' and m.job['height']==1 for m in miners)
    result['checks']['two_pool_startup_and_stratum_login']='PASS'
    print('Two patched pools and two stratum logins: PASS',flush=True)
    if args.seconds:
        rx=RandomX('/pool/build-local/librandomx.so',miners[0].job['seed_hash'])
        for m in miners:
            t=threading.Thread(target=m.mine,args=(rx,stop_event));t.start();threads.append(t)
        result['phase']='shared_pool_coinbase'
        start_time=time.monotonic();deadline=start_time+args.seconds
        while time.monotonic()<deadline and not stop_event.is_set():
            time.sleep(10);snapshot()
            high=[sum(r['meets_100000'] for r in m.accepted) for m in miners]
            print(json.dumps({'elapsed':round(time.monotonic()-start_time),'hashes':[m.hashes for m in miners],'accepted':[len(m.accepted) for m in miners],'accepted_ge_100000':high,'height':rpc(19081,'get_info')['height']}),flush=True)
            if all(high):
                block=rpc(19081,'get_block',{'height':rpc(19081,'get_info')['height']-1})
                outputs=json.loads(block['json'])['miner_tx']['vout']
                if len(outputs)>=2:
                    result['shared_coinbase_block']=block
                    break
        stop_event.set()
        for t in threads:t.join(timeout=90);assert not t.is_alive()
        assert all(m.error is None for m in miners), [m.error for m in miners]
        assert all(any(r['meets_100000'] for r in m.accepted) for m in miners), 'two real sidechain shares not yet obtained'
        result['checks']['two_miners_genuine_shares']='PASS'
        assert 'shared_coinbase_block' in result, 'no coinbase paying both PPLNS participants yet'
        assert all(m.duplicate and m.duplicate.get('error') for m in miners)
        result['checks']['duplicate_share_rejection']='PASS'
        # Reconnect both independent miners and restart the actual daemon while
        # the pools stay running. Require fresh, accepted jobs beyond its old tip.
        result['phase']='miner_and_node_reconnect';snapshot()
        result['miners_before_reconnect']=result['miners']
        old_height=rpc(19081,'get_info')['height']
        old_ids=[m.rpc_id for m in miners]
        histories=[(m.hashes,list(m.accepted),list(m.attempts),m.duplicate) for m in miners]
        for m in miners:m.close()
        daemon_cmd=procs['daemon'].args
        stop('daemon');start('daemon',daemon_cmd)
        wait(lambda:rpc(19081,'get_info')['height']==old_height,'daemon restart')
        miners=[Miner(22000+i,'miner'+str(i)+'-reconnected') for i in range(2)]
        assert all(m.rpc_id!=old_ids[i] for i,m in enumerate(miners))
        stop_event.clear();threads=[]
        for m in miners:
            t=threading.Thread(target=m.mine,args=(rx,stop_event));t.start();threads.append(t)
        deadline=time.monotonic()+600
        while time.monotonic()<deadline and not stop_event.is_set():
            time.sleep(10);snapshot()
            fresh=[sum(r['height']>old_height for r in m.accepted) for m in miners]
            print(json.dumps({'phase':'reconnect','accepted_fresh_jobs':fresh,'height':rpc(19081,'get_info')['height']}),flush=True)
            if all(fresh):break
        stop_event.set()
        for t in threads:t.join(timeout=90);assert not t.is_alive()
        assert all(m.error is None for m in miners)
        assert all(any(r['height']>old_height for r in m.accepted) for m in miners), 'no fresh accepted work after node/miner reconnect'
        result['reconnect']={'old_next_height':old_height,'new_next_height':rpc(19081,'get_info')['height'],
            'accepted_after_reconnect':[len(m.accepted) for m in miners]}
        result['checks']['miner_and_node_reconnect']='PASS'
        for m,history in zip(miners,histories):
            m.hashes+=history[0];m.accepted=history[1]+m.accepted;m.attempts=history[2]+m.attempts
            if m.duplicate is None:m.duplicate=history[3]
        for m in miners:
            with m.lock: job=dict(m.job)
            rejection=m.submit(job,bytes.fromhex('efbeadde'),b'\xff'*32)
            assert rejection.get('error',{}).get('message')=='Invalid PoW',rejection
        result['checks']['invalid_pow_rejection']='PASS'
        result['daemon_tip']=rpc(19081,'get_last_block_header')['block_header']
        # Wallet amounts/payouts are recorded separately from stratum acknowledgements.
        # Stop pools before maturity mining. Spend/recovery is tested on the exact
        # pool-created coinbase outputs, never on a custodial replacement transfer.
        for m in miners:m.close()
        stop('pool1');stop('pool0')
        for i in range(2):
            wallet(str(i),19100+i)
            rpc(19100+i,'open_wallet',{'filename':'wallet','password':'local-test-only'})
            rpc(19100+i,'refresh')
            result.setdefault('wallets_before_maturity',[]).append({'index':i,'balance':rpc(19100+i,'get_balance'),'transfers':rpc(19100+i,'get_transfers',{'in':True})})
        initial=[rpc(19100+i,'get_balance')['balance'] for i in range(2)]
        assert all(initial), 'both real wallets must receive pool coinbases'
        emission=rpc(19081,'get_coinbase_tx_sum',{'height':0,'count':rpc(19081,'get_info')['height']})
        assert sum(initial)==emission['emission_amount'] and emission['fee_amount']==0
        shared=result['shared_coinbase_block']['miner_tx_hash']
        receipts=[[r for r in incoming(19100+i) if r[0]==shared] for i in range(2)]
        assert all(receipts) and sum(r[0][2] for r in receipts)==9000000000000
        result['shared_payout']={'txid':shared,'amounts_atomic':[r[0][2] for r in receipts]}
        result['checks']['direct_pool_coinbase_and_exact_accounting']='PASS'
        wallet('sink',19102)
        rpc(19102,'create_wallet',{'filename':'sink','password':'local-test-only','language':'English'})
        sink=rpc(19102,'get_address')['address']
        rpc(19102,'close_wallet');stop('wallet-sink')
        # Accelerated confirmations use permitted future timestamps, genuine PoW
        # and unchanged native DAA. This is not a real-time hashrate experiment.
        base_time=int(time.time())+6000
        result['confirmation_clock']='first timestamp wall clock +6000s, then +1s/block; native DAA and PoW unchanged'
        result['phase']='maturity';snapshot()
        for n in range(60):
            mine_confirmation(sink,base_time+n)
            print(json.dumps({'phase':'maturity','confirmations':n+1}),flush=True)
        for i in range(2):
            rpc(19100+i,'refresh');balance=rpc(19100+i,'get_balance')
            assert balance['balance']==initial[i] and balance['unlocked_balance']==initial[i]
        result['checks']['coinbase_maturity_60_blocks']='PASS'
        original=incoming(19100)
        wallet('restored',19103)
        restored=rpc(19103,'restore_deterministic_wallet',{'filename':'restored','password':'local-test-only','seed':seeds[0],'restore_height':0,'language':'English'})
        assert restored['address']==addresses[0]
        seeds.clear()
        rpc(19103,'refresh')
        assert incoming(19103)==original
        assert rpc(19103,'get_balance')['balance']==initial[0]
        result['checks']['seed_only_recovery_same_coinbase']='PASS'
        # Ensure at least sixteen additional sink coinbases are mature for
        # normal ring-16 decoy selection on this otherwise tiny chain.
        result['phase']='decoy_maturity'
        for n in range(60,76):mine_confirmation(sink,base_time+n)
        amount=min(1000000000000,initial[0]//4)
        result['phase']='spend_confirmations'
        sent=rpc(19103,'transfer',{'destinations':[{'address':addresses[1],'amount':amount}],'priority':1,'ring_size':16,'get_tx_key':False})
        for n in range(76,87):mine_confirmation(sink,base_time+n)
        rpc(19103,'refresh');rpc(19101,'refresh')
        final_balances=[rpc(port,'get_balance') for port in [19103,19101]]
        assert final_balances[0]['balance']==initial[0]-amount-sent['fee']
        assert final_balances[1]['balance']==initial[1]+amount
        assert any(r[0]==sent['tx_hash'] and r[2]==amount for r in incoming(19101))
        sums=rpc(19081,'get_coinbase_tx_sum',{'height':0,'count':rpc(19081,'get_info')['height']})
        assert sums['fee_amount']==sent['fee']
        assert sums['emission_amount']==(rpc(19081,'get_info')['height']-1)*9000000000000
        result['restored_spend']={'txid':sent['tx_hash'],'amount_atomic':amount,'fee_atomic':sent['fee']}
        result['checks']['restored_coinbase_spend_and_fee_accounting']='PASS'
        result['accounting']={'initial_balances_atomic':initial,'final_wallet_balances':final_balances,'coinbase_sum':sums}
        result['final_daemon_tip']=rpc(19081,'get_last_block_header')['block_header']
        rx.close();rx=None
        subprocess.run([sys.executable,'/harness/export-public-chain.py',str(WORK/'public-chain'),'--once'],check=True)
    result['result']='PASS_LOCAL_PAYOUT_LIFECYCLE' if args.seconds else 'PASS_STARTUP'
    result['phase']='complete'
except BaseException as error:
    result['result']='FAIL'
    result['failure_type']=type(error).__name__
    raise
finally:
    stop_event.set()
    for t in threads:t.join(timeout=90)
    for m in miners:m.close()
    if rx and all(not t.is_alive() for t in threads):rx.close()
    cleanup=[]
    for name in list(procs)[::-1]:
        try:stop(name)
        except Exception as e:cleanup.append(str(e))
    result['cleanup_errors']=cleanup;snapshot()
    # Mnemonics and wallet files are never copied into evidence; /private is tmpfs.
    if cleanup:raise RuntimeError(cleanup)
