#!/usr/bin/env python3
"""
Generate sim/p48.cir from ../netlist.py -- the single source of truth.

The PCB (build_pcb.py), the schematic figure and this SPICE deck all derive
from netlist.py, so they cannot drift apart.  This script imports the
COMPONENTS and NETS tables, maps them to ngspice element cards (net names
become node names, GND becomes node 0), then appends the phantom-power test
harness and the analysis .control block.

Pure stdlib -- it must NOT import pcbnew.

Usage:
    python gen_deck.py            # writes sim/p48.cir next to this file
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import netlist as N  # noqa: E402  (path set above)

# Model names the generated cards reference (defined in models/*.lib).
ZENER_MODEL = "BZX84C8V2"          # D1 (netlist value "8.2V" -> this model)
DIODE_MODEL = "D1N4148"            # D2, D3 and both halves of D4
MODEL_LIBS = ("zener_bzx84c8v2.lib", "bjt_bc857c.lib",
              "diode_small_signal.lib", "jfet_j201.lib")

# Skip the connectors: they are the interface the harness drives, not devices.
SKIP_REFS = {"J1", "MIC1"}

# Class-2 ceramic capacitors lose capacitance under DC bias.  The deck uses the
# capacitance each part is expected to HAVE in circuit rather than its marking,
# so the simulated corner frequencies are the realistic ones:
#   C2, C3  1 uF 50 V X7R 0805 at ~22 V bias   -> about half
#   C4      47 uF 16 V X5R 1206 at ~7 V bias   -> a bit under half
# CB2/CB3 sit at ~1 V on 6.3 V parts and C1/C5/C6/C7 are small or C0G, so they
# are used at their nominal value.
EFFECTIVE_C = {"C2": "0.5u", "C3": "0.5u", "C4": "20u"}


def node(net):
    """net name -> SPICE node ('GND' is the global ground, node 0)."""
    return "0" if net == "GND" else net


def pin_to_net():
    """(ref, pad) -> net name, inverted from netlist.NETS."""
    m = {}
    for net, conns in N.NETS.items():
        for ref, pad in conns:
            m[(ref, pad)] = net
    return m


def spice_value(v):
    """KiCad value string -> SPICE numeric suffix ('22uF'->'22u', '10k'->'10k').
    Normalize the micro sign to ASCII 'u' -- ngspice does not accept 'µ'."""
    v = v.replace("µ", "u").replace("μ", "u")
    return v[:-1] if v.endswith("F") else v


def component_cards():
    """Emit the SPICE element cards for every board component (connectors
    excluded).

    Pad-role conventions come straight from netlist.py:
        SOT-23 BJT : pad 1 = B, pad 2 = E, pad 3 = C
        BAV99      : pad 1 = anode, pad 2 = cathode, pad 3 = common
        SOD-323    : pad 1 = K (cathode), pad 2 = A (anode)
        R / C      : pads 1, 2
    """
    p = pin_to_net()
    lines = []

    def net(ref, pad):
        return node(p[(ref, pad)])

    for ref, (value, _sym, _fp) in N.COMPONENTS.items():
        if ref in SKIP_REFS:
            continue
        kind = ref[0]
        if kind == "C":
            val = EFFECTIVE_C.get(ref, spice_value(value))
            note = "   ; %s nominal, DC-bias derated" % value if ref in EFFECTIVE_C else ""
            lines.append(f"{ref} {net(ref,'1')} {net(ref,'2')} {val}{note}")
        elif kind == "R":
            lines.append(f"{ref} {net(ref,'1')} {net(ref,'2')} {spice_value(value)}")
        elif kind == "D" and value == "BAV99":
            # two diodes in series: pad1 -> pad3 -> pad2
            lines.append(f"{ref}A {net(ref,'1')} {net(ref,'3')} {DIODE_MODEL}")
            lines.append(f"{ref}B {net(ref,'3')} {net(ref,'2')} {DIODE_MODEL}")
        elif kind == "D":
            # SPICE diode:  Dxxx  n+ (anode)  n- (cathode)  model
            model = ZENER_MODEL if value.upper().endswith("V") else DIODE_MODEL
            lines.append(f"{ref} {net(ref,'2')} {net(ref,'1')} {model}")
        elif kind == "Q":
            # SPICE BJT:  Qxxx  C  B  E  model   (value string is the model name)
            lines.append(f"{ref} {net(ref,'3')} {net(ref,'1')} {net(ref,'2')} {value}")
        else:
            raise ValueError(f"no SPICE mapping for {ref} ({value})")
    return lines


# ---------------------------------------------------------------------------
# Phantom-power test harness.
#   vph  = +48 V phantom rail        P2/P3 = XLR pins 2 (hot) / 3 (cold)
# The phantom source is 48 V DC for every analysis; its PWL waveform (used only
# by the long transient) holds 48 V for 12 s and then collapses in 1 ms, so one
# run covers both a cold start and a fast power-off.
# Real balanced preamp inputs are DC-blocked, so the 2 k differential load is
# AC-coupled (CINP is a short in-band).
# IZT2/IZT3/IB2/IB3/ISIN are dormant and only enabled by individual tests.
# ---------------------------------------------------------------------------
T_OFF = 12.0
HARNESS = f"""\
* ==== phantom-power test harness ====
V48   vph 0   DC 48 AC 0 PWL(0 48 {T_OFF:g} 48 {T_OFF + 0.001:g} 0)
RF2   vph P2  6.81k
RF3   vph P3  6.81k
* preamp differential input, AC-coupled
RINP  P2  npa 2k
CINP  npa P3  1000u
* ~30 m mic cable, pin-to-shield
CCB2  P2  0   3n
CCB3  P3  0   3n
* leg-impedance test injectors and DC-bias substitutes (enabled only in test 2)
IZT2  0   P2  DC 0 AC 0
IZT3  0   P3  DC 0 AC 0
IB2   0   P2  DC 0
IB3   0   P3  DC 0
* capsule stand-in: internal common-source JFET plus the capsule's own RF
* capacitors (10 pF + 33 pF, per the AOM-5024L-HD-R data sheet).  VSIG carries
* three roles:
*   DC 0        -> quiescent gate (electret self-biases near Vgs=0, ~Idss)
*   AC 1        -> unit drive for the gain / noise analyses
*   PWL step    -> -10 mV gate step at t=1 s for the polarity transient.
* The step is NEGATIVE on purpose: at Vgs=0 a positive step would forward-bias
* the JFET gate junction; a small downward step stays linear.
JCAP  MICOUT vsig 0 J201
CCAPS MICOUT 0 43p
VSIG  vsig 0  DC 0 AC 1 PWL(0 0 0.9999 0 1 -10m 5 -10m)
* large-signal test tone injected at the capsule node (amplitude set in test 7)
ISIN  MICOUT 0 DC 0 SIN(0 0 1k)
"""


def analysis_block():
    """The ngspice .control block.

    Every asserted quantity is printed as a scalar on its own line so run.ps1
    can parse "name = value" and range-check it.
    """
    r1 = spice_value(N.COMPONENTS["R1"][0])   # KCL uses the live netlist values
    r2 = spice_value(N.COMPONENTS["R2"][0])
    r9 = spice_value(N.COMPONENTS["R9"][0])
    text = r""".control
