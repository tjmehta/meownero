#!/usr/bin/env python3
"""Actual pool admission refusals against an explicitly synthetic loopback RPC.

This checks fail-closed wiring, not daemon consensus or authentic header proofs.
No wallet secrets or miner work are involved.
"""
import http.server
import json
from pathlib import Path
import subprocess
import sys
import threading

pool,out=map(Path,sys.argv[1:]);out.mkdir(exist_ok=True)
ADDRESS='MAMe35w8yxUgapZsRXcfBMGjV1wKCKnFuSK8MnXNimFJ9trDHGx19gXBpfHN3zVQHYMZ4ceQD8TR5CLa8Gdk1UqtBoZ7ZR9'
GENESIS='20ce111b9a74c7ce79fbaafd053afb71b2f2335e208fa7e993fb46c8c91964d8'
results=[]
for case,expected in [('wrong-target','Meownero daemon target mismatch'),('wrong-genesis','Meownero genesis/subsidy mismatch'),('wrong-subsidy','Meownero genesis/subsidy mismatch')]:
    requests=[]
    class RPC(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            req=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            method=req['method'];requests.append(req)
            if method=='get_info':
                result={'busy_syncing':False,'synchronized':True,'mainnet':True,'testnet':False,'stagenet':False,'target':120 if case=='wrong-target' else 90}
            elif method=='get_version':result={'status':'OK','version':(3<<16)|10}
            elif method=='get_block_header_by_height':
                height=req['params']['height']
                result={'block_header':{'height':height,'timestamp':0,'difficulty':1,'difficulty_top64':0,
                    'hash':'11'*32 if case=='wrong-genesis' or height else GENESIS,
                    'reward':12000000000000 if height else 0}}
            else:
                result={}
            payload=json.dumps({'jsonrpc':'2.0','id':req.get('id'),'result':result}).encode()
            self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(payload)));self.end_headers();self.wfile.write(payload)
    server=http.server.HTTPServer(('127.0.0.1',0),RPC)
    thread=threading.Thread(target=server.serve_forever);thread.start()
    data=out/case;data.mkdir(exist_ok=True)
    try:
        proc=subprocess.Popen([str(pool),'--wallet',ADDRESS,'--host','127.0.0.1','--rpc-port',str(server.server_port),
            '--data-dir',str(data),'--p2p','127.0.0.1:23001','--stratum','127.0.0.1:23002',
            '--light-mode','--full-validation','--no-cache','--no-color'],stdin=subprocess.PIPE,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,cwd=data)
        try:proc.wait(timeout=120)
        except BaseException:
            proc.kill();proc.wait();raise
        output=proc.stdout.read();proc.stdin.close();proc.stdout.close()
        (data/'stdout.log').write_text(output)
        assert proc.returncode!=0 and expected in output,(case,proc.returncode)
        assert not any(r['method']=='get_miner_data' for r in requests),case
        assert 'TCPServer listening on' not in output,case
        results.append({'case':case,'exit':proc.returncode,'refusal':expected,'requests':requests,'mining_servers_started':False})
    finally:server.shutdown();thread.join();server.server_close()
(out/'admission.json').write_text(json.dumps({'result':'PASS','scope':__doc__,'cases':results},indent=2)+'\n')
print('PASS: actual executable rejects wrong target, genesis and subsidy before mining servers start')
