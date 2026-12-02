#!/usr/bin/env python3
"""
Draw the schematic of the P48 -> 8V PIP adapter (rev F) with schemdraw and save
it to images/schematic.svg + images/schematic.webp (rasterized via Inkscape).

Every connection is drawn as a wire -- no named net flags -- and the phantom
source inside the preamp is shown (in grey) so it is clear where the supply
comes from.  The topology matches netlist.py exactly:

  GND    J1.1 MIC1.2 D1.A D4.1 C1.2 C4.2 C5.2 C6.2 C7.2 R4.2 R7.2 R5.2
  P2     J1.2 RB2.1 C6.1            P3     J1.3 RB3.1 C7.1
  T2     RB2.2 R1.1 CB2.1 R3.1      T3     RB3.2 R2.1 CB3.1 R6.1
  Q2E    R1.2 CB2.2 Q2.E D2.K       Q3E    R2.2 CB3.2 Q3.E D3.K
  Q2B    R3.2 R4.1 C2.2 Q2.B D2.A   Q3B    R6.2 R7.1 C3.1 Q3.B D3.A
  N3     C3.2 R5.1
  MICOUT MIC1.1 R10.2 C2.1 C5.1 D4.3
  VPIP   R9.2 C4.1 R10.1 D4.2
  VRAW   Q2.C Q3.C D1.K C1.1 R9.1

    python scripts/gen_schematic.py

check_against_netlist() cross-checks the part values printed on the drawing
against netlist.py, so a value change that is not carried into the figure
fails loudly instead of silently drifting.
"""
import os
import shutil
import subprocess
import sys

import schemdraw
import schemdraw.elements as elm

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import netlist as NL  # noqa: E402

OUT = os.path.join(ROOT, "images", "schematic.webp")

INK = "#17242f"
NET = "#8a1c1c"
GREY = "#7b8794"
schemdraw.config(unit=2.4, fontsize=12, lw=1.8, color=INK)
d = schemdraw.Drawing(show=False)

# value strings shown on the drawing, keyed by reference (checked below)
VAL = {
    "R1": "330 Ω", "R2": "330 Ω", "RB2": "47 Ω", "RB3": "47 Ω",
    "R3": "47 k", "R4": "680 k", "R6": "47 k", "R7": "680 k",
    "R5": "5.6 k", "R9": "2.2 k", "R10": "6.8 k",
    "CB2": "100 µF", "CB3": "100 µF", "C2": "1 µF", "C3": "1 µF",
    "C1": "100 nF", "C4": "47 µF", "C5": "22 pF", "C6": "470 pF", "C7": "470 pF",
    "D1": "8.2 V", "D2": "1N4148WS", "D3": "1N4148WS", "D4": "BAV99",
    "Q2": "BC857C", "Q3": "BC857C",
}


def check_against_netlist():
    def norm(s):
        return (s.replace(" ", "").replace("Ω", "").replace("µ", "u")
                .replace("F", "").replace("V", "").lower())
    bad = []
    for ref, shown in VAL.items():
        want = NL.COMPONENTS[ref][0]
        if norm(shown) != norm(want):
            bad.append("%s: drawing says %r, netlist says %r" % (ref, shown, want))
    missing = set(NL.COMPONENTS) - set(VAL) - {"J1", "MIC1"}
    if bad or missing:
        raise SystemExit("schematic out of date: %s %s" % (bad, sorted(missing)))


# ---- drawing helpers: elements are drawn bare and labelled explicitly, so a
# ---- label can never land on a junction ------------------------------------
def dot(p, color=INK):
    d.add(elm.Dot().at(p).color(color))


def wire(*pts, color=INK):
    for a, b in zip(pts, pts[1:]):
        d.add(elm.Line().at(a).to(b).color(color))


def gnd(p):
    d.add(elm.Ground().at(p))


def txt(p, s, color=INK, size=12, halign="center"):
    d.add(elm.Label().at(p).label(s, color=color, fontsize=size, halign=halign))


