#!/usr/bin/env python3
"""Per-slot block-relay characterization of the slow-link 90 s tail (TJS-77).

Read-only. Consumes the already-recorded per-cell result.json files under a
combined loaded-matrix root and extracts, for every steady slot, the block
relay decomposed into generate (RPC/mining) vs propagation (emulated link),
alongside the block payload (weight, tx count), the receiver pool depth, and
whether the slot follows an induced competing/fork slot. No daemons are
launched; nothing is re-run; no receipt is mutated.

The recorded harness already emits per-slot traces in result.json['blocks'];
this tool only re-reads and cross-tabulates them so the mechanism of the hot
slots can be read off directly: do they cluster, track the fork cadence, or
spread across the window, and is the excess in mining or on the link.
"""
import argparse
import json
import math
import statistics
from pathlib import Path

PROFILES = ['selected-9-90', 'fallback-12-120']
STALE_ABS = 0.01           # predeclared bound that 90 s failed
HOT_PROP_S = 1.5           # excursion threshold: well above the missing-tx round trip (~0.7 s)


def steady(cell):
    return [b for b in cell['blocks'] if b.get('relay_s') is not None]


def stale_p(relay_s, target):
    return 1 - math.exp(-relay_s / target)


def analyze_cell(cell):
    st = steady(cell)
    every = cell['competing_every']
    target = cell['target_seconds']
    slots = []
    for b in st:
        prop = b['relay_s'] - b['generate_s']
        slots.append(dict(
            slot=b['slot'], relay_s=round(b['relay_s'], 3), generate_s=round(b['generate_s'], 3),
            prop_s=round(prop, 3), num_txes=b['num_txes'], block_weight=b['block_weight'],
            pool_before=b['pool_before'], resolves_competing=bool(b.get('resolves_competing')),
            follows_competing_slot=(b['slot'] - 1) % every == 0 and b['slot'] > 1,
            slot_mod_every=b['slot'] % every, hot=prop > HOT_PROP_S))
    relay = sorted(b['relay_s'] for b in st)
    hot = [s for s in slots if s['hot']]
    return dict(
        cell=cell.get('link', '?'), target=target, seed=cell['seed'], accel=cell['accel'],
        emulated_interval_s=cell['emulated_interval_s'], competing_every=every,
        steady_blocks=len(st), proxy_bytes=cell['proxy_bytes'],
        block_relay_median_s=round(statistics.median(relay), 3),
        block_relay_max_s=round(relay[-1], 3),
        generate_median_s=round(statistics.median(b['generate_s'] for b in st), 3),
        generate_max_s=round(max(b['generate_s'] for b in st), 3),
        stale_p_max=round(stale_p(relay[-1], target), 5),
        fails_stale_bound=stale_p(relay[-1], target) > STALE_ABS,
        hot_slots=[s['slot'] for s in hot],
        hot_slot_mods=sorted({s['slot_mod_every'] for s in hot}),
        hot_block_weights=sorted({s['block_weight'] for s in hot}),
        clean_block_weights=sorted({s['block_weight'] for s in slots if not s['hot']}),
        hot_prop_excess_s=[round(s['prop_s'], 2) for s in hot],
        recovery_block_relay_s=round(cell.get('partition', {}).get('recovery_block_relay_s') or 0, 3),
        slots=slots)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--root', required=True, help='combined matrix root with <group>/slow-s<seed>/<profile>/result.json')
    ap.add_argument('--group', default='accelerated')
    ap.add_argument('--seeds', type=int, nargs='+', default=[1, 2, 3, 4, 5, 6])
    ap.add_argument('--out', required=True, help='output directory for analysis.{json,md}')
    args = ap.parse_args()
    root = Path(args.root).resolve()
    out = Path(args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)

    cells = {}
    for prof in PROFILES:
        for seed in args.seeds:
            p = root / args.group / f'slow-s{seed}' / prof / 'result.json'
            if not p.is_file():
                raise SystemExit(f'missing {p}')
            r = json.loads(p.read_text())
            cells[(prof, seed)] = dict(analyze_cell(r), source=str(p.relative_to(root.parent)))

    report = dict(
        generated_from=str(root), group=args.group, seeds=args.seeds,
        hot_prop_threshold_s=HOT_PROP_S, stale_absolute_bound=STALE_ABS,
        cells={f'{prof}/s{seed}': cells[(prof, seed)] for prof in PROFILES for seed in args.seeds})
    (out / 'analysis.json').write_text(json.dumps(report, indent=2) + '\n')

    lines = ['# Per-slot block-relay characterization — slow link (TJS-77)', '']
    lines.append(f'Source root: `{root}` · group `{args.group}` · seeds {args.seeds}')
    lines.append(f'Hot-slot threshold: propagation (relay − generate) > {HOT_PROP_S}s · '
                 f'stale bound {STALE_ABS}. Read-only over recorded receipts; nothing re-run.')
    lines.append('')
    for prof in PROFILES:
        lines.append(f'## {prof}')
        lines.append('')
        lines.append('| seed | relay med/max s | gen med/max s | stale_p_max | fail | hot slots | hot mod {n} | hot vs clean weight |')
        lines.append('|---|---|---|---|---|---|---|---|')
        for seed in args.seeds:
            c = cells[(prof, seed)]
            hw = c['hot_block_weights'] or ['—']
            cw = c['clean_block_weights'] or ['—']
            lines.append(
                f"| s{seed} | {c['block_relay_median_s']}/{c['block_relay_max_s']} | "
                f"{c['generate_median_s']}/{c['generate_max_s']} | {c['stale_p_max']} | "
                f"{'**FAIL**' if c['fails_stale_bound'] else 'ok'} | "
                f"{c['hot_slots'] or '—'} | {c['hot_slot_mods'] or '—'} | "
                f"{hw} vs {cw} |")
        lines.append('')
    (out / 'analysis.md').write_text('\n'.join(lines) + '\n')
    print(f'wrote {out}/analysis.json and analysis.md')
    # concise stdout summary
    for prof in PROFILES:
        fails = [seed for seed in args.seeds if cells[(prof, seed)]['fails_stale_bound']]
        print(f'{prof}: fails stale bound in seeds {fails}')


if __name__ == '__main__':
    main()