set noaskquit
set numdgt=7

echo
echo "########## 1. OPERATING POINT ##########"
op
* pin currents = current the phantom feed delivers into each XLR pin
let irf2 = (v(vph)-v(P2))/6810
let irf3 = (v(vph)-v(P3))/6810
* emitter currents, and the zener current by KCL at VRAW
let ie2 = (v(T2)-v(Q2E))/__R1__
let ie3 = (v(T3)-v(Q3E))/__R2__
let izener = ie2 + ie3 - (v(VRAW)-v(VPIP))/__R9__
* follower collector-emitter voltage and dissipation; DC across the bypass caps
let vce2 = v(Q2E)-v(VRAW)
let vce3 = v(Q3E)-v(VRAW)
let pq2 = vce2*ie2
let vcb2 = v(T2)-v(Q2E)
let vc2 = v(Q2B)-v(MICOUT)
print v(P2) v(P3) v(VRAW) v(VPIP) v(MICOUT) v(Q2B) v(Q3B)
print irf2 irf3 ie2 ie3 izener vce2 vce3 pq2 vcb2 vc2

echo
echo "########## 2. AC SOURCE IMPEDANCE of each leg ##########"
* Isolate the adapter's own source impedance: open the phantom feeds, the
* preamp load and the cable capacitance, hold each leg's DC current with a
* current source (AC-open), inject 1 A AC into one pin -> Z = |V(pin)|.
alter RF2  = 1e12
alter RF3  = 1e12
alter RINP = 1e12
alter CCB2 = 1e-15
alter CCB3 = 1e-15
alter IB2 dc = $&irf2
alter IB3 dc = $&irf3
* every AC source is active in an AC analysis, so silence the capsule drive
alter VSIG ac = 0
alter IZT2 ac = 1
ac dec 10 10 100k
meas ac zout2_50   FIND vm(P2) AT=50
meas ac zout2_1k   FIND vm(P2) AT=1000
meas ac zout2_20k  FIND vm(P2) AT=20000
alter IZT2 ac = 0
alter IZT3 ac = 1
ac dec 10 10 100k
meas ac zout3_50   FIND vm(P3) AT=50
meas ac zout3_1k   FIND vm(P3) AT=1000
meas ac zout3_20k  FIND vm(P3) AT=20000
* restore the harness for the following analyses
alter IZT3 ac = 0
alter VSIG ac = 1
alter IB2 dc = 0
alter IB3 dc = 0
alter RF2  = 6.81k
alter RF3  = 6.81k
alter RINP = 2k
alter CCB2 = 3n
alter CCB3 = 3n

