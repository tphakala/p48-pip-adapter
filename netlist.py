"""
Authoritative netlist / footprint / placement description for the
P48 -> 8V PIP adapter (rev F).

This module is the single source of truth for connectivity.  The design is
schematic-free: the PCB builder (build_pcb.py) synthesizes the board directly
from the tables below, the SPICE deck (sim/gen_deck.py) is generated from them,
and the schematic figure (scripts/gen_schematic.py -> images/schematic.webp)
draws the same circuit, so the three cannot drift apart.

--------------------------------------------------------------------------
Circuit (rev F): two matched PNP emitter followers biased from the XLR pins

  Phantom power arrives on XLR pins 2 and 3 through the preamp's 6.8 k feed
  resistors.  Each pin has an identical output leg:

    pin --RBx(47R)-- Tx --R1/R2(330R) || CBx(100u)-- emitter   (PNP, BC857C)
    Tx  --R3/R6(47k)-- base --R4/R7(680k)-- GND                (bias divider)
    collector -> VRAW

  The divider references each base to its own pin, so the transistor (not a
  large series resistor) drops the pin voltage and the emitter resistor and
  its bypass capacitor see only ~1 V.  DC current per pin follows the load
  line  I ~= (Vpin - 11 V) / 5.1 k, about 2.9 mA at P48, and scales down
  gracefully on weaker phantom supplies.

  Hot leg (pin 2, carries the audio): Q2's base is driven by the capsule
  through C2.  Cold leg (pin 3, silent): Q3's base is AC-grounded through
  C3 + R5, where R5 mirrors the capsule's source impedance so both legs
  present the same impedance to the preamp (impedance-balanced output).

  Capsule supply: both collectors feed VRAW, clamped to 8.2 V by D1.  R9/C4
  low-pass VRAW into the quiet VPIP rail, and R10 biases the capsule from it.

  Protection: D2/D3 stop the base-emitter junctions being reverse biased when
  phantom is removed or a pin is shorted; D4 clamps the capsule node between
  GND and VPIP during those transients.  C6/C7 shunt cable-borne RF at the
  pins, C5 damps and RF-filters the capsule node.

  Values were chosen and verified in ngspice (sim/); they are not yet
  confirmed on a bench prototype.
--------------------------------------------------------------------------
"""

# Standard KiCad footprint libraries (installed with KiCad 10).
FP_SOT23   = ("Package_TO_SOT_SMD", "SOT-23")
FP_SOD323  = ("Diode_SMD",          "D_SOD-323")
FP_C1206   = ("Capacitor_SMD",      "C_1206_3216Metric")
FP_C0805   = ("Capacitor_SMD",      "C_0805_2012Metric")
FP_C0603   = ("Capacitor_SMD",      "C_0603_1608Metric")
FP_R0603   = ("Resistor_SMD",       "R_0603_1608Metric")

# Custom footprints are built inline by build_pcb.py.
FP_XLR = ("custom", "XLR_SolderCup")   # 3 face pads, Neutrik NC3MXX pin pitch
FP_MIC = ("custom", "MIC_2pad")        # 2 THT pads for the AOM-5024 capsule

