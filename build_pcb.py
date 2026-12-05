"""
Headless PCB builder for the P48 -> 8V PIP adapter.

Runs under KiCad's bundled Python (pcbnew), no GUI required:

    "<KiCad>/bin/python.exe" build_pcb.py

Produces p48_pip_adapter.kicad_pcb from the single source of truth in
netlist.py: standard + custom footprints, real nets, a 4-layer stackup, the
Edge.Cuts outline, a row-based placement with no courtyard overlaps, the
silkscreen legends (capsule polarity, XLR pin numbers, revision) and the
keep-clear rings around the hand-soldered XLR pads.

ASSEMBLY CONSTRAINT: every component sits on the TOP (F.Cu) side.  The SMD
parts are placed on F.Cu and never flipped; the capsule leads are through-hole.
The XLR pins solder to long face pads: pins 1 and 2 on the front, pin 3 on the
back.  Inner copper is ground plane only; the back carries a few routes.
"""
import json
import math
import os
import sys

import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import netlist as NL

HERE = os.path.dirname(os.path.abspath(__file__))
KICAD_FP_ROOT = r"C:\Users\Tomi\AppData\Local\Programs\KiCad\10.0\share\kicad\footprints"
OUT = os.path.join(HERE, "p48_pip_adapter.kicad_pcb")

MM = pcbnew.FromMM
V = pcbnew.VECTOR2I_MM


# --------------------------------------------------------------------------- #
# custom through-hole footprints (XLR solder cups, capsule)                    #
# --------------------------------------------------------------------------- #
def make_tht_footprint(board, name, pad_map, drill, size):
    fp = pcbnew.FOOTPRINT(board)
    fp.SetReference(name)
    fp.SetAttributes(pcbnew.FP_THROUGH_HOLE)
    fp.SetPosition(V(0, 0))
    for num, (dx, dy) in pad_map.items():
        pad = pcbnew.PAD(fp)
        pad.SetNumber(num)
        pad.SetAttribute(pcbnew.PAD_ATTRIB_PTH)
        pad.SetShape(pcbnew.PAD_SHAPE_OVAL)     # a circle when size is square
        pad.SetSize(V(*size))
        pad.SetDrillSize(V(drill, drill))
        pad.SetLayerSet(pad.PTHMask())
        fp.Add(pad)
        # fp anchor is at origin here, so absolute == footprint-relative;
        # fp.SetPosition() later translates the pads with the anchor.
        pad.SetPosition(V(dx, dy))
    return fp


def _smd_lset(front):
    """Copper + mask opening, no paste: the XLR pads are hand-soldered, and
    paste reflowed onto them would leave a bump in the way of the pins."""
    ls = pcbnew.LSET()
    layers = ((pcbnew.F_Cu, pcbnew.F_Mask) if front
              else (pcbnew.B_Cu, pcbnew.B_Mask))
    for lid in layers:
        ls.AddLayer(lid)
    return ls


def make_xlr_footprint(board):
    """XLR sandwich mount: pins 1,2 as FRONT face pads, pin 3 as a BACK face
    pad, so the thin board edge slides between the Neutrik pins."""
    fp = pcbnew.FOOTPRINT(board)
    fp.SetReference("J1")
    fp.SetAttributes(pcbnew.FP_SMD)
    fp.SetPosition(V(0, 0))
    w, h = NL.XLR_PAD
    for num, (dx, dy, side) in NL.XLR_FACE_PADS.items():
        pad = pcbnew.PAD(fp)
        pad.SetNumber(num)
        pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
        pad.SetShape(pcbnew.PAD_SHAPE_ROUNDRECT)
        pad.SetSize(V(w, h))
        pad.SetLayerSet(_smd_lset(side == "F"))
        fp.Add(pad)
        pad.SetPosition(V(dx, dy))
    return fp


