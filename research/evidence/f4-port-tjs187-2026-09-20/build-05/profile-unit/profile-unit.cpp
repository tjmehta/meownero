/*
 * This file is part of the Monero P2Pool <https://github.com/SChernykh/p2pool>
 * Copyright (c) 2021-2026 SChernykh <https://github.com/SChernykh>
 * Portions Copyright (c) 2012-2013 The Cryptonote developers
 * Portions Copyright (c) 2014-2021 The Monero Project
 * Portions Copyright (c) 2021 XMRig <https://github.com/xmrig>
 *
 * This program is free software: you can redistribute it and/or modify
 * it under the terms of the GNU General Public License as published by
 * the Free Software Foundation, version 3.
 *
 * This program is distributed in the hope that it will be useful, but
 * WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU
 * General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License
 * along with this program. If not, see <http://www.gnu.org/licenses/>.
 */


#include <algorithm>
#include <cassert>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <unordered_map>
#include <unordered_set>
#include <vector>
#include "meownero.h"
#define FORCEINLINE inline
#define LOGERR(a,b) ((void)0)
#define PANIC_STOP() throw std::overflow_error("arithmetic domain")
using namespace p2pool;
FORCEINLINE uint64_t umul128(uint64_t a, uint64_t b, uint64_t* hi)
{
	const unsigned __int128 r = static_cast<unsigned __int128>(a) * static_cast<unsigned __int128>(b);
	*hi = r >> 64;
	return static_cast<uint64_t>(r);
}
FORCEINLINE uint64_t udiv128(uint64_t hi, uint64_t lo, uint64_t divisor, uint64_t* remainder)
{
	const unsigned __int128 n = (static_cast<unsigned __int128>(hi) << 64) + lo;

	const uint64_t result = n / divisor;
	*remainder = n % divisor;

	return result;
}
static FORCEINLINE uint64_t get_base_reward(uint64_t already_generated_coins)
{
	(void)already_generated_coins;
	return meownero::REWARD;
}
static FORCEINLINE uint64_t get_block_reward(uint64_t base_reward, uint64_t median_weight, uint64_t fees, uint64_t weight)
{
	// Explicit supported arithmetic domain; never wrap reward or denominator.
	median_weight = std::max<uint64_t>(median_weight, 300000);
	if ((median_weight >= (uint64_t{1} << 32)) || (fees > UINT64_MAX - base_reward)) {
		LOGERR(1, "Meownero reward arithmetic domain exceeded");
		PANIC_STOP();
	}
	if (weight <= median_weight) {
		return base_reward + fees;
	}

	if (weight > median_weight * 2) {
		return 0;
	}

	// This will overflow if median_weight >= 2^32
	// Maybe fix it later like in Monero code, but it'll be fiiiine for now...
	// Performance of this code is more important

	uint64_t product[2];
	product[0] = umul128(base_reward, (median_weight * 2 - weight) * weight, &product[1]);

	uint64_t rem;
	uint64_t reward = udiv128(product[1], product[0], median_weight * median_weight, &rem);

	return reward + fees;
}

