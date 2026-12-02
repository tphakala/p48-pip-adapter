#!/usr/bin/env python3
"""
Tolerance sweep: how good is the common-mode rejection once real part
tolerances are included?

The assertion harness (run.ps1) checks the NOMINAL circuit, where the two
output legs are identical and the rejection is limited only by the capsule
stand-in.  In a real build the rejection is set by how well the two legs
happen to match, so this script perturbs every part within its tolerance,
re-runs the common-mode test, and reports the spread.

    python tolerance.py            # 60 runs
    python tolerance.py 200 7      # 200 runs, random seed 7

Tolerances used (uniform, independent):
    resistors 1 %      CB2/CB3 20 %      C2/C3 20 % (10 % part + bias spread)
    C4 20 %            C5/C6/C7 5 %      transistor gain 420..800 per device
    capsule output resistance 10 k .. 200 k

Like the other sim scripts this derives the circuit from ../netlist.py.
"""
import os
import random
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import gen_deck as G  # noqa: E402
import plot_response  # noqa: E402  (for ngspice_exe)

TOL = {"R": 0.01, "CB": 0.20, "C2": 0.20, "C3": 0.20, "C4": 0.20,
       "C5": 0.05, "C6": 0.05, "C7": 0.05, "C1": 0.10}
SUFFIX = {"p": 1e-12, "n": 1e-9, "u": 1e-6, "m": 1e-3, "k": 1e3, "meg": 1e6}


def parse(v):
    m = re.fullmatch(r"([0-9.]+)(meg|[pnumk]?)", v.strip().lower())
    if not m:
        raise ValueError("cannot parse value %r" % v)
    return float(m.group(1)) * SUFFIX.get(m.group(2), 1.0)


def tolerance_for(ref):
    if ref in TOL:
        return TOL[ref]
    if ref.startswith("CB"):
        return TOL["CB"]
    if ref.startswith("R"):
        return TOL["R"]
    return 0.0


def perturbed_cards(rng):
    """gen_deck's cards with every R and C value moved within its tolerance,
    and each transistor given its own gain."""
    out = []
    for line in G.component_cards():
        body = line.split(";")[0].split()
        ref = body[0]
        if ref[0] in "RC":
            val = parse(body[3]) * (1.0 + rng.uniform(-1, 1) * tolerance_for(ref))
            out.append("%s %s %s %.6g" % (ref, body[1], body[2], val))
        elif ref[0] == "Q":
            out.append("%s %s %s %s QTOL_%s" % (ref, body[1], body[2], body[3], ref))
        else:
            out.append(line)
    return out


def bjt_models(rng):
    lib = open(os.path.join(HERE, "models", "bjt_bc857c.lib")).read()
    m = re.search(r"\.model BC857C PNP\((.*?)\)\s*$", lib, re.S | re.M)
    params = " ".join(m.group(1).replace("+", " ").split())
    cards = []
    for ref in ("Q2", "Q3"):
        bf = rng.uniform(420, 800)
        cards.append(".model QTOL_%s PNP(%s)" % (ref, re.sub(r"BF=[0-9.eE+-]+", "BF=%.1f" % bf, params)))
    return cards


def run_once(rng, ng):
    rds = rng.choice([10e3, 20e3, 30e3, 60e3, 200e3])
    deck = "\n".join([
        "* tolerance sweep run (generated)",
        *G.include_cards(),
        *bjt_models(rng),
        *perturbed_cards(rng),
        "RCAPSULE MICOUT 0 %g" % rds,
        G.HARNESS,
        """.control
set noaskquit
alter VSIG ac = 0
alter V48 ac = 1
ac dec 20 10 100k
let cmdb = db(v(P2)-v(P3))
meas ac cm_50  FIND cmdb AT=50
meas ac cm_1k  FIND cmdb AT=1000
meas ac cm_10k FIND cmdb AT=10000
.endc
.end
"""]) + "\n"
    path = os.path.join(HERE, "_tol.cir")
    with open(path, "w", newline="\n") as f:
        f.write(deck)
    out = subprocess.run([ng, "-b", "_tol.cir"], cwd=HERE, capture_output=True, text=True).stdout
    vals = {}
    for k in ("cm_50", "cm_1k", "cm_10k"):
        m = re.search(r"^%s\s*=\s*([-+0-9.eE]+)" % k, out, re.M)
        if not m:
            raise SystemExit("ngspice gave no %s:\n%s" % (k, out[-800:]))
        vals[k] = float(m.group(1))
    return vals


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    rng = random.Random(seed)
    ng = plot_response.ngspice_exe()
    rows = [run_once(rng, ng) for _ in range(n)]
    os.remove(os.path.join(HERE, "_tol.cir"))
    print("common-mode to differential conversion over %d runs (seed %d), dB:" % (n, seed))
    print("            best   median    worst")
    for k, label in (("cm_50", "50 Hz"), ("cm_1k", "1 kHz"), ("cm_10k", "10 kHz")):
        col = sorted(r[k] for r in rows)
        print("  %-7s %6.1f   %6.1f   %6.1f" % (label, col[0], col[len(col) // 2], col[-1]))
    print("(more negative is better; rejection in dB is the same number without the sign)")


if __name__ == "__main__":
    main()