# ref -> (value, symbol lib_id, footprint)
COMPONENTS = {
    "J1":   ("XLR3",     "Connector:XLR3",               FP_XLR),
    "MIC1": ("AOM5024",  "Connector:Conn_01x02_Male",    FP_MIC),
    # Output followers.  The C gain group (hFE 420-800) is required: the 47k/680k
    # base dividers assume a few uA of base current, and high gain keeps the
    # two legs' output impedances matched.  BC860C is a drop-in alternative.
    "Q2":   ("BC857C",   "Transistor_BJT:BC857",         FP_SOT23),
    "Q3":   ("BC857C",   "Transistor_BJT:BC857",         FP_SOT23),
    "D1":   ("8.2V",     "Device:D_Zener",               FP_SOD323),
    "D2":   ("1N4148WS", "Diode:1N4148WS",               FP_SOD323),
    "D3":   ("1N4148WS", "Diode:1N4148WS",               FP_SOD323),
    "D4":   ("BAV99",    "Diode:BAV99",                  FP_SOT23),
    # Emitter resistors and their bypass capacitors.  Only ~1 V DC sits across
    # CB2/CB3, so an ordinary low-voltage 100 uF MLCC keeps its capacitance.
    "R1":   ("330",      "Device:R",                     FP_R0603),
    "R2":   ("330",      "Device:R",                     FP_R0603),
    "CB2":  ("100uF",    "Device:C",                     FP_C1206),
    "CB3":  ("100uF",    "Device:C",                     FP_C1206),
    "RB2":  ("47",       "Device:R",                     FP_R0603),
    "RB3":  ("47",       "Device:R",                     FP_R0603),
    # Base bias dividers, referenced to the pins.
    "R3":   ("47k",      "Device:R",                     FP_R0603),
    "R4":   ("680k",     "Device:R",                     FP_R0603),
    "R6":   ("47k",      "Device:R",                     FP_R0603),
    "R7":   ("680k",     "Device:R",                     FP_R0603),
    # Base coupling.  The bases sit near the pin voltage (~26 V) and the capsule
    # near 4-5 V, so C2/C3 carry ~22 V DC and MUST be 50 V parts.
    # POLARITY: the adapter itself is non-inverting from the capsule terminal to
    # pin 2.  If a bench test shows the capsule inverts, swap the two base
    # networks (C2 to Q3B, C3+R5 to Q2B) so pin 3 becomes the driven leg.
    "C2":   ("1uF",      "Device:C",                     FP_C0805),
    "C3":   ("1uF",      "Device:C",                     FP_C0805),
    "R5":   ("5.6k",     "Device:R",                     FP_R0603),
    # Capsule supply and input.
    "C1":   ("100nF",    "Device:C",                     FP_C0603),
    "R9":   ("2.2k",     "Device:R",                     FP_R0603),
    "C4":   ("47uF",     "Device:C",                     FP_C1206),
    "R10":  ("6.8k",     "Device:R",                     FP_R0603),
    "C5":   ("22pF",     "Device:C",                     FP_C0603),
    # RF shunts at the XLR pins.
    "C6":   ("470pF",    "Device:C",                     FP_C0603),
    "C7":   ("470pF",    "Device:C",                     FP_C0603),
}

# ref -> (part specification, function).  Human-readable BOM detail that the
# value string alone does not carry (ratings, dielectric, tolerance).
BOM_NOTES = {
    "Q2":   ("BC857C PNP, 45 V, hFE 420-800 (C group)", "hot output follower"),
    "Q3":   ("BC857C PNP, 45 V, hFE 420-800 (C group)", "cold output follower"),
    "D1":   ("8.2 V zener, 5 %, >=200 mW (BZT52C8V2S / MM3Z8V2)", "capsule supply clamp"),
    "D2":   ("1N4148WS switching diode", "Q2 base-emitter protection"),
    "D3":   ("1N4148WS switching diode", "Q3 base-emitter protection"),
    "D4":   ("BAV99 dual series diode", "capsule node clamp (GND / VPIP)"),
    "R1":   ("330 R 1 %", "hot emitter resistor"),
    "R2":   ("330 R 1 %", "cold emitter resistor"),
    "CB2":  ("100 uF 6.3 V X5R 20 %", "hot emitter bypass"),
    "CB3":  ("100 uF 6.3 V X5R 20 %", "cold emitter bypass"),
    "RB2":  ("47 R 1 %", "hot build-out (cable stability)"),
    "RB3":  ("47 R 1 %", "cold build-out (cable stability)"),
    "R3":   ("47 k 1 %", "hot base divider, pin side"),
    "R4":   ("680 k 1 %", "hot base divider, ground side"),
    "R6":   ("47 k 1 %", "cold base divider, pin side"),
    "R7":   ("680 k 1 %", "cold base divider, ground side"),
    "C2":   ("1 uF 50 V X7R 10 %", "capsule to hot base coupling"),
    "C3":   ("1 uF 50 V X7R 10 %", "cold base AC ground"),
    "R5":   ("5.6 k 1 %", "cold base source-impedance match"),
    "C1":   ("100 nF 16 V (or higher) X7R", "VRAW bypass at the collectors"),
    "R9":   ("2.2 k 1 %", "VRAW to VPIP filter"),
    "C4":   ("47 uF 16 V X5R 20 %", "VPIP filter reservoir"),
    "R10":  ("6.8 k 1 %", "capsule load / bias"),
    "C5":   ("22 pF 50 V C0G", "capsule node RF shunt and damping"),
    "C6":   ("470 pF C0G 5 %, 50 V or higher", "pin 2 RF shunt"),
    "C7":   ("470 pF C0G 5 %, 50 V or higher", "pin 3 RF shunt"),
}