echo
echo "########## 3. AC GAIN capsule(MICOUT) -> differential (P2-P3) ##########"
ac dec 20 10 100k
let vdiff = v(P2)-v(P3)
let gdb   = db(vdiff/v(MICOUT))
let vdre  = real(vdiff)
meas ac g_20     FIND gdb  AT=20
meas ac g_100    FIND gdb  AT=100
meas ac g_1k     FIND gdb  AT=1000
meas ac g_20k    FIND gdb  AT=20000
meas ac g_mid_hi MAX  gdb  FROM=20 TO=20000
meas ac g_mid_lo MIN  gdb  FROM=20 TO=20000
* absolute polarity: real part of vdiff for a +1 V gate drive.  Negative means
* a positive gate excursion gives a negative-going output: the capsule's own
* common-source FET inverts, the adapter does not.
meas ac vdre_1k  FIND vdre AT=1000

echo
echo "########## 4. COMMON-MODE REJECTION (phantom rail ripple -> differential) ##########"
* Drive both pins in common mode through the matched 6.81 k feeds and look at
* what leaks into the differential output.  With ideal parts this is limited
* only by how well the two legs' impedances match.
alter VSIG ac = 0
alter V48 ac = 1
ac dec 20 10 100k
let cmdb = db(v(P2)-v(P3))
meas ac cm_50   FIND cmdb AT=50
meas ac cm_1k   FIND cmdb AT=1000
meas ac cm_10k  FIND cmdb AT=10000
alter V48 ac = 0
alter VSIG ac = 1

