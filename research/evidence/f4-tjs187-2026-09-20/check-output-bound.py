#!/usr/bin/env python3
"""Arithmetic witness against pinned source, not execution of a P2Pool serializer."""
import difflib
import hashlib
import json
from pathlib import Path
import sys

source = Path(sys.argv[1])
out = Path(__file__).resolve().parent
pin = json.loads((out / 'harness/upstream.json').read_text())
for name in ('src/block_template.cpp', 'src/pool_block.h'):
    assert hashlib.sha256((source / name).read_bytes()).hexdigest() == pin['files'][name]
text = (source / 'src/block_template.cpp').read_text()
assert 'static constexpr uint64_t MAX_OUTPUT_VALUE = (1ULL << 56) - 1;' in (source / 'src/pool_block.h').read_text()
start = text.index('\t// Add a rough upper bound estimation of outputs\' size.')
end = text.index('\n\tconst uint32_t max_transactions', start)
old = text[start:end]
assert 'uint64_t r = BASE_BLOCK_REWARD;' in old
assert 'k += r / 34359738368ULL;' in old
assert '5 /* reward */ + 1 /* tx_type */ + HASH_SIZE /* stealth address */ + 1 /* viewtag */' in old
new = '''\t// MAX_OUTPUT_VALUE is 2^56 - 1, requiring at most 8 varint bytes.
\t// Bound every output independently of subsidy, split weights and fees.
\tk += m_shares.size() * (8 /* reward */ + 1 /* tx_type */ + HASH_SIZE /* stealth address */ + 1 /* viewtag */);
'''
patched = text[:start] + new + text[end:]
(out / 'proposal-output-bound.patch').write_text(''.join(difflib.unified_diff(
    text.splitlines(True), patched.splitlines(True),
    fromfile='a/src/block_template.cpp', tofile='b/src/block_template.cpp')))

def encoded_amount(n):
    result = bytearray()
    while n >= 128:
        result.append((n & 127) | 128)
        n >>= 7
    result.append(n)
    return result

rows = []
for reward in (9000000000000, 12000000000000):
    amounts = [reward // 60] * 60
    assert sum(amounts) == reward
    # Compare only the output contribution; common framing cancels out.
    actual = sum(len(encoded_amount(a)) + 1 + 32 + 1 for a in amounts)
    stock = 60 * (5 + 1 + 32 + 1) + 600000000000 // 34359738368
    proposed = 60 * (8 + 1 + 32 + 1)
    assert stock == 2357 and actual == 2400 and proposed == 2520
    assert stock < actual <= proposed
    rows.append(dict(reward_atomic=reward, outputs=60, amount_atomic=amounts[0],
                     stock_output_estimate=stock, actual_encoded_output_bytes=actual,
                     underestimate_bytes=actual-stock, proposed_upper_bound=proposed))
assert len(encoded_amount((1 << 56) - 1)) == 8
(out / 'output-bound.json').write_text(json.dumps({
    'scope': 'source-pinned arithmetic; no pool serializer or network run',
    'rows': rows, 'patch_status': 'proposal only; not a complete Meownero adapter',
}, indent=2) + '\n')
print(json.dumps(rows, indent=2))