# Pad roles for reference (not consumed programmatically):
#   SOT-23 BJT : pad "1"=B, "2"=E, "3"=C
#   BAV99      : pad "1"=anode, "2"=cathode, "3"=common (cathode of 1, anode of 2)
#   SOD-323    : pad "1"=K (cathode), "2"=A (anode)
#   R / C      : pads "1","2"

# net name -> list of (ref, pad_number)
NETS = {
    "GND":    [("J1", "1"), ("MIC1", "2"), ("D1", "2"), ("D4", "1"),
               ("C1", "2"), ("C4", "2"), ("C5", "2"), ("C6", "2"), ("C7", "2"),
               ("R4", "2"), ("R7", "2"), ("R5", "2")],
    "P2":     [("J1", "2"), ("RB2", "1"), ("C6", "1")],
    "P3":     [("J1", "3"), ("RB3", "1"), ("C7", "1")],
    # pin side of each output leg, behind the 47 R build-out
    "T2":     [("RB2", "2"), ("R1", "1"), ("CB2", "1"), ("R3", "1")],
    "T3":     [("RB3", "2"), ("R2", "1"), ("CB3", "1"), ("R6", "1")],
    "Q2E":    [("R1", "2"), ("CB2", "2"), ("Q2", "2"), ("D2", "1")],
    "Q3E":    [("R2", "2"), ("CB3", "2"), ("Q3", "2"), ("D3", "1")],
    "Q2B":    [("R3", "2"), ("R4", "1"), ("C2", "2"), ("Q2", "1"), ("D2", "2")],
    "Q3B":    [("R6", "2"), ("R7", "1"), ("C3", "1"), ("Q3", "1"), ("D3", "2")],
    "N3":     [("C3", "2"), ("R5", "1")],
    "MICOUT": [("MIC1", "1"), ("R10", "2"), ("C2", "1"), ("C5", "1"), ("D4", "3")],
    "VPIP":   [("R9", "2"), ("C4", "1"), ("R10", "1"), ("D4", "2")],
    "VRAW":   [("Q2", "3"), ("Q3", "3"), ("D1", "1"), ("C1", "1"), ("R9", "1")],
}

# Nets that carry the supply current as tracks get the wider "Power" netclass
# (consumed by build_pcb.patch_project_netclass).  GND is deliberately NOT here:
# it is distributed as the solid In1.Cu/In2.Cu ground planes, not a track.
POWER_NETS = ["P2", "P3", "T2", "T3", "Q2E", "Q3E", "VRAW", "VPIP"]

# ---------------------------------------------------------------------------
# Board geometry + parametric placement.  Origin at top-left; +Y downward.
# No absolute-coordinate patching: positions are computed from the row table
# below and the real footprint courtyards, so no two courtyards overlap.
# ---------------------------------------------------------------------------
BOARD_W = 11.1
BOARD_T = 0.8           # THIN 4-layer: the edge must slip between the XLR pins
BOARD_L = 35.325        # unchanged from rev E, so housings and fit tests carry over