echo
echo "########## 5. TRANSIENT cold start, then fast power-off at t=__TOFF__ s ##########"
tran 1m 14 0 1m uic
let reb2 = v(Q2B)-v(Q2E)
let reb3 = v(Q3B)-v(Q3E)
let vce2t = v(Q2E)-v(VRAW)
meas tran p2_max       MAX  v(P2)     FROM=0 TO=__TOFF__
meas tran vce_max      MAX  vce2t     FROM=0 TO=__TOFF__
meas tran micout_max   MAX  v(MICOUT) FROM=0 TO=__TOFF__
meas tran reb_on_max   MAX  reb2      FROM=0 TO=__TOFF__
meas tran vpip_0p3     FIND v(VPIP) AT=0.3
meas tran vpip_1s      FIND v(VPIP) AT=1
meas tran vpip_10s     FIND v(VPIP) AT=10
meas tran p2_0p1       FIND v(P2) AT=0.1
meas tran p2_1s        FIND v(P2) AT=1
meas tran t_90pct      WHEN v(VPIP)=6.45 RISE=1
* after the supply collapses: reverse base-emitter stress and capsule node
meas tran reb2_off_max MAX  reb2      FROM=__TOFF__ TO=14
meas tran reb3_off_max MAX  reb3      FROM=__TOFF__ TO=14
meas tran micout_off_min MIN v(MICOUT) FROM=__TOFF__ TO=14

echo
echo "########## 6. TRANSIENT polarity cross-check (gate steps -10 mV) ##########"
* Start from the settled bias; step the capsule gate DOWN 10 mV.  The capsule
* FET inverts, so the differential output steps UP (vd_blip > 0), which must
* agree with vdre_1k < 0 from test 3.
tran 100u 1.2
let vd = v(P2)-v(P3)
meas tran vd_base FIND vd AT=0.98
meas tran vd_hi   MAX  vd FROM=1.0 TO=1.05
meas tran vd_lo   MIN  vd FROM=1.0 TO=1.05
let vd_blip = vd_hi - vd_base
print vd_base vd_hi vd_lo vd_blip

echo
echo "########## 7. LARGE SIGNAL  1 kHz, ~1.1 Vrms at the capsule node ##########"
* About the capsule's rated 110 dB SPL maximum with a 6.8 k load.
alter @ISIN[sin] = [ 0 280u 1k ]
set nfreqs=10
tran 5u 0.26 0 5u
let vdl = v(P2)-v(P3)
meas tran mic_hi MAX v(MICOUT) FROM=0.25 TO=0.26
meas tran mic_lo MIN v(MICOUT) FROM=0.25 TO=0.26
meas tran out_hi MAX vdl FROM=0.25 TO=0.26
meas tran out_lo MIN vdl FROM=0.25 TO=0.26
let mic_vrms = (mic_hi - mic_lo)/2.828
let out_vrms = (out_hi - out_lo)/2.828
print mic_vrms out_vrms
fourier 1k vdl
alter @ISIN[sin] = [ 0 0 1k ]

echo
echo "########## 8. NOISE (informational, no assertion) ##########"
* Includes the JFET stand-in's own noise and excludes the zener's avalanche
* noise (SPICE has no model for it), so read this as an order of magnitude.
noise v(P2,P3) VSIG dec 10 20 20k 1
print onoise_total inoise_total

echo
echo "########## DONE ##########"
.endc
.end
"""
    return (text.replace("__R1__", r1).replace("__R2__", r2).replace("__R9__", r9)
            .replace("__TOFF__", "%g" % T_OFF))


def include_cards():
    return [f".include models/{name}" for name in MODEL_LIBS]  # relative to sim/


def build_deck():
    parts = [
        "* p48_pip_adapter -- SPICE deck GENERATED by sim/gen_deck.py",
        "* Source of truth: ../netlist.py.  Do not hand-edit; regenerate instead.",
        "* Nodes are net names from netlist.NETS; GND -> 0.",
        "*",
        *include_cards(),
        "",
        "* ==== circuit (generated from netlist.py) ====",
        *component_cards(),
        "",
        HARNESS,
        analysis_block(),
    ]
    return "\n".join(parts) + "\n"


def main():
    out = os.path.join(HERE, "p48.cir")
    with open(out, "w", newline="\n") as f:
        f.write(build_deck())
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