def part(kind, a, b, ref=None, side="left", color=INK, text=None, size=12, gap=0.5):
    """Draw a two-terminal part from a to b and label it beside its middle.
    side: left/right for vertical parts, top/bottom for horizontal ones."""
    d.add(kind().at(a).to(b).color(color))
    s = text if text is not None else ("%s\n%s" % (ref, VAL[ref]) if ref else None)
    if not s:
        return
    mx, my = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
    lines = s.count("\n") + 1
    if side == "left":
        txt((mx - gap, my - 0.16 * lines), s, color=color, size=size, halign="right")
    elif side == "right":
        txt((mx + gap, my - 0.16 * lines), s, color=color, size=size, halign="left")
    elif side == "top":
        txt((mx, my + gap + 0.2 + 0.2 * lines), s, color=color, size=size)
    else:
        txt((mx, my - gap - 0.42 * lines), s, color=color, size=size)


R, C, D, Z = elm.Resistor, elm.Capacitor, elm.Diode, elm.Zener

# ---- vertical levels --------------------------------------------------------
Y_PH = 10.2      # phantom rail inside the preamp
Y_PIN = 7.6      # XLR pin terminals
Y_T = 6.2        # pin-side rail of each output leg (T2 / T3)
Y_E = 3.4        # emitter node
Y_B = 2.0        # base / capsule-node row
Y_G = -0.6       # ground return of the base-row parts
Y_V = -2.8       # VRAW rail (collectors)
Y_VG = -5.2      # ground of the supply parts


def leg(xb, q, r_pin, r_gnd, r_e, cb, d_be, r_bo, c_rf, pin_no, pin_name, rail):
    """One output leg.  xb is the x of the base-divider column.  Returns the
    base node, the collector foot on the VRAW rail and the phantom-rail node."""
    xq = xb + 2.0                    # transistor base terminal
    # base divider: pin-side resistor down from the T rail, ground-side to GND
    dot((xb, Y_T))
    part(R, (xb, Y_T), (xb, Y_B), r_pin, "left")
    dot((xb, Y_B))
    part(R, (xb, Y_B), (xb, Y_G), r_gnd, "left")
    gnd((xb, Y_G))
    # transistor: emitter up to the emitter node, collector down to VRAW
    wire((xb, Y_B), (xq, Y_B))
    t = elm.BjtPnp(circle=True).at((xq, Y_B)).anchor("base")
    d.add(t)
    xe = t.emitter[0]
    txt((xe + 0.6, Y_B - 0.55), "%s\n%s" % (q, VAL[q]), size=12, halign="left")
    wire(t.emitter, (xe, Y_E))
    dot((xe, Y_E))
    wire(t.collector, (xe, Y_V))
    dot((xe, Y_V))
    # emitter resistor and its bypass capacitor, both up to the T rail
    part(R, (xe, Y_E), (xe, Y_T), r_e, "left", gap=0.45)
    dot((xe, Y_T))
    xc = xe + 2.2
    wire((xe, Y_E), (xc, Y_E))
    part(C, (xc, Y_E), (xc, Y_T), cb, "right")
    dot((xc, Y_T))
    # base-emitter protection diode: anode on the base, cathode on the emitter
    xd = xb + 0.75
    dot((xd, Y_B))
    wire((xd, Y_B), (xd, Y_E))
    part(D, (xd, Y_E), (xe, Y_E), text="%s  %s" % (d_be, VAL[d_be]), side="top", size=10, gap=-0.05)
    # T rail, build-out resistor, RF shunt, XLR pin
    wire((xb, Y_T), (xc, Y_T))
    txt(((xb + xe) / 2.0, Y_T + 0.25), rail, color=NET, size=10)
    xp = xc + 3.6
    part(R, (xc, Y_T), (xp, Y_T), r_bo, "bottom", gap=0.2)
    dot((xp, Y_T))
    part(C, (xp, Y_T), (xp, Y_T - 2.7), c_rf, "right")
    gnd((xp, Y_T - 2.7))
    # the pin itself, and the preamp's phantom feed above it (grey = off-board)
    wire((xp, Y_T), (xp, Y_PIN))
    d.add(elm.Dot(open=True).at((xp, Y_PIN)))
    txt((xp + 0.4, Y_PIN - 0.33), "XLR pin %s  (%s)" % (pin_no, pin_name), color=NET, size=12, halign="left")
    txt((xp - 0.4, Y_PIN - 0.33), "≈ 28 V", color=GREY, size=10, halign="right")
    part(R, (xp, Y_PIN), (xp, Y_PH), text="6.8 k", side="right", color=GREY, size=11)
    dot((xp, Y_PH), GREY)
    return (xb, Y_B), (xe, Y_V), (xp, Y_PH), xc