# real KiCad courtyard (X, Y mm) at rotation 0
COURTYARD = {
    FP_R0603: (3.05, 1.55), FP_C0603: (3.05, 1.55),
    FP_C1206: (4.69, 2.39), FP_C0805: (3.49, 2.05),
    FP_SOT23: (3.95, 3.49), FP_SOD323: (3.29, 1.99),
    FP_XLR: (9.8, 8.4), FP_MIC: (7.0, 2.6),
}
# real pad-copper extent (X, Y mm) at rotation 0 -- used for the copper-overlap
# check and for keeping stitching vias off pads
PAD_EXTENT = {
    FP_R0603: (2.45, 0.95), FP_C0603: (2.45, 0.95),
    FP_C1206: (4.10, 1.80), FP_C0805: (2.90, 1.45),
    FP_SOT23: (3.35, 2.50), FP_SOD323: (2.70, 0.45),
    FP_XLR: (9.6, 8.0), FP_MIC: (6.6, 2.2),
}

_Y0 = 4.1               # first row centre (clears the capsule pads and their labels)
_ROW_GAP = 0.02         # clear distance between the courtyards of adjacent rows

# Placement rows, top (capsule end) to bottom (XLR end).  Each entry is a ref or
# (ref, rotation_deg).  Parts in a row are spread across the board with equal
# gaps between courtyards.
#
# Right column = hot leg, left column = cold leg, centre = the shared capsule
# supply; the two output legs are mirror images.  The hot leg is on the right
# because XLR pin 2 is the right-hand front pad: capsule + pad, hot follower and
# pin 2 then line up down one side and no signal has to cross the board.  Parts
# are turned so that every GND pad faces a gap between columns (where its plane
# via fits) and every pin-side pad faces its XLR pad.
ROWS = [
    ["R9", ("C5", 180), "R10"],             # VPIP feed, capsule-node RF cap, capsule bias
    ["C4", "D4"],                           # VPIP reservoir, capsule clamp
    ["C3", "D1", "C2"],                     # base coupling caps either side of the zener
    ["R7", "C1", ("R4", 180)],              # divider ground legs, VRAW bypass
    ["R6", "R5", "R3"],                     # divider pin legs, cold source-match resistor
    ["Q3", ("Q2", 180)],                    # followers, collectors facing the centre
    ["D3", "D2"],                           # base-emitter protection
    ["CB3", "CB2"],                         # emitter bypass
    ["R2", ("C6", 180), "R1"],              # emitter resistors, pin-2 RF shunt
    [("RB3", 180), "C7", "RB2"],            # build-out resistors, pin-3 RF shunt
]

# XLR solder-joint zone.  The pin runs ~5 mm along the board from the connector
# edge; the solder pad is 3 mm LONGER than the pin so it sticks out past the
# pin tip -> easier to hand-solder.
XLR_PIN_LEN = 5.0       # internal Neutrik pin length along the board (mm)
XLR_SOLDER_EXTRA = 3.0  # pad extends this far past the pin tip (solder access)
XLR_PAD_LEN = XLR_PIN_LEN + XLR_SOLDER_EXTRA          # 8 mm solder pad
XLR_CLEARANCE_MIN = 5.0  # required pin tip -> nearest component courtyard (mm)
XLR_EDGE_GAP = 0.4      # pad connector-side edge -> board edge (copper clearance)
XLR_Y = round(BOARD_L - XLR_EDGE_GAP - XLR_PAD_LEN / 2.0, 3)   # pad centre


def _entry(e):
    return (e, 0) if isinstance(e, str) else e


def _size(table, ref, rot):
    w, h = table[COMPONENTS[ref][2]]
    return (h, w) if rot % 180 else (w, h)


def _layout():
    """ref -> (x, y, rot) for every SMD part, plus the row centre list."""
    place, ys = {}, []
    y = _Y0
    prev_h = None
    for row in ROWS:
        items = [_entry(e) for e in row]
        h = max(_size(COURTYARD, r, rot)[1] for r, rot in items)
        if prev_h is not None:
            y += (prev_h + h) / 2.0 + _ROW_GAP
        widths = [_size(COURTYARD, r, rot)[0] for r, rot in items]
        gap = (BOARD_W - sum(widths)) / (len(items) + 1)
        if gap < 0:
            raise ValueError("row %s is wider than the board" % (row,))
        x = gap
        for (r, rot), w in zip(items, widths):
            place[r] = (round(x + w / 2.0, 3), round(y, 3), rot)
            x += w + gap
        ys.append(y)
        prev_h = h
    return place, ys, prev_h