def load_std_footprint(board, lib, name):
    fp = pcbnew.FootprintLoad(os.path.join(KICAD_FP_ROOT, lib + ".pretty"), name)
    if fp is None:
        raise RuntimeError("could not load footprint %s:%s" % (lib, name))
    return fp


# --------------------------------------------------------------------------- #
# placement collision check                                                    #
# --------------------------------------------------------------------------- #
def _aabb(table, ref, x, y, rot):
    w, h = table[NL.COMPONENTS[ref][2]]
    if rot % 180 != 0:
        w, h = h, w
    return (x - w / 2.0, y - h / 2.0, x + w / 2.0, y + h / 2.0)


def _overlaps(table, place, margin):
    boxes = {r: _aabb(table, r, *p) for r, p in place.items()}
    bad = []
    refs = list(boxes)
    for i in range(len(refs)):
        for j in range(i + 1, len(refs)):
            ax0, ay0, ax1, ay1 = boxes[refs[i]]
            bx0, by0, bx1, by1 = boxes[refs[j]]
            if (ax0 < bx1 - margin and bx0 < ax1 - margin and
                    ay0 < by1 - margin and by0 < ay1 - margin):
                bad.append((refs[i], refs[j]))
    return boxes, bad


def check_placement(place):
    """Hard-fail on any pad-copper overlap (a real short), on any part outside
    the board, and on any courtyard overlap (the rev F placement has none)."""
    boxes, pad_bad = _overlaps(NL.PAD_EXTENT, place, margin=0.125)
    oob = [r for r, (x0, y0, x1, y1) in boxes.items()
           if x0 < 0 or y0 < 0 or x1 > NL.BOARD_W or y1 > NL.BOARD_L]
    if pad_bad or oob:
        raise SystemExit("PAD OVERLAP %s / OUT-OF-BOARD %s" % (pad_bad, oob))
    _, court_bad = _overlaps(NL.COURTYARD, place, margin=0.0)
    if court_bad:
        raise SystemExit("COURTYARD OVERLAP %s" % (court_bad,))
    return court_bad


# --------------------------------------------------------------------------- #
# build                                                                        #
# --------------------------------------------------------------------------- #
EDGE_KEEPOUT = 0.3      # copper stays >= 0.3 mm from the board edge
EDGE_RULE = 0.25        # DRC copper-to-edge minimum (fab-safe)


def add_edge_keepout(board):
    """Ring of rule areas that forbid tracks/vias within EDGE_KEEPOUT of the
    edge, so Freerouting keeps a fab-safe copper-to-edge margin."""
    W, L, k = NL.BOARD_W, NL.BOARD_L, EDGE_KEEPOUT
    strips = [(0, 0, W, k), (0, L - k, W, L), (0, 0, k, L), (W - k, 0, W, L)]
    ls = pcbnew.LSET()
    for lid in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
        ls.AddLayer(lid)
    for (x0, y0, x1, y1) in strips:
        z = pcbnew.ZONE(board)
        z.SetIsRuleArea(True)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowVias(True)
        z.SetDoNotAllowZoneFills(True)
        z.SetLayerSet(ls)
        op = z.Outline()
        op.NewOutline()
        for (x, y) in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]:
            op.Append(V(x, y))
        board.Add(z)


# --------------------------------------------------------------------------- #
# XLR pad keep-clear rings                                                     #
# The XLR pins are hand-soldered onto 2 x 8 mm face pads with a generous       #
# fillet.  A C-shaped rule area around each pad keeps every track and via      #
# XLR_KEEPOUT away from the pad copper on the pad's own layer, so a fat joint  #
# cannot bridge onto a neighbouring net.  The opening faces the components and #
# is just wide enough for the pad's own escape track.  Ground pour is still    #
# allowed inside the ring (it keeps the normal zone clearance to the pad).     #
# --------------------------------------------------------------------------- #
XLR_ESCAPE_HALF = 0.5       # half-width of the escape opening in each ring


