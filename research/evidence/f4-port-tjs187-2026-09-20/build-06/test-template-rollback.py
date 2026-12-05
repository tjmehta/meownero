#!/usr/bin/env python3
"""Link production objects and exercise failed-template rollback with real locks."""
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys

source,out=map(Path,sys.argv[1:]);out.mkdir(exist_ok=True)
# Public address from payout-02. Its temporary private wallet was destroyed.
address='MAMe35w8yxUgapZsRXcfBMGjV1wKCKnFuSK8MnXNimFJ9trDHGx19gXBpfHN3zVQHYMZ4ceQD8TR5CLa8Gdk1UqtBoZ7ZR9'
unit=out/'rollback.cpp'
unit.write_text(r'''
#include "common.h"
#include "crypto.h"
#include "block_template.h"
#include "mempool.h"
#include "side_chain.h"
#include "wallet.h"
#include "pool_block.h"
#include "params.h"
#include "meownero.h"
#include <cassert>
#include <iostream>
using namespace p2pool;
int main() {
    set_main_thread();thread_pool_init();init_crypto_cache();
    PoolBlock::s_precalculatedSharesLock=new ReadWriteLock();
    {
        SideChain sidechain(nullptr,NetworkType::Mainnet);
        assert(SideChain::network_major_version(0)==1);
        assert(SideChain::network_major_version(1)==16);
        assert(SideChain::network_major_version(UINT64_MAX)==16);
        BlockTemplate tpl(&sidechain,nullptr);
        MinerData data{};
        data.major_version=16;data.height=1;
        assert(from_hex(meownero::GENESIS,64,data.prev_id));
        data.seed_hash=data.prev_id;data.difficulty={1,0};data.median_weight=300000;
        Mempool mempool;Params params({{"wallet",ADDRESS_LITERAL},{"host","127.0.0.1"}});
        params.m_miningWallet=Wallet(ADDRESS_LITERAL);
        assert(params.m_miningWallet.valid());
        Wallet rejected("");
        const auto& w=params.m_miningWallet;
        assert(!rejected.assign(w.spend_public_key(),w.view_public_key(),NetworkType::Mainnet,true));
        assert(!rejected.assign(w.spend_public_key(),w.view_public_key(),NetworkType::Testnet,false));
        assert(!rejected.assign(w.spend_public_key(),w.view_public_key(),NetworkType::Stagenet,false));
        assert(!Wallet("44MnN1f3Eto8DZYUWuE5XZNUtE3vcRzt2j6PzqWpPau34e6Cf4fAxt6X2MBmrm6F9YMEiMNjN6W4Shn4pLcfNAja621jwyg").valid());
        std::string corrupt=ADDRESS_LITERAL;corrupt.back()='1';
        assert(!Wallet(corrupt.c_str()).valid());
        tpl.update(data,mempool,params);
        assert(tpl.get_height()==1 && tpl.get_reward()==meownero::REWARD);
        TxMempoolData tx;tx.id.h[0]=1;tx.weight=1500;tx.fee=MAX_OUTPUT_VALUE+1;
        mempool.add(tx);data.height=2;
        tpl.update(data,mempool,params);
        assert(tpl.get_height()==1 && tpl.get_reward()==meownero::REWARD);
        mempool.clear();tpl.update(data,mempool,params);
        assert(tpl.get_height()==2 && tpl.get_reward()==meownero::REWARD);
    }
    delete PoolBlock::s_precalculatedSharesLock;
    thread_pool_destroy();destroy_crypto_cache();
    std::cout << "PASS: real template update, failed reward split, rollback under write lock, subsequent valid update; address and fork boundaries\n";
}
'''.replace('ADDRESS_LITERAL',json.dumps(address)))
build=source/'build-local';flags=(build/'CMakeFiles/p2pool.dir/flags.make').read_text()
def flag(name):return shlex.split(re.search('^'+name+' = (.*)$',flags,re.M)[1])
obj=out/'rollback.o'
subprocess.run(['c++',*flag('CXX_DEFINES'),*flag('CXX_INCLUDES'),'-std=c++17','-O0','-pthread','-c',str(unit),'-o',str(obj)],check=True)
main_obj=out/'renamed-main.o'
subprocess.run(['objcopy','--redefine-sym','main=unused_pool_main',str(build/'CMakeFiles/p2pool.dir/src/main.cpp.o'),str(main_obj)],check=True)
link=shlex.split((build/'CMakeFiles/p2pool.dir/link.txt').read_text())
link[link.index('CMakeFiles/p2pool.dir/src/main.cpp.o')]=str(main_obj)
link[link.index('-o')+1]=str(out/'rollback')
link.append(str(obj))
subprocess.run(link,cwd=build,check=True)
run=subprocess.run([str(out/'rollback')],cwd=out,timeout=90,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
log=run.stdout
(out/'rollback.log').write_text(log)
print(log,end='')
run.check_returncode()
assert 'PASS: real template' in log