_place, _ys, _last_h = _layout()
_last_comp_edge = _ys[-1] + _last_h / 2.0            # bottom of the last courtyard row
_pad_top = BOARD_L - XLR_EDGE_GAP - XLR_PAD_LEN      # component-side end of the XLR pads
XLR_CLEARANCE = round(_pad_top + XLR_SOLDER_EXTRA - _last_comp_edge, 3)
if XLR_CLEARANCE < XLR_CLEARANCE_MIN:
    raise ValueError("components reach within %.2f mm of the XLR pin tips "
                     "(need %.1f): lengthen BOARD_L or tighten the rows"
                     % (XLR_CLEARANCE, XLR_CLEARANCE_MIN))


def placement():
    """ref -> (x_mm, y_mm, rotation_deg), computed from the row table."""
    place = dict(_place)
    place["MIC1"] = (BOARD_W / 2.0, 2.0, 0)
    place["J1"] = (BOARD_W / 2.0, XLR_Y, 0)
    return place


# XLR sandwich mount: the thin board edge slides BETWEEN the Neutrik pins.
# Pins 1,2 solder to the FRONT face, pin 3 to the BACK face, at the 7.62 mm
# cup spacing -- so board thickness (BOARD_T) must be < the pin-1/2 to pin-3 gap.
# The pads are centred on the board width so the board sits on the connector axis.
XLR_PITCH = 7.62
XLR_FACE_PADS = {  # pad -> (dx, dy, side)  relative to footprint origin
    "1": (-XLR_PITCH / 2.0, 0.0, "F"),   # GND, front-left
    "2": (+XLR_PITCH / 2.0, 0.0, "F"),   # Hot, front-right
    "3": (0.0, 0.0, "B"),                # Cold, back-centre
}
XLR_PAD = (2.0, XLR_PAD_LEN)   # XLR face pad size (mm) -- 8 mm long for solder
XLR_KEEPOUT = 0.5       # tracks and vias stay this far from an XLR pad on its layer
XLR_ESCAPE = 3.0        # length of the via-free approach lane above each XLR pad

# Capsule (AOM-5024): 2 through-hole solder points at the top edge.
MIC_PADS = {  # pad -> (dx, dy)
    "1": ( 2.0, 0.0),   # capsule +  (output terminal) -- RIGHT-hand hole, front view
    "2": (-2.0, 0.0),   # capsule -  (case / ground)   -- LEFT-hand hole
}
MIC_DRILL = 0.8
MIC_SIZE  = (2.6, 2.2)  # oval pad (X, Y mm): a wide land, these two are hand-soldered

# Silkscreen legends (x, y in board mm).  Capsule polarity is marked on BOTH
# faces; the XLR pin numbers are marked on the face their pad is on.
REV = "F"
_SILK_POL_DX = MIC_SIZE[0] / 2.0 + 0.8   # glyph centre, clear of the pad edge
SILK_POLARITY = [   # (sign, x, y) -- drawn as line glyphs on F and B silk
    ("+", BOARD_W / 2.0 + MIC_PADS["1"][0] + _SILK_POL_DX, 2.0),
    ("-", BOARD_W / 2.0 + MIC_PADS["2"][0] - _SILK_POL_DX, 2.0),
]
_label_y = round(_pad_top - 0.95, 3)
SILK_TEXT = [       # (text, x, y, side, height_mm, rotation_deg)
    ("1", BOARD_W / 2.0 - XLR_PITCH / 2.0, _label_y, "F", 1.0, 0),
    ("2", BOARD_W / 2.0 + XLR_PITCH / 2.0, _label_y, "F", 1.0, 0),
    ("3", BOARD_W / 2.0 - 2.1, _label_y, "B", 1.0, 0),   # beside the pad's approach lane
    ("P48-PIP " + REV, BOARD_W / 2.0, 5.2, "B", 1.0, 0),
]