def xlr_pad_boxes(place):
    """pad number -> (x0, y0, x1, y1, side) in board mm."""
    jx, jy, _ = place["J1"]
    w, h = NL.XLR_PAD
    out = {}
    for num, (dx, dy, side) in NL.XLR_FACE_PADS.items():
        cx, cy = jx + dx, jy + dy
        out[num] = (cx - w / 2.0, cy - h / 2.0, cx + w / 2.0, cy + h / 2.0, side)
    return out


def _rule_strip(board, layer, x0, y0, x1, y1):
    if x1 - x0 < 1e-6 or y1 - y0 < 1e-6:
        return
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowZoneFills(False)
    ls = pcbnew.LSET()
    ls.AddLayer(layer)
    z.SetLayerSet(ls)
    op = z.Outline()
    op.NewOutline()
    for (x, y) in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]:
        op.Append(V(x, y))
    board.Add(z)


def add_xlr_keepouts(board, place):
    """Strips of rule area around each XLR pad on the pad's own layer.  Pads 2
    and 3 get a full ring with a narrow opening at the component end for their
    own escape track.  The pin-1 (GND) pad is left open on its inner side, where
    it is tied to the GND fence vias instead."""
    k, e = NL.XLR_KEEPOUT, XLR_ESCAPE_HALF
    for num, (x0, y0, x1, y1, side) in xlr_pad_boxes(place).items():
        layer = pcbnew.F_Cu if side == "F" else pcbnew.B_Cu
        xc = (x0 + x1) / 2.0
        L, R, T = max(x0 - k, 0.0), min(x1 + k, NL.BOARD_W), y0 - k
        B = min(y1 + k, NL.BOARD_L)
        _rule_strip(board, layer, L, T, xc - e, y0)          # top, left of the opening
        _rule_strip(board, layer, xc + e, T, R, y0)          # top, right of the opening
        _rule_strip(board, layer, L, y0, x0, y1)             # left side
        if num != "1":
            _rule_strip(board, layer, x1, y0, R, y1)         # right side
        _rule_strip(board, layer, L, y1, R, B)               # connector end


def xlr_fence_sites(place):
    """GND via columns in the two channels between the XLR pads.  They tie the
    pin-1 pad straight into the inner planes and screen the hot and cold pads
    from each other; each via sits just outside the neighbouring keep-clear
    rings."""
    boxes = xlr_pad_boxes(place)
    x_left = (boxes["1"][2] + boxes["3"][0]) / 2.0
    x_right = (boxes["3"][2] + boxes["2"][0]) / 2.0
    y0, y1 = boxes["1"][1] + 0.6, NL.BOARD_L - 1.0
    sites, y = [], y0
    while y <= y1 + 1e-9:
        sites += [(round(x_left, 3), round(y, 3)), (round(x_right, 3), round(y, 3))]
        y += 1.5
    return sites


def add_pin1_ties(board, net, place):
    """Short F.Cu tracks from the pin-1 (GND) pad to each via of the adjacent
    fence column, so the cable shield reaches the inner planes through copper
    that does not depend on how the pour happens to fill."""
    x0, y0, x1, y1, _side = xlr_pad_boxes(place)["1"]
    x_left = (x1 + xlr_pad_boxes(place)["3"][0]) / 2.0
    n = 0
    for (vx, vy) in xlr_fence_sites(place):
        if abs(vx - x_left) > 1e-3:
            continue
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(V(x1 - 0.5, vy))
        t.SetEnd(V(vx, vy))
        t.SetWidth(MM(0.3))
        t.SetLayer(pcbnew.F_Cu)
        t.SetNet(net)
        board.Add(t)
        n += 1
    return n


# --------------------------------------------------------------------------- #
# silkscreen legends                                                           #
# Capsule polarity is drawn as line glyphs on BOTH faces (the leads can be     #
# soldered from either side); XLR pin numbers sit on the face their pad is on. #
# --------------------------------------------------------------------------- #
SILK_LINE = 0.2


