# P48 → 8 V PIP adapter: design notes

Engineering and provenance notes for the miniature phantom-power to plug-in-
power adapter generated from [`netlist.py`](netlist.py). See
[README.md](README.md) for the user-facing overview (architecture, BOM,
manufacturing, fit test). This file records **where the numbers came from** and
why the circuit and layout are shaped the way they are.

> **Status (rev F):** `netlist.py`, the board, the fab and assembly packages, the
> simulation harness and the schematic figure all describe the rev F design.
> It is verified by simulation and design-rule check only. No rev F board has
> been built or measured.

## Netlist

The design is **schematic-free**: `netlist.py` is the single source of truth.
The board (`build_pcb.py`) and the SPICE deck (`sim/gen_deck.py`) are generated
from it, and the schematic figure (`scripts/gen_schematic.py`) checks every
value it prints against it.

| Net | Connections (ref.pad) | Function |
| :-- | :-- | :-- |
| **GND** | J1.1, MIC1.2, D1.A, D4.1, C1.2, C4.2, C5.2, C6.2, C7.2, R4.2, R7.2, R5.2 | XLR pin 1 / 0 V (solid In1/In2 planes) |
| **P2** | J1.2, RB2.1, C6.1 | XLR pin 2 (hot) |
| **P3** | J1.3, RB3.1, C7.1 | XLR pin 3 (cold) |
| **T2** | RB2.2, R1.1, CB2.1, R3.1 | hot leg, pin side behind the build-out resistor |
| **T3** | RB3.2, R2.1, CB3.1, R6.1 | cold leg, pin side behind the build-out resistor |
| **Q2E** | R1.2, CB2.2, Q2.E, D2.K | hot follower emitter |
| **Q3E** | R2.2, CB3.2, Q3.E, D3.K | cold follower emitter |
| **Q2B** | R3.2, R4.1, C2.2, Q2.B, D2.A | hot follower base (bias + capsule signal) |
| **Q3B** | R6.2, R7.1, C3.1, Q3.B, D3.A | cold follower base (bias, AC-grounded) |
| **N3** | C3.2, R5.1 | cold base AC-ground mid-node |
| **MICOUT** | MIC1.1, R10.2, C2.1, C5.1, D4.3 | capsule output node |
| **VPIP** | R9.2, C4.1, R10.1, D4.2 | filtered capsule rail, about 7.5 V |
| **VRAW** | Q2.C, Q3.C, D1.K, C1.1, R9.1 | both collectors, clamped to 8.2 V |

Pad roles: SOT-23 transistor pad 1 = B, 2 = E, 3 = C; BAV99 pad 1 = anode,
2 = cathode, 3 = common; SOD-323 pad 1 = K (cathode), 2 = A (anode); R/C pads
1, 2.

## Circuit derivation

### Output legs

Each XLR pin sees the preamp's 6.8 kΩ feed resistor from 48 V. On the board the
pin goes through a 47 Ω build-out resistor (RB2/RB3) to a node T. From T:

- R1/R2 (330 Ω) in parallel with CB2/CB3 (100 µF) go to the emitter of a PNP
  follower (BC857C).
- R3/R6 (47 k) go to the base, and R4/R7 (680 k) from the base to ground.
- The collector goes to VRAW.

The divider puts the base a fixed *fraction* below T: `V(T) × 47/727`. The
transistor conducts until the emitter resistor drops the rest, so

```
I ≈ (V(T) × 47/727 − Vbe − Ib × 44 k) / 330 Ω   ≈   (V(T) − 11 V) / 5.1 k
```

Solved against the 6.8 k feed from 48 V this gives about 28 V on the pin and
2.9 mA per pin, 5.9 mA in total. The same load line gives 1.9 mA per pin on IEC
P24 (24 V through 1.2 kΩ) and 1.1 mA on 24 V through 6.8 kΩ, so the stage
scales down instead of saturating. Below about 13 V on the pin there is not
enough current left for the capsule, which is why 12 V phantom is not supported.

Why bias from the pin rather than from the capsule rail (as rev E did): with
the base near ground the emitter sits at a few volts and a large resistor has
to drop the remaining ~22 V. Bypassing that resistor then needs a large
capacitor rated and biased at 22 V, and ceramic capacitors of that kind lose
most of their capacitance under bias. Referencing the base to the pin moves the
voltage drop into the transistor. The emitter resistor and its bypass capacitor
see about 1 V, where a plain 6.3 V 100 µF part keeps its value.

Consequences that were checked:

- **Dissipation.** Each follower drops about 19 V at 2.9 mA: 54 mW in a SOT-23.
- **Voltage rating.** Vce is 19 V at 48 V and 21 V at 52 V. During a cold start
  the followers conduct from the first instant and hold the pins low while the
  bypass capacitors charge, so the pins ramp up to 28 V over about a second and
  never see the open-circuit 48 V. BC857C is rated 45 V.
- **Gain group.** The divider's 44 kΩ source resistance times the base current
  is part of the bias. With hFE 420 to 800 it shifts the pin current by about
  ±2 %. A lower-gain part would shift it much more and would also unbalance the
  legs, so the C group is required.
- **Temperature.** Vbe moves the current from 2.7 mA at −30 °C to 3.1 mA at
  +70 °C.

### Output impedance and balance

Looking into a pin: `47 Ω + re × (1 + Zs/47 k) + (Zs ∥ 47 k)/hFE`, where `re` is
about 9 Ω and `Zs` is whatever drives the base. For the hot leg `Zs` is the
capsule's output impedance (R10 in parallel with the capsule FET, about 5.5 kΩ).
The cold leg's base is AC-grounded through C3 and **R5 = 5.6 kΩ**, which stands
in for the capsule, so the two legs come out the same: about 67 Ω each.

Because the base divider hangs from the output node, at low frequencies (where
C2/C3 stop holding the base) the leg impedance rises and the bypass capacitors'
tolerance starts to matter. That is what limits hum rejection at 50 Hz, and it
is why C2/C3 are 1 µF rather than something smaller and why 220 µF for CB2/CB3
is listed as an upgrade.

Common-mode rejection, from `sim/tolerance.py` (every part moved within its
tolerance, 200 runs): median about 62 dB at 50 Hz and 72 dB at 1 kHz, worst
case about 52 dB at 50 Hz and 62 dB at 1 kHz.

### Capsule supply

Both collectors feed VRAW. D1 clamps it to 8.2 V while carrying about 5 mA,
which is the current the zener is specified at and a quieter operating point
than a fraction of a milliamp near its knee. C1 (100 nF) gives the collectors a
local high-frequency ground. R9 (2.2 k) and C4 (47 µF, about 20 µF under its
7 V bias) low-pass VRAW into VPIP with a corner of a few hertz. R10 (6.8 k)
loads the capsule from VPIP.

Taking the supply from the collectors, instead of tapping one pin as rev E did,
keeps the DC and AC loading of pins 2 and 3 identical and costs no current
beyond what the followers already draw.

VRAW carries the hot leg's audio current into the zener's dynamic resistance,
so it has a few millivolts of signal on it at full level. The R9/C4 filter
keeps that out of the capsule (about −50 dB at 1 kHz).

### Protection

- **D2/D3 (1N4148WS, base to emitter).** C2/C3 hold about 21 V. When phantom is
  removed quickly the pin and emitter fall but the base is held up, which would
  reverse-bias the base-emitter junction by 20 V or more (the rating is 5 V).
  The diodes give the capacitors a discharge path and hold the reverse voltage
  below 0.7 V.
- **D4 (BAV99, capsule node to GND and to VPIP).** The same discharge would pull
  the capsule node below ground through the capsule's own FET. D4 takes that
  current instead, and also limits the node on the positive side.
- A pin shorted to ground while powered discharges C2 through D2, D4 and RB2:
  about 0.5 A peak for a few tens of microseconds, within the diodes' surge
  ratings.

### RF

C6/C7 (470 pF C0G) from each pin to ground shunt RF arriving on the cable, in
front of the 47 Ω build-out resistors. C5 (22 pF C0G) at the capsule node does
the same for the capsule leads and also damps the hot follower's input, which
otherwise overshoots by about 20 % on very fast edges if the capsule has no
internal capacitance. The AOM-5024L-HD-R has 43 pF built in, so with this
capsule C5 is belt and braces.

### Polarity

The adapter is non-inverting from the capsule terminal to pin 2. The capsule's
internal FET is a common-source stage, so the simulation (which drives the FET
gate) reports the output as inverted relative to the gate. Whether the finished
microphone has positive polarity (positive pressure gives positive voltage on
pin 2) depends on the capsule's construction and needs a bench comparison
against a known microphone. If it comes out inverted, swap the two base
networks: connect C2 to Q3B and C3 + R5 to Q2B, so pin 3 becomes the driven leg.

## Board geometry

```
BOARD_W = 11.1 mm     fixed by the NC3MXX chuck bore
BOARD_T = 0.8 mm      the edge must slip between the XLR pins
BOARD_L = 35.325 mm   unchanged from rev E
```

**Nothing is placed by absolute-coordinate patching.** `netlist.py` lists the
parts in ten rows from the capsule end to the XLR end. Each row is spread across
the board with equal gaps between courtyards, and rows are stacked courtyard to
courtyard, so no two courtyards overlap.