// Container fixture: distinct integers represent distinct immutable block hashes.
namespace fixture {
struct hash {
    uint64_t value;
    bool empty() const { return value == 0; }
    bool operator==(const hash& h) const { return value == h.value; }
};
struct Hash { size_t operator()(const hash& h) const { return h.value; } };
struct difficulty_type {
    uint64_t value;
    bool empty() const { return value == 0; }
};
struct ChainMain { uint64_t height; difficulty_type difficulty; hash id; };
struct WriteLock { explicit WriteLock(int&) {} };
int wakes = 0;
void uv_async_send(int*) { ++wakes; }
constexpr uint64_t SEEDHASH_EPOCH_BLOCKS=2048, SEEDHASH_EPOCH_LAG=64;
struct p2pool {
    int m_mainchainLock=0, m_getMissingHeightsAsync=0;
    std::unordered_map<uint64_t,ChainMain> m_mainchainByHeight;
    std::unordered_map<hash,ChainMain,Hash> m_mainchainByHash;
    std::unordered_map<hash,ChainMain,Hash> m_bootstrapHeaders;
    std::unordered_set<hash,Hash> m_bootstrapPending;
    std::vector<hash> m_bootstrapRequests;
    bool get_bootstrap_difficulty(const hash&,uint64_t,difficulty_type&);
    void cache_header(const ChainMain&,bool);
};
bool p2pool::get_bootstrap_difficulty(const hash& id, uint64_t height, difficulty_type& diff)
{
	if (id.empty() || (height > SEEDHASH_EPOCH_BLOCKS + SEEDHASH_EPOCH_LAG)) return false;
	{
		WriteLock lock(m_mainchainLock);
		const auto it = m_bootstrapHeaders.find(id);
		if (it != m_bootstrapHeaders.end()) {
			if (it->second.height != height) return false;
			diff = it->second.difficulty;
			return !diff.empty();
		}
		if ((m_bootstrapPending.size() >= 64) || !m_bootstrapPending.insert(id).second) return false;
		m_bootstrapRequests.push_back(id);
	}
	uv_async_send(&m_getMissingHeightsAsync);
	return false;
}
void p2pool::cache_header(const ChainMain& c, bool canonical)
	{
		WriteLock lock(m_mainchainLock);
		// A by-hash response may be an alternate fork at this height.
		if (canonical) m_mainchainByHeight[c.height] = c;
		m_mainchainByHash[c.id] = c;
		if ((c.height <= SEEDHASH_EPOCH_BLOCKS + SEEDHASH_EPOCH_LAG) && !c.difficulty.empty() && (m_bootstrapHeaders.size() < 4096)) {
			m_bootstrapHeaders[c.id] = c;
		}
	}
void test_cache() {
    p2pool pool;
    difficulty_type diff{999};
    pool.cache_header({12,{12345},hash{1}},true);
    pool.cache_header({12,{67890},hash{2}},false);
    assert(pool.m_mainchainByHeight.at(12).id.value==1);
    assert(pool.m_mainchainByHeight.at(12).difficulty.value==12345);
    assert(pool.m_mainchainByHash.at(hash{2}).difficulty.value==67890);
    assert(pool.get_bootstrap_difficulty(hash{1},12,diff) && diff.value==12345);
    assert(pool.get_bootstrap_difficulty(hash{2},12,diff) && diff.value==67890);
    assert(!pool.get_bootstrap_difficulty(hash{1},11,diff) && diff.value==67890);
    assert(pool.m_bootstrapRequests.empty());
    assert(!pool.get_bootstrap_difficulty(hash{3},12,diff) && diff.value==67890);
    assert(wakes==1 && pool.m_bootstrapRequests.size()==1);
    assert(!pool.get_bootstrap_difficulty(hash{3},12,diff));
    assert(wakes==1 && pool.m_bootstrapRequests.size()==1);
    assert(!pool.get_bootstrap_difficulty(hash{0},12,diff));
    assert(!pool.get_bootstrap_difficulty(hash{4},2113,diff));
    assert(wakes==1);
    pool.m_bootstrapHeaders[hash{4}]={12,{0},hash{4}};
    assert(!pool.get_bootstrap_difficulty(hash{4},12,diff));
    for(uint64_t id=5;id<100;++id) assert(!pool.get_bootstrap_difficulty(hash{id},12,diff));
    assert(wakes==64 && pool.m_bootstrapPending.size()==64 && pool.m_bootstrapRequests.size()==64);
}
}
int main() {
    fixture::test_cache();
    const uint64_t base=9000000000000ULL;
    for(uint64_t supply: std::vector<uint64_t>{0,9000000000000ULL,UINT64_MAX}) assert(get_base_reward(supply)==base);
    uint64_t cases=0;
    for(uint64_t median: {0ULL,299999ULL,300000ULL,400000ULL,4294967295ULL}) {
        const uint64_t m=std::max<uint64_t>(median,300000);
        for(uint64_t w: {uint64_t{0},m-1,m,m+1,m*3/2,m*2-1,m*2,m*2+1}) {
            for(uint64_t fees: {0ULL,1ULL,1000000000000ULL}) {
                uint64_t want=0;
                if(w<=m) want=base+fees;
                else if(w<=2*m) want=uint64_t((__uint128_t(base)*(2*m-w)*w)/(__uint128_t(m)*m))+fees;
                assert(get_block_reward(base,median,fees,w)==want);
                ++cases;
            }
        }
    }
    bool caught=false;
    try { get_block_reward(base,uint64_t{1}<<32,0,1); } catch(const std::overflow_error&) { caught=true; }
    assert(caught);caught=false;
    try { get_block_reward(base,300000,UINT64_MAX-base+1,1); } catch(const std::overflow_error&) { caught=true; }
    assert(caught);
    assert(get_block_reward(base,300000,UINT64_MAX-base,1)==UINT64_MAX);
    std::cout << "PASS: alternate header preserves canonical height cache; exact-hash fork/height lookup, unknown and zero-work refusal, request bounds; " << cases << " penalty vectors and overflow guards\n";
}