def _silk_seg(board, layer, a, b):
    seg = pcbnew.PCB_SHAPE(board)
    seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
    seg.SetStart(V(*a))
    seg.SetEnd(V(*b))
    seg.SetLayer(layer)
    seg.SetWidth(MM(SILK_LINE))
    board.Add(seg)


def legend_boxes():
    """Axis-aligned boxes (x0, y0, x1, y1) that pre-placed GND vias must avoid:
    every silkscreen legend, and the approach lane above each XLR pad through
    which that pad's own track has to arrive."""
    boxes = []
    for (x0, y0, x1, _y1, _side) in xlr_pad_boxes(NL.placement()).values():
        boxes.append((x0 - 0.2, y0 - NL.XLR_ESCAPE, x1 + 0.2, y0))
    for _sign, x, y in NL.SILK_POLARITY:
        boxes.append((x - 0.8, y - 0.8, x + 0.8, y + 0.8))
    for text, x, y, _side, height, rot in NL.SILK_TEXT:
        w, h = len(text) * height * 0.95 + 0.4, height + 0.5
        if rot % 180:
            w, h = h, w
        boxes.append((x - w / 2.0, y - h / 2.0, x + w / 2.0, y + h / 2.0))
    return boxes


def add_silkscreen(board):
    arm = 0.55
    for sign, x, y in NL.SILK_POLARITY:
        for layer in (pcbnew.F_SilkS, pcbnew.B_SilkS):
            _silk_seg(board, layer, (x - arm, y), (x + arm, y))
            if sign == "+":
                _silk_seg(board, layer, (x, y - arm), (x, y + arm))
    for text, x, y, side, height, rot in NL.SILK_TEXT:
        t = pcbnew.PCB_TEXT(board)
        t.SetText(text)
        t.SetLayer(pcbnew.F_SilkS if side == "F" else pcbnew.B_SilkS)
        t.SetTextSize(pcbnew.VECTOR2I(MM(height), MM(height)))
        t.SetTextThickness(MM(0.15))
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
        t.SetVertJustify(pcbnew.GR_TEXT_V_ALIGN_CENTER)
        t.SetPosition(V(x, y))
        t.SetTextAngleDegrees(rot)
        if side == "B":
            t.SetMirrored(True)
        board.Add(t)


# --------------------------------------------------------------------------- #
# ground planes + stitching (issue #1: a real 4-layer shield, not empty inner  #
# copper).  In1.Cu + In2.Cu become solid GND reference planes; F.Cu + B.Cu are #
# flooded with GND after routing.  All four are tied together (and to the XLR   #
# pin-1 ground) by a grid of through vias so the µV front-end sits inside an    #
# on-board Faraday cage that backs up the grounded zinc shell.                  #
# --------------------------------------------------------------------------- #
def add_ground_zone(board, net, layer, remove_islands=True):
    """A board-filling GND copper zone on one layer.  The edge-keepout rule
    areas hold it EDGE_KEEPOUT off the board edge; a solid pad connection (no
    thermal spokes) keeps the plane low-impedance and sidesteps starved-thermal
    DRC.  Isolated islands are dropped so no floating copper is left behind."""
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(net)
    z.SetAssignedPriority(0)
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    z.SetMinThickness(MM(0.13))
    if remove_islands and hasattr(z, "SetIslandRemovalMode"):
        z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    op = z.Outline()
    op.NewOutline()
    for (x, y) in [(0, 0), (NL.BOARD_W, 0), (NL.BOARD_W, NL.BOARD_L), (0, NL.BOARD_L)]:
        op.Append(V(x, y))
    board.Add(z)
    return z


def fill_all_zones(board):
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())


