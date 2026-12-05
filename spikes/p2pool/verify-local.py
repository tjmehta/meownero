#!/usr/bin/env python3
"""Independently reconcile public runtime receipts; never read wallet files."""
import gzip
import json
from pathlib import Path
import re
import sys

out=Path(sys.argv[1]);r=json.loads((out/'result.json').read_text())
assert r['result']=='PASS_LOCAL_PAYOUT_LIFECYCLE',r['result']
assert r['cleanup_errors']==[]
expected=['two_pool_startup_and_stratum_login','two_miners_genuine_shares',
          'duplicate_share_rejection','miner_and_node_reconnect','invalid_pow_rejection',
          'direct_pool_coinbase_and_exact_accounting','coinbase_maturity_60_blocks',
          'seed_only_recovery_same_coinbase','restored_coinbase_spend_and_fee_accounting']
assert all(r['checks'].get(key)=='PASS' for key in expected)
logs=[]
for i in range(2):
    path=out/f'pool{i}.stdout.log'
    logs.append(path.read_text() if path.exists() else gzip.decompress(path.with_suffix('.log.gz').read_bytes()).decode())
shares=[]
for i in range(2):
    found=re.findall(r'SHARE FOUND: mainchain height (\d+), sidechain height (\d+), diff (\d+), client [^\n]+ user miner'+str(i)+r',',logs[i])
    assert found,('no actual pool share from original miner',i)
    witnesses=[]
    for main,side,diff in found:
        ids=re.findall(r'SideChain add_block: height = '+side+r', id = ([0-9a-f]{64}), mainchain height = '+main+r', verified = 1',logs[i])
        for share_id in ids:
            if re.search(r'SideChain verified block at height = '+side+r', depth = \d+, id = '+share_id+r', mainchain height = '+main,logs[1-i]):
                witnesses.append({'mainchain_height':int(main),'sidechain_height':int(side),'difficulty':int(diff),'share_id':share_id})
    assert witnesses,('no independent peer verification of miner share',i)
    shares.append({'miner':i,'peer_verified_shares':witnesses})
assert sum(r['shared_payout']['amounts_atomic'])==9000000000000
assert all(r['shared_payout']['amounts_atomic'])
assert r['reconnect']['new_next_height']>r['reconnect']['old_next_height']
assert all(r['reconnect']['accepted_after_reconnect'])
for index,wallet in enumerate(r['wallets_before_maturity']):
    rows=[t for t in wallet['transfers']['in'] if t['txid']==r['shared_payout']['txid']]
    assert len(rows)==1 and rows[0]['amount']==r['shared_payout']['amounts_atomic'][index]
assert len(r['confirmation_blocks'])==87
assert r['restored_spend']['amount_atomic']>0 and r['restored_spend']['fee_atomic']>0
ledger=r['accounting']; initial=ledger['initial_balances_atomic']
final=[wallet['balance'] for wallet in ledger['final_wallet_balances']]
amount=r['restored_spend']['amount_atomic']; fee=r['restored_spend']['fee_atomic']
assert initial==[wallet['balance']['balance'] for wallet in r['wallets_before_maturity']]
assert sum(initial)==r['daemon_tip']['height']*9000000000000
assert final==[initial[0]-amount-fee,initial[1]+amount]
assert sum(final)+fee==sum(initial)
assert ledger['coinbase_sum']['fee_amount']==fee
assert ledger['coinbase_sum']['emission_amount']==r['final_daemon_tip']['height']*9000000000000
assert [row['height'] for row in r['confirmation_blocks']]==list(range(r['daemon_tip']['height']+1,r['final_daemon_tip']['height']+1))
for row in r['confirmation_blocks']:
    assert int.from_bytes(bytes.fromhex(row['pow_hash']),'little')*row['difficulty']<=(1<<256)-1
for name in ['daemon','pool0','pool1','wallet-0','wallet-1','wallet-sink','wallet-restored']:
    assert (out/(name+'.exit')).read_text().strip()=='0',name
state=json.loads((out/'container-state.json').read_text())
assert state['ExitCode']==0 and not state['OOMKilled']
assert (out/'run.exit').read_text().strip()=='0'
public=out/'public-chain'
tx_path=public/('tx-'+r['restored_spend']['txid']+'.json')
assert tx_path.exists(),'signed spend transaction must be preserved in public export'
signed=json.loads(tx_path.read_text())['txs'][0]
tx=json.loads(signed['as_json'])
assert tx['version']==2 and tx['rct_signatures']['type']==6
assert all(len(vin['key']['key_offsets'])==16 for vin in tx['vin'])
assert tx['rct_signatures']['txnFee']==r['restored_spend']['fee_atomic']
exported=0
for row in r['confirmation_blocks']:
    block_path=public/f"block-{row['height']:04d}.json"
    if block_path.exists():
        block=json.loads(block_path.read_text())
        assert block['blob']==row['block_blob']
        assert block['block_header']['difficulty']==row['difficulty']
        exported+=1
assert exported==len(r['confirmation_blocks'])
index=json.loads((public/'index.json').read_text())
assert index['stop_reason']=='snapshot complete'
assert index['block_count']==r['final_daemon_tip']['height']+1
assert index['transaction_ids']==[r['restored_spend']['txid']]
result={'result':'PASS_PUBLIC_RECEIPT_RECONCILIATION','checks':expected,'actual_pool_shares':shares,
        'shared_payout':r['shared_payout'],'restored_spend':r['restored_spend'],
        'accounting':ledger,
        'public_confirmation_headers_matched':exported,'signed_spend_ring_size':16,'signed_spend_rct_type':6,
        'scope':'Post-run local checker; not independent reviewer or QA acceptance'}
(out/'verified-public-receipts.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
