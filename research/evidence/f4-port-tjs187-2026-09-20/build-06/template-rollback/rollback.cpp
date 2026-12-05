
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
        Mempool mempool;Params params({{"wallet","MAMe35w8yxUgapZsRXcfBMGjV1wKCKnFuSK8MnXNimFJ9trDHGx19gXBpfHN3zVQHYMZ4ceQD8TR5CLa8Gdk1UqtBoZ7ZR9"},{"host","127.0.0.1"}});
        params.m_miningWallet=Wallet("MAMe35w8yxUgapZsRXcfBMGjV1wKCKnFuSK8MnXNimFJ9trDHGx19gXBpfHN3zVQHYMZ4ceQD8TR5CLa8Gdk1UqtBoZ7ZR9");
        assert(params.m_miningWallet.valid());
        Wallet rejected("");
        const auto& w=params.m_miningWallet;
        assert(!rejected.assign(w.spend_public_key(),w.view_public_key(),NetworkType::Mainnet,true));
        assert(!rejected.assign(w.spend_public_key(),w.view_public_key(),NetworkType::Testnet,false));
        assert(!rejected.assign(w.spend_public_key(),w.view_public_key(),NetworkType::Stagenet,false));
        assert(!Wallet("44MnN1f3Eto8DZYUWuE5XZNUtE3vcRzt2j6PzqWpPau34e6Cf4fAxt6X2MBmrm6F9YMEiMNjN6W4Shn4pLcfNAja621jwyg").valid());
        std::string corrupt="MAMe35w8yxUgapZsRXcfBMGjV1wKCKnFuSK8MnXNimFJ9trDHGx19gXBpfHN3zVQHYMZ4ceQD8TR5CLa8Gdk1UqtBoZ7ZR9";corrupt.back()='1';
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
