#!/usr/bin/env python3
"""Execute exact profile reward and header-cache routines in a bounded C++ fixture.

This is a source-slice unit test. Hash/difficulty containers and async wakeups
are fixtures, not a test of concurrency, RPC transport, PoW or share validation.
The full integration runner covers those paths with actual pool processes.
"""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from source_probe import function

source, out = map(Path, sys.argv[1:])
out.mkdir(exist_ok=True)
read = lambda name: (source/'src'/name).read_text()
reward = read('block_template.cpp')
common = read('common.h')
cache = function(read('p2pool.cpp'), 'bool p2pool::get_bootstrap_difficulty(')
parser = function(read('p2pool.cpp'), 'bool p2pool::parse_block_header(')
cache_write = function(parser, '\t{\n\t\tWriteLock lock(m_mainchainLock);')
code = reward.split('#include',1)[0] + r'''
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
'''
for signature in ['FORCEINLINE uint64_t umul128(', 'FORCEINLINE uint64_t udiv128(']:
    code += function(common, signature)+'\n'
for signature in ['static FORCEINLINE uint64_t get_base_reward(', 'static FORCEINLINE uint64_t get_block_reward(']:
    code += function(reward, signature)+'\n'
code += r'''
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
'''+cache+'\nvoid p2pool::cache_header(const ChainMain& c, bool canonical)\n'+cache_write+r'''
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
    for(uint64_t supply: {0ULL,9000000000000ULL,UINT64_MAX}) assert(get_base_reward(supply)==base);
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
'''
# Avoid platform-dependent initializer_list deduction between unsigned long types.
code=code.replace('for(uint64_t supply: {0ULL,9000000000000ULL,UINT64_MAX})',
                  'for(uint64_t supply: std::vector<uint64_t>{0,9000000000000ULL,UINT64_MAX})')
unit=out/'profile-unit.cpp';unit.write_text(code)
subprocess.run(['g++','-std=c++17','-O0','-Wall','-Wextra','-Werror','-I',str(source/'src'),str(unit),'-o',str(out/'profile-unit')],check=True)
log=subprocess.check_output([str(out/'profile-unit')],text=True)
(out/'profile-unit.log').write_text(log)
(out/'profile-unit.json').write_text(json.dumps({'result':'PASS','scope':__doc__,'source_sha256':{name:hashlib.sha256((source/'src'/name).read_bytes()).hexdigest() for name in ['block_template.cpp','common.h','meownero.h','p2pool.cpp']},'output':log},indent=2)+'\n')
print(log,end='')