# =============================================================================
# capsule and its supply (left)
# =============================================================================
X_VP = 0.0       # VPIP riser
X_MIC = 3.0      # capsule
X_C5 = 4.9
X_R10 = 6.6      # capsule load
X_D4 = 8.3

# capsule: drawn as a labelled two-terminal block (+ = output, - = case/ground)
BOX_W, BOX_T, BOX_B = 0.75, Y_B - 0.55, Y_B - 2.05
wire((X_MIC - BOX_W, BOX_T), (X_MIC + BOX_W, BOX_T), (X_MIC + BOX_W, BOX_B),
     (X_MIC - BOX_W, BOX_B), (X_MIC - BOX_W, BOX_T))
wire((X_MIC, Y_B), (X_MIC, BOX_T))
wire((X_MIC, BOX_B), (X_MIC, Y_G))
gnd((X_MIC, Y_G))
txt((X_MIC, BOX_T - 0.5), "+", color=NET, size=14)
txt((X_MIC, BOX_B + 0.3), "−", color=NET, size=14)
txt((X_MIC - BOX_W - 0.25, (BOX_T + BOX_B) / 2.0 - 0.35), "MIC1\nAOM-5024\ncapsule", size=11, halign="right")

# capsule node row
wire((X_MIC, Y_B), (X_D4, Y_B))
for x in (X_C5, X_R10, X_D4):
    dot((x, Y_B))
txt(((X_C5 + X_R10) / 2.0, Y_B + 0.25), "MICOUT", color=NET, size=10)
part(C, (X_C5, Y_B), (X_C5, Y_G), "C5", "right", gap=0.45)
gnd((X_C5, Y_G))
# D4: clamp to GND (lower half) and to VPIP (upper half)
part(D, (X_D4, Y_G), (X_D4, Y_B), text="D4 a\nBAV99", side="right", size=11, gap=0.45)
gnd((X_D4, Y_G))
part(D, (X_D4, Y_B), (X_D4, Y_T), text="D4 b", side="right", size=11, gap=0.45)
# R10 from VPIP down to the capsule node
part(R, (X_R10, Y_T), (X_R10, Y_B), "R10", "left")
# VPIP: top-left rail, down the left edge to the filter
wire((X_VP, Y_T), (X_D4, Y_T))
dot((X_R10, Y_T))
txt((X_VP + 2.4, Y_T + 0.25), "VPIP  ≈ 7.5 V", color=NET, size=11)
wire((X_VP, Y_T), (X_VP, Y_V))
dot((X_VP, Y_V))
part(C, (X_VP, Y_V), (X_VP, Y_VG), "C4", "right")
gnd((X_VP, Y_VG))

# =============================================================================
# the two output legs
# =============================================================================
X_HOT, X_COLD = 12.6, 27.0
hot_b, hot_c, hot_ph, hot_xc = leg(X_HOT, "Q2", "R3", "R4", "R1", "CB2", "D2", "RB2", "C6", "2", "hot", "T2")
cold_b, cold_c, cold_ph, cold_xc = leg(X_COLD, "Q3", "R6", "R7", "R2", "CB3", "D3", "RB3", "C7", "3", "cold", "T3")