- **Mirror-image legs.** The hot leg occupies the right-hand column and the cold
  leg the left, part for part, with the shared supply parts in the centre. The
  hot leg is on the right because XLR pin 2 is the right-hand front pad, so the
  capsule + pad, Q2 and pin 2 line up and no signal crosses the board.
- **Ground pads face the gaps.** Parts are turned so that each ground pad faces
  a gap between columns, where its plane via fits.
- **XLR zone.** The solder pads are 8 mm long (5 mm of pin plus 3 mm past the
  tip for solder access) and centred on the board. The last component courtyard
  ends 5.3 mm short of the pin tips. `netlist.py` refuses to build if that falls
  below 5 mm.

## Stackup and design rules

- 4 layers: F.Cu (signal + parts + GND pour), **In1.Cu + In2.Cu (both solid GND
  planes)**, B.Cu (GND pour, a few short links, the XLR pin-3 pad).
- Signal routing is confined to the outer layers (the DSN relabels In1/In2 as
  plane layers) so the planes stay unbroken. In the routed board only about
  8 mm of track is on the back.
- **Every ground pad has its own via and a stub track** to it. Ground
  connectivity does not depend on the outer pours, which are cut into islands
  by the routing.
- **XLR keep-clear.** Strips of rule area keep all tracks and vias 0.5 mm away
  from each XLR pad on its own layer, with a 1 mm opening at the component end
  for the pad's own track. The pin-1 pad is instead tied by five short tracks to
  a column of ground vias beside it, and a second column sits between the pin-3
  and pin-2 pads.
- Track 0.15 mm (0.25 mm on the Power netclass: P2, P3, T2, T3, Q2E, Q3E, VRAW,
  VPIP), clearance 0.125 mm, vias 0.6 mm / 0.3 mm drill, tented.
- Copper-to-edge ≥ 0.25 mm (an edge keepout enforces a fab-safe margin).

All within JLCPCB / PCBWay standard 4-layer capability. Surface finish: ENIG
(selected on the order form), so the exposed part of the hand-soldered pads
does not tarnish.

## Custom footprints

Two footprints are built inline by `build_pcb.py` rather than pulled from a
library:

- **`XLR_SolderCup`**: three face pads at the NC3MXX cup spacing. Pins 1 and 2
  sit on the front face (x = 1.74, 9.36 mm), pin 3 on the back face
  (x = 5.55 mm, centred). Each pad is 2 × 8 mm. This is the "sandwich" mount:
  the board edge goes between the pins, so `BOARD_T` (0.8 mm) must be less than
  the pin-1/2 to pin-3 gap.
- **`MIC_2pad`**: two through-hole solder points at the top edge for the
  capsule leads (0.8 mm drill, 2.6 × 2.2 mm oval pad, sized for hand
  soldering). Pad 1 (capsule +) is the right-hand
  hole seen from the component side.

## Known limits and open items

- **Not built.** Everything here is simulation and rule checking.
- **Zener noise is not simulated.** SPICE has no model for avalanche noise. The
  filter shape is known (about −31 dB at 100 Hz and −51 dB at 1 kHz from the
  zener to the output); the noise level of a given zener is not.
- **Representative transistor model.** `sim/models/bjt_bc857c.lib` is a typical
  parameter set, not a vendor file. The results that matter are set by the
  resistors and were checked at both ends of the gain range.
- **Capsule stand-in.** The simulation uses a small JFET in place of the
  capsule. Absolute gain, capsule current and polarity are bench items.
- **Hum rejection depends on CB2/CB3 matching.** Two capacitors from the same
  reel will usually match far better than the 20 % tolerance used for the worst
  case.
- **12 V phantom is not supported**, and on 24 V through 6.8 kΩ feeds the
  maximum undistorted level is a few dB lower than at 48 V.
- **Freerouting determinism.** Re-running `route.py` regenerates a pristine
  board and re-routes from scratch, and the result can differ in detail. The
  routed board committed here is what the fab package and previews are built
  from.

## Verification status

- **DRC:** 0 violations at every severity, 0 unconnected pads, 0 footprint
  errors (`kicad-cli pcb drc --severity-all`). Courtyard overlap is an error,
  not a warning.
- **Board against netlist:** all 60 pads carry the net `netlist.py` assigns, and
  every part value matches.
- **Simulation:** `sim/run.ps1`, 37 assertions, all passing. The harness was
  checked to fail when the design is broken (R5 changed, clamp diodes removed).
- **No separate ERC:** the design is schematic-free, so there is no schematic to
  check against the board.