def ground_via_sites(place):
    """Clear GND stitching-via locations: a grid filtered against the real
    pad-copper extents (+ clearance) and the edge keepout, so a via never
    touches a pad.  The dense two-column placement leaves the board's centre
    corridor open, so the stitch grid lands there, tying the planes together."""
    half = 0.3 + EDGE_RULE / 2.0        # 0.6 mm via radius + a clearance margin
    W, L = NL.BOARD_W, NL.BOARD_L
    obstacles = [_aabb(NL.PAD_EXTENT, r, *p) for r, p in place.items()] + legend_boxes()
    sites = []
    y = 3.5
    while y <= L - 3.5 + 1e-9:
        x = 1.0
        while x <= W - 1.0 + 1e-9:
            inside = (EDGE_KEEPOUT + half <= x <= W - EDGE_KEEPOUT - half and
                      EDGE_KEEPOUT + half <= y <= L - EDGE_KEEPOUT - half)
            vx0, vy0, vx1, vy1 = x - half, y - half, x + half, y + half
            clear = inside and all(
                not (vx0 < bx1 and bx0 < vx1 and vy0 < by1 and by0 < vy1)
                for (bx0, by0, bx1, by1) in obstacles)
            if clear:
                sites.append((round(x, 3), round(y, 3)))
            x += 0.8
        y += 2.0
    return sites


def _add_via(board, net, x, y):
    v = pcbnew.PCB_VIA(board)
    v.SetPosition(V(x, y))
    v.SetWidth(MM(0.6))
    v.SetDrill(MM(0.3))
    v.SetViaType(pcbnew.VIATYPE_THROUGH)
    v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
    v.SetNet(net)
    board.Add(v)


def add_stitching_vias(board, net, place):
    n = 0
    for (x, y) in ground_via_sites(place) + xlr_fence_sites(place):
        _add_via(board, net, x, y)
        n += 1
    return n


def _via_positions_mm(board):
    return [(pcbnew.ToMM(v.GetPosition().x), pcbnew.ToMM(v.GetPosition().y))
            for v in board.GetTracks() if isinstance(v, pcbnew.PCB_VIA)]


FANOUT_TRACK = 0.25      # stub track width (mm)
FANOUT_MARGIN = 0.20     # copper-to-copper margin kept from other pads (mm)


def _pad_rects(fps):
    """(ref, pad, x0, y0, x1, y1) in mm for every pad on the board."""
    out = []
    for ref, fp in fps.items():
        for p in fp.Pads():
            bb = p.GetBoundingBox()
            out.append((ref, p, pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop()),
                        pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())))
    return out


def _dist_point_rect(x, y, x0, y0, x1, y1):
    dx = max(x0 - x, 0.0, x - x1)
    dy = max(y0 - y, 0.0, y - y1)
    return math.hypot(dx, dy)


def _segment_clear(ax, ay, bx, by, rects, margin):
    n = max(2, int(math.hypot(bx - ax, by - ay) / 0.05) + 1)
    for i in range(n + 1):
        t = i / float(n)
        x, y = ax + (bx - ax) * t, ay + (by - ay) * t
        if any(_dist_point_rect(x, y, *r) < margin for r in rects):
            return False
    return True


