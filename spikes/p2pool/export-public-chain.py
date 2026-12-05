#!/usr/bin/env python3
"""Export only public blocks and signed transactions from the isolated daemon."""
import json
from pathlib import Path
import sys
import time
import urllib.request
out=Path(sys.argv[1]);out.mkdir()
def request(path,data):
 req=urllib.request.Request('http://127.0.0.1:19081'+path,json.dumps(data).encode(),{'Content-Type':'application/json'})
 with urllib.request.urlopen(req,timeout=20) as res:result=json.load(res)
 assert not result.get('error')
 return result

def rpc(method,params={}):return request('/json_rpc',{'jsonrpc':'2.0','id':'0','method':method,'params':params})['result']
height=0;txs=set();started=time.monotonic();status='daemon stopped'
once=len(sys.argv)>2 and sys.argv[2]=='--once'
while time.monotonic()-started<3000:
 try:tip=rpc('get_info')['height']
 except OSError:break
 while height<tip:
  try:block=rpc('get_block',{'height':height})
  except OSError:break
  if height==0:assert block['block_header']['hash']=='20ce111b9a74c7ce79fbaafd053afb71b2f2335e208fa7e993fb46c8c91964d8'
  (out/f'block-{height:04d}.json').write_text(json.dumps(block,indent=2)+'\n')
  hashes=json.loads(block['json']).get('tx_hashes',[])
  for txid in hashes:
   if txid not in txs:
    tx=request('/get_transactions',{'txs_hashes':[txid],'decode_as_json':True,'prune':False})
    assert not tx.get('missed_tx')
    (out/('tx-'+txid+'.json')).write_text(json.dumps(tx,indent=2)+'\n');txs.add(txid)
  height+=1
 if once:
  status='snapshot complete';break
 time.sleep(2)
else:status='bounded exporter timeout'
(out/'index.json').write_text(json.dumps({'scope':__doc__,'block_count':height,'transaction_ids':sorted(txs),'stop_reason':status},indent=2)+'\n')
print(json.dumps({'public_blocks_exported':height,'public_transactions_exported':len(txs)}))
