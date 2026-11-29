#!/usr/bin/env python3
"""transition_sim.py - transition (slow-to-rise / slow-to-fall) fault simulation.

A transition fault on a signal is detected by a PAIR of patterns:
  V1 sets the signal to its start value  (0 for slow-to-rise, 1 for slow-to-fall),
  V2 sets it to the other value, and the matching stuck-at fault
     (stuck at 0 for slow-to-rise) is visible at an output under V2.

How V2 is made, with full scan:
  LOS (launch on shift):   V2 = V1 shifted one place along the scan chain
  LOC (launch on capture): V2 = what the flip-flops capture from V1
In both, the primary inputs keep their V1 values: on a real tester they
cannot change between the two fast clocks.

Prints coverage against the number of random pattern pairs for stuck-at,
LOS and LOC, all on the same random V1 patterns.

With --free-inputs, the primary inputs get new random values in V2 too.
That is not realistic on a tester, but it shows how much coverage depends
on which signals can change between the two patterns.

Usage: transition_sim.py netlist.json top_module [pairs] [seed] [--free-inputs]
"""
import random
import sys

import fault_sim as fs


def evaluate(gates, flops, outputs, stim, mask, fault=None):
    """Like fault_sim.simulate, but also returns the value of every net."""
    v = {"0": 0, "1": mask}
    fnet, fval = fault if fault else (None, None)
    force = mask if fval else 0
    for n, val in stim.items():
        v[n] = force if n == fnet else val
    for typ, c in gates:
        a = v[c.get("A", "0")]
        b = v[c.get("B", "0")]
        if typ == "$_AND_":     y = a & b
        elif typ == "$_OR_":    y = a | b
        elif typ == "$_XOR_":   y = a ^ b
        elif typ == "$_NAND_":  y = ~(a & b) & mask
        elif typ == "$_NOR_":   y = ~(a | b) & mask
        elif typ == "$_XNOR_":  y = ~(a ^ b) & mask
        elif typ == "$_ANDNOT_": y = a & ~b & mask
        elif typ == "$_ORNOT_": y = (a | ~b) & mask
        elif typ == "$_NOT_":   y = ~a & mask
        elif typ == "$_BUF_":   y = a
        elif typ == "$_MUX_":
            s = v[c["S"]]
            y = (a & ~s | b & s) & mask
        else:
            sys.exit(f"unsupported gate {typ}")
        v[c["Y"]] = force if c["Y"] == fnet else y
    observed = [v[o] for o in outputs]
    captured = [(v[f["D"]] & v[f["E"]] | v[f["Q"]] & ~v[f["E"]]) & mask for f in flops]
    return v, observed + captured, captured


def first_bits(diff, limit):
    """Index of the first pattern where diff is 1, or limit if none."""
    return (diff & -diff).bit_length() - 1 if diff else limit


def main():
    free = "--free-inputs" in sys.argv
    args = [a for a in sys.argv[1:] if a != "--free-inputs"]
    path, top = args[0], args[1]
    pairs = int(args[2]) if len(args) > 2 else 1024
    seed = int(args[3]) if len(args) > 3 else 1
    rng = random.Random(seed)
    mask = (1 << pairs) - 1

    inputs, flops, gates, outputs, names = fs.build(fs.load(path, top))
    flops = sorted(flops, key=lambda f: f["Q"])      # one scan chain, fixed order
    qs = [f["Q"] for f in flops]
    nets = sorted(set(inputs) | set(qs) | {c["Y"] for _, c in gates})

    v1 = {n: rng.getrandbits(pairs) for n in inputs + qs}
    good1, obs1, cap1 = evaluate(gates, flops, outputs, v1, mask)

    # V2 for each method; primary inputs are held (unless --free-inputs)
    scan_in = rng.getrandbits(pairs)
    pi2 = {n: rng.getrandbits(pairs) for n in inputs} if free else {n: v1[n] for n in inputs}
    v2_los = dict(pi2)
    v2_los.update({q: (scan_in if i == 0 else v1[qs[i - 1]]) for i, q in enumerate(qs)})
    v2_loc = dict(pi2)
    v2_loc.update({q: cap1[i] for i, q in enumerate(qs)})

    results = {"stuck-at": {}, "LOS": {}, "LOC": {}}
    good2 = {}
    for name, stim in (("LOS", v2_los), ("LOC", v2_loc)):
        good2[name] = evaluate(gates, flops, outputs, stim, mask)

    for net in nets:
        for val in (0, 1):
            fault = (net, val)
            # stuck-at, on V1 alone (the baseline)
            _, bad, _ = evaluate(gates, flops, outputs, v1, mask, fault)
            d = 0
            for g, b in zip(obs1, bad):
                d |= g ^ b
            results["stuck-at"][fault] = first_bits(d, pairs)
            # transition: slow-to-rise behaves like stuck-at-0 under V2, after a 0 in V1
            for name, stim in (("LOS", v2_los), ("LOC", v2_loc)):
                gv, gobs, _ = good2[name]
                _, bad, _ = evaluate(gates, flops, outputs, stim, mask, fault)
                d = 0
                for g, b in zip(gobs, bad):
                    d |= g ^ b
                start = good1[net] if val else ~good1[net] & mask   # V1 value must be the stuck value
                d &= start
                results[name][fault] = first_bits(d, pairs)

    total = 2 * len(nets)
    print(f"{top}: {len(nets)} signals, {total} faults of each kind, "
          f"{pairs} random patterns or pattern pairs, "
          f"primary inputs {'free' if free else 'held'} in V2\n")
    print(" patterns   stuck-at       LOS       LOC")
    p = 1
    while p <= pairs:
        row = [100 * sum(1 for k in results[m].values() if k < p) / total
               for m in ("stuck-at", "LOS", "LOC")]
        print(f"{p:9d}  " + "  ".join(f"{x:8.2f}%" for x in row))
        p *= 2
    for m in ("LOS", "LOC"):
        missed = sum(1 for k in results[m].values() if k >= pairs)
        print(f"\n{m}: {missed} transition faults not detected")


if __name__ == "__main__":
    main()