# hot base: driven by the capsule through C2
part(C, (X_D4, Y_B), hot_b, "C2", "top", gap=0.3)
# cold base: AC-grounded through C3 + R5 (R5 mirrors the capsule's impedance)
xn = X_COLD - 3.2
part(C, (xn, Y_B), cold_b, "C3", "top", gap=0.3)
part(R, (xn, Y_B), (xn, Y_G), "R5", "left")
gnd((xn, Y_G))

# =============================================================================
# VRAW: both collectors -> zener -> R9/C4 filter -> VPIP
# =============================================================================
X_D1, X_C1, X_R9 = 10.4, 8.0, 5.6
wire((X_C1, Y_V), cold_c)
txt(((hot_c[0] + cold_c[0]) / 2.0, Y_V + 0.25), "VRAW  8.2 V  (fed by both collectors)", color=NET, size=11)
dot((X_D1, Y_V))
part(Z, (X_D1, Y_VG), (X_D1, Y_V), "D1", "right", gap=0.55)
gnd((X_D1, Y_VG))
dot((X_C1, Y_V))
part(C, (X_C1, Y_V), (X_C1, Y_VG), "C1", "right")
gnd((X_C1, Y_VG))
part(R, (X_C1, Y_V), (X_R9 - 2.4, Y_V), "R9", "top", gap=0.3)
wire((X_R9 - 2.4, Y_V), (X_VP, Y_V))

# =============================================================================
# preamp side (grey): the phantom supply, and XLR pin 1
# =============================================================================
wire(hot_ph, cold_ph, color=GREY)
xm = (hot_ph[0] + cold_ph[0]) / 2.0
dot((xm, Y_PH), GREY)
d.add(elm.Line().at((xm, Y_PH)).up().length(0.6).color(GREY))
txt((xm, Y_PH + 0.85), "+48 V phantom supply and feed resistors: inside the preamp, not on this board",
    color=GREY, size=11)
XP1 = cold_ph[0] + 5.2
d.add(elm.Dot(open=True).at((XP1, Y_PIN)))
txt((XP1 + 0.4, Y_PIN - 0.33), "XLR pin 1  (shield)", color=NET, size=12, halign="left")
wire((XP1, Y_PIN), (XP1, Y_T - 0.2))
gnd((XP1, Y_T - 0.2))

# operating-point notes
txt((hot_xc + 0.45, Y_E - 0.75), "only ≈ 1 V sits across\nR1 and CB2", color=GREY, size=10, halign="left")
txt((cold_xc + 0.45, Y_E - 0.75), "only ≈ 1 V sits across\nR2 and CB3", color=GREY, size=10, halign="left")
txt((X_HOT - 0.35, Y_B - 0.5), "≈ 26 V", color=GREY, size=10, halign="right")
txt((xn - 0.7, Y_G - 0.55), "R5 mirrors the capsule's\nsource impedance", color=GREY, size=10, halign="right")

txt(((X_VP + XP1) / 2.0 + 1.0, Y_VG - 1.6),
    "P48 → 8 V PIP adapter, rev F   ·   impedance-balanced: pin 2 carries the audio, "
    "pin 3 is an identical silent leg   ·   ≈ 2.9 mA per pin",
    color=GREY, size=12)

check_against_netlist()

# ---- save + rasterize ----
SVG = os.path.splitext(OUT)[0] + ".svg"
d.save(SVG)
print("wrote", SVG)
ink = shutil.which("inkscape") or r"C:\Program Files\Inkscape\bin\inkscape.exe"
if os.path.exists(ink):
    from PIL import Image
    tmp_png = os.path.splitext(OUT)[0] + ".__tmp.png"
    subprocess.run([ink, SVG, "--export-type=png", "--export-filename=" + tmp_png,
                    "--export-width=2800", "--export-background=#ffffff"], check=True)
    Image.open(tmp_png).save(OUT, "WEBP", lossless=True, method=6)  # crisp lines/text
    os.remove(tmp_png)
    print("wrote", OUT)
else:
    print("Inkscape not found; wrote SVG only:", SVG)