def add_gnd_pad_fanout(board, net, fps, place):
    """Tie EVERY GND SMD pad to the In1/In2 planes with its own via and a short
    stub track.  GND connectivity then never depends on the outer pours being
    one contiguous piece (they are not, once signals are routed), and
    Freerouting has no GND left to route.

    For each pad the nearest usable spot is chosen: an existing GND via within
    reach, else a new via on a ring search.  A spot is usable only if the via
    and the straight stub both clear every non-GND pad, the board edge, the
    XLR keep-clear zone and the silkscreen legends."""
    half = 0.3
    W, L = NL.BOARD_W, NL.BOARD_L
    rects = _pad_rects(fps)
    foreign = [(x0, y0, x1, y1) for (_r, p, x0, y0, x1, y1) in rects
               if p.GetNetname() != "GND"]
    allpads = [(x0, y0, x1, y1) for (_r, _p, x0, y0, x1, y1) in rects]
    legends = legend_boxes()
    xlr_top = min(b[1] for b in xlr_pad_boxes(place).values()) - NL.XLR_KEEPOUT
    vias = _via_positions_mm(board)
    stub_margin = FANOUT_TRACK / 2.0 + FANOUT_MARGIN
    placed = reused = 0
    failed = []

    def spot_ok(x, y, new):
        if not (EDGE_KEEPOUT + half + EDGE_RULE <= x <= W - EDGE_KEEPOUT - half - EDGE_RULE and
                EDGE_KEEPOUT + half + EDGE_RULE <= y <= xlr_top - half):
            return False
        if any(lx0 <= x <= lx1 and ly0 <= y <= ly1 for (lx0, ly0, lx1, ly1) in legends):
            return False
        if new:
            if any(_dist_point_rect(x, y, *r) < half + FANOUT_MARGIN for r in allpads):
                return False
            if any(math.hypot(x - ex, y - ey) < 0.75 for ex, ey in vias):
                return False
        return True

    for ref, padnum in NL.NETS["GND"]:
        if ref in ("J1", "MIC1"):
            continue
        fp = fps.get(ref)
        pad = fp.FindPadByNumber(padnum) if fp else None
        if pad is None:
            raise SystemExit("GND pad %s.%s not found" % (ref, padnum))
        px, py = pcbnew.ToMM(pad.GetPosition().x), pcbnew.ToMM(pad.GetPosition().y)
        choice = None
        # 1. reuse an existing GND via if a clear straight stub reaches it
        for ex, ey in sorted(vias, key=lambda v: math.hypot(v[0] - px, v[1] - py)):
            d = math.hypot(ex - px, ey - py)
            if d > 1.6:
                break
            if spot_ok(ex, ey, False) and _segment_clear(px, py, ex, ey, foreign, stub_margin):
                choice = (ex, ey, False)
                break
        # 2. otherwise drop a new via at the nearest usable spot
        if choice is None:
            for rad in (0.75, 0.9, 1.05, 1.2, 1.4, 1.6, 1.8, 2.1):
                for k in range(24):
                    ang = k * math.pi / 12.0
                    x, y = px + rad * math.cos(ang), py + rad * math.sin(ang)
                    if spot_ok(x, y, True) and _segment_clear(px, py, x, y, foreign, stub_margin):
                        choice = (round(x, 3), round(y, 3), True)
                        break
                if choice:
                    break
        if choice is None:
            failed.append("%s.%s" % (ref, padnum))
            continue
        vx, vy, new = choice
        if new:
            _add_via(board, net, vx, vy)
            vias.append((vx, vy))
            placed += 1
        else:
            reused += 1
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(V(px, py))
        t.SetEnd(V(vx, vy))
        t.SetWidth(MM(FANOUT_TRACK))
        t.SetLayer(pcbnew.F_Cu)
        t.SetNet(net)
        board.Add(t)
    if failed:
        raise SystemExit("no GND fan-out spot for %s" % failed)
    return placed, reused


# KiCad 10 default DRC severities.  The rev F placement has no courtyard
# overlaps, so courtyards_overlap is enforced as an error alongside the copper
# rules (shorting_items, clearance, track_width, copper_edge_clearance,
# unconnected_items ...).
# A COMPLETE map is written so kicad-cli never repopulates it with defaults.
_SEVERITIES = {
    "annular_width": "error", "clearance": "error", "connection_width": "warning",
    "copper_edge_clearance": "error", "copper_sliver": "warning",
    "courtyards_overlap": "error", "creepage": "error",
    "diff_pair_gap_out_of_range": "error",
    "diff_pair_uncoupled_length_too_long": "error", "drill_out_of_range": "error",
    "duplicate_footprints": "warning", "extra_footprint": "warning",
    "footprint": "error", "footprint_filters_mismatch": "ignore",
    "footprint_symbol_field_mismatch": "warning",
    "footprint_symbol_mismatch": "warning", "footprint_type_mismatch": "ignore",
    "hole_clearance": "error", "hole_to_hole": "warning",
    "holes_co_located": "warning", "invalid_outline": "error",
    "isolated_copper": "warning", "item_on_disabled_layer": "error",
    "items_not_allowed": "error", "length_out_of_range": "error",
    "lib_footprint_issues": "warning", "lib_footprint_mismatch": "warning",
    "malformed_courtyard": "error", "microvia_drill_out_of_range": "error",
    "mirrored_text_on_front_layer": "warning", "missing_courtyard": "ignore",
    "missing_footprint": "warning", "missing_tuning_profile": "warning",
    "net_conflict": "warning", "nonmirrored_text_on_back_layer": "warning",
    "npth_inside_courtyard": "error", "padstack": "warning",
    "pth_inside_courtyard": "error", "shorting_items": "error",
    "silk_edge_clearance": "warning", "silk_over_copper": "warning",
    "silk_overlap": "warning", "skew_out_of_range": "error",
    "solder_mask_bridge": "error", "starved_thermal": "error",
    "text_height": "warning", "text_on_edge_cuts": "error",
    "text_thickness": "warning", "through_hole_pad_without_hole": "error",
    "too_many_vias": "error", "track_angle": "error",
    "track_dangling": "warning", "track_not_centered_on_via": "ignore",
    "track_on_post_machined_layer": "error", "track_segment_length": "error",
    "track_width": "error", "tracks_crossing": "error",
    "tuning_profile_track_geometries": "ignore", "unconnected_items": "error",
    "unresolved_variable": "error", "via_dangling": "warning",
    "zones_intersect": "error",
}


def patch_project_severities():
    pro = os.path.join(HERE, "p48_pip_adapter.kicad_pro")
    try:
        with open(pro, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        return
    ds = cfg.setdefault("board", {}).setdefault("design_settings", {})
    ds["rule_severities"] = dict(_SEVERITIES)
    with open(pro, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


# Issue #7: a real "Power" netclass (0.25 mm track) for the supply nets, so the
# documented feature exists in the artifact.  KiCad 10 stores netclasses in the
# PROJECT file, and route.py reloads the board (LoadBoard reads the project), so
# the class must be persisted here to survive into the Specctra DSN export.
POWER_TRACK_MM = 0.25


def patch_project_netclass():
    pro = os.path.join(HERE, "p48_pip_adapter.kicad_pro")
    try:
        with open(pro, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        return
    ns = cfg.setdefault("net_settings", {})
    classes = [c for c in ns.get("classes", []) if c.get("name") != "Power"]
    default = next((c for c in classes if c.get("name") == "Default"), {})
    power = dict(default)                       # inherit via/clearance defaults
    power.update({"name": "Power", "track_width": POWER_TRACK_MM,
                  "clearance": 0.125, "priority": 0})
    classes.append(power)
    ns["classes"] = classes
    ns["netclass_patterns"] = [{"netclass": "Power", "pattern": n}
                               for n in NL.POWER_NETS]
    with open(pro, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def main():
    place = NL.placement()
    court_overlaps = check_placement(place)

    board = pcbnew.NewBoard(OUT)
    board.SetCopperLayerCount(4)

    # design rules (used by the Specctra DSN export -> Freerouting)
    bds = board.GetDesignSettings()
    bds.m_TrackMinWidth = MM(0.13)
    bds.m_CopperEdgeClearance = MM(EDGE_RULE)
    for setter in ("SetBoardThickness",):          # thin board (0.8 mm)
        if hasattr(bds, setter):
            getattr(bds, setter)(MM(NL.BOARD_T))
    ns = bds.m_NetSettings
    dnc = ns.GetDefaultNetclass()
    dnc.SetTrackWidth(MM(0.15))     # 0.15 mm handles >0.3 A; ample for ~3 mA
    dnc.SetClearance(MM(0.125))     # >= JLCPCB/PCBWay standard 4-layer min
    dnc.SetViaDiameter(MM(0.6))
    dnc.SetViaDrill(MM(0.3))

    # nets
    nets = {}
    for name in NL.NETS:
        n = pcbnew.NETINFO_ITEM(board, name)
        board.Add(n)
        nets[name] = n

    # footprints
    fps = {}
    for ref, (value, _sym, (lib, fpname)) in NL.COMPONENTS.items():
        if lib == "custom" and fpname == "XLR_SolderCup":
            fp = make_xlr_footprint(board)
        elif lib == "custom" and fpname == "MIC_2pad":
            fp = make_tht_footprint(board, ref, NL.MIC_PADS, NL.MIC_DRILL, NL.MIC_SIZE)
        else:
            fp = load_std_footprint(board, lib, fpname)
            board.Add(fp)
        fp.SetReference(ref)
        fp.SetValue(value)
        # Reference designators and values would be illegible on an 11 mm
        # board, so they are hidden (assembly uses the BOM and placement
        # files); the functional legends are added by add_silkscreen().
        fp.Reference().SetVisible(False)
        fp.Value().SetVisible(False)
        x, y, rot = place[ref]
        fp.SetPosition(V(x, y))
        fp.SetOrientationDegrees(rot)
        # keep everything on the top side (single-sided assembly)
        if fp.IsFlipped():
            fp.Flip(fp.GetPosition(), False)
        fps[ref] = fp
        if lib == "custom":
            board.Add(fp)

    # assign pads to nets
    for netname, conns in NL.NETS.items():
        for ref, pad_num in conns:
            pad = fps[ref].FindPadByNumber(pad_num)
            if pad is None:
                raise SystemExit("no pad %s on %s" % (pad_num, ref))
            pad.SetNet(nets[netname])

    # board outline (Edge.Cuts)
    edge = board.GetLayerID("Edge.Cuts")
    W, L = NL.BOARD_W, NL.BOARD_L
    for (x1, y1, x2, y2) in [(0, 0, W, 0), (W, 0, W, L), (W, L, 0, L), (0, L, 0, 0)]:
        seg = pcbnew.PCB_SHAPE(board)
        seg.SetShape(pcbnew.SHAPE_T_SEGMENT)
        seg.SetStart(V(x1, y1))
        seg.SetEnd(V(x2, y2))
        seg.SetLayer(edge)
        seg.SetWidth(MM(0.1))
        board.Add(seg)

    add_edge_keepout(board)
    add_xlr_keepouts(board, place)
    add_silkscreen(board)

    # issue #1: solid inner GND reference planes + a through-via stitch grid.
    # F.Cu/B.Cu are flooded with GND after routing (route.add_outer_pours);
    # here we lay the inner planes and the stitching so Freerouting routes
    # around fixed GND vias and the planes are never left floating.
    gnd = nets["GND"]
    add_ground_zone(board, gnd, pcbnew.In1_Cu)
    add_ground_zone(board, gnd, pcbnew.In2_Cu)
    n_stitch = add_stitching_vias(board, gnd, place)
    n_ties = add_pin1_ties(board, gnd, place)
    n_fanout, n_reused = add_gnd_pad_fanout(board, gnd, fps, place)
    fill_all_zones(board)

    board.BuildListOfNets()
    board.Save(OUT)
    patch_project_severities()
    patch_project_netclass()

    # report
    print("Saved:", OUT)
    print("Copper layers:", board.GetCopperLayerCount())
    print("Footprints:", len(fps), "| all on top:",
          not any(fp.IsFlipped() for fp in fps.values()))
    print("Nets:", len(NL.NETS), "->", sorted(NL.NETS))
    print("GND planes: In1.Cu + In2.Cu (solid) | stitch vias:", n_stitch,
          "| pad fan-out: %d new vias, %d reused, all with stub tracks" % (n_fanout, n_reused),
          "| pin-1 ties:", n_ties)
    print("Placement check: PASS (no pad or courtyard overlaps) | XLR pin-tip "
          "clearance: %.2f mm" % NL.XLR_CLEARANCE)


if __name__ == "__main__":
    main()
