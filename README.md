# P48 → 8 V PIP adapter (fits inside an XLR connector)

An ultra-compact **phantom-power (24-48 V) to 8 V plug-in-power (PIP)** adapter
board for high-sensitivity electret condenser capsules such as the PUI Audio
**AOM-5024**. The whole circuit lives on a **11.1 × 35.3 × 0.8 mm** four-layer
PCB thin enough to slip *between* the pins of a Neutrik **NC3MXX** male XLR and
solder to them directly, so a two-wire electret becomes a self-contained,
buffered, impedance-balanced phantom mic with nothing hanging off the back. It
runs on standard phantom power from a preamp, audio interface (such as a
Focusrite Scarlett), or field recorder.

![Populated adapter board](images/board_hero.webp)

This is the active-electronics counterpart to the 3D-printed
[`aom5024-xlr`](https://github.com/tphakala/aom5024-xlr) pencil-mic housing.
That project runs the capsule on a bare resistor + capacitor (fine for short
cable runs); this board is the buffered, impedance-balanced front end it points
to for long cables and true common-mode rejection, squeezed onto a board that
still fits inside the connector.

> **Status: rev F, verified in simulation only.** The circuit passes the
> ngspice harness in [`sim/`](sim) and the board passes KiCad's design-rule
> check, but no rev F board has been built and measured yet. Build one or two
> and test them before ordering a batch.

> **Order the bare board as 0.8 mm thick.** The thin edge has to fit into the
> gap between the three Neutrik pins; a standard 1.6 mm board is far too thick.
> This is a deliberate, load-bearing spec, not a default you can ignore.

> **Order it with ENIG (immersion gold) finish.** The XLR pads are longer than
> the pins that solder to them, so part of each pad stays exposed for the life
> of the board; gold keeps that copper from tarnishing and is easy to
> hand-solder. The finish is chosen on the fab's order form, not in the Gerbers.

## How it works

Phantom power arrives on XLR pins 2 and 3 through the preamp's 6.8 kΩ feed
resistors. The board hangs an identical output leg on each pin, takes its own
supply from the current those legs draw, and drives the audio onto pin 2.

### 1. Two matched output legs

Each pin has the same small circuit: a PNP emitter follower (BC857C) whose
emitter looks into the pin through a 47 Ω build-out resistor, and whose
collector returns the pin current to the capsule supply.

- The base of each follower is biased by a 47 k / 680 k divider **from its own
  pin**, so the transistor itself drops the pin voltage. Only about 1 V sits
  across the 330 Ω emitter resistor and its 100 µF bypass capacitor.
- That low voltage is the point of the arrangement. An ordinary 6.3 V 100 µF
  ceramic keeps its full capacitance at 1 V, so the output stays low-impedance
  and flat down to the bottom of the audio band without any large high-voltage
  capacitors.
- The divider also makes the current follow the supply. Each pin draws about
  2.9 mA at 48 V and less on weaker phantom supplies, instead of starving or
  saturating.

### 2. Impedance-balanced output

A two-wire electret cannot produce a differential signal on its own, so the
board presents the preamp with a balanced *source* instead:

- **Pin 2 (hot)** is driven by Q2, whose base follows the capsule through C2.
- **Pin 3 (cold)** is driven by Q3, an identical leg with its base AC-grounded
  through C3 and R5. It carries no audio. R5 stands in for the capsule's source
  impedance so both legs present the same impedance (about 67 Ω) to the preamp.
- Because the two legs match, hum and RF picked up equally on both wires cancel
  in the preamp's differential input.

### 3. Capsule supply from recycled pin current

Both collectors feed one node, VRAW, which an 8.2 V zener (D1) clamps. R9 and
C4 low-pass that into the quiet **VPIP** rail (about 7.5 V), and R10 biases the
capsule from it. The supply therefore costs no extra current, loads both pins
equally, and runs the zener at a few milliamps where it is quiet.

### 4. Protection and RF

- **D2, D3** stop the followers' base-emitter junctions from being reverse
  biased when phantom is switched off or a pin is shorted.
- **D4** clamps the capsule node between ground and VPIP during those same
  transients.
- **C6, C7** shunt cable-borne RF at the XLR pins; **C5** does the same at the
  capsule node and keeps the hot follower well damped.

## Simulated performance

The circuit is verified headlessly in **ngspice**. The deck is generated from
[`netlist.py`](netlist.py), the same single source of truth as the board, so
the simulation cannot drift from the hardware. `sim/run.ps1` range-checks 37
design assertions; `sim/plot_response.py` sweeps the wide-band response below
(10 Hz to 384 kHz).

![Simulated frequency response](images/frequency_response.webp)

- **Flat through the audio band** at −0.6 dB (a near-unity buffer), within
  0.02 dB from 20 Hz to 20 kHz, driving a modelled 30 m cable into a 2 kΩ preamp.
- **About 67 Ω source impedance on both legs**, flat from 100 Hz into the
  ultrasonic and rising gently below that.
- **Common-mode rejection** limited only by part tolerances. A 200-run
  tolerance sweep (`sim/tolerance.py`) gives a median of about 62 dB at 50 Hz
  and 72 dB at 1 kHz, with a worst case of about 52 dB at 50 Hz.
- **Headroom to spare at 48 V**: 0.02 % THD at 1.3 Vrms from the capsule, which
  is above what the AOM-5024 delivers at its rated 110 dB SPL maximum.
- **Works across phantom supplies**: 2.9 mA per pin at 48 V (2.6 to 3.2 mA from
  44 to 52 V), 1.9 mA on IEC P24, and 1.1 mA on 24 V through 6.8 kΩ feeds.
  12 V phantom is not supported.
- **Ultrasonic use**: the electronics are only about 0.8 dB down at 384 kHz
  with the 30 m cable model, so with a wide-band capsule the adapter is not the
  bottleneck for bat-call recording. (The stock AOM-5024 rolls off far earlier.)

These are simulation results. Zener noise is not modelled, the transistor model
is a representative one, and the capsule is a stand-in. See
[`sim/README.md`](sim/README.md) for the harness, the full assertion list and
the caveats.

## The board

Four copper layers, everything on the **top** side for single-sided assembly.
The two inner layers are **solid ground planes**, via-stitched to the outer
ground pours and to the XLR pin-1 ground:

| Layer | Net / role |
| :-- | :-- |
| **F.Cu** | signal routing + all component placement, GND flood-fill |
| **In1.Cu** | solid ground plane (shield / image plane under the signal) |
| **In2.Cu** | solid ground plane |
| **B.Cu** | GND pour, a few short links and the XLR pin-3 pad |

The hot leg runs down the right-hand side (capsule + pad, Q2, XLR pin 2) and
the cold leg mirrors it on the left, so no signal crosses the board. Every
ground pad has its own via and stub into the planes. The pin-carrying nets use
a wider 0.25 mm **Power** netclass.

![Top side](images/board_top.webp)

### Markings

The silkscreen carries the legends you need for hand wiring:

- **+** and **−** beside the capsule holes, on **both** faces.
- **1** and **2** above the front XLR pads, **3** beside the back XLR pad.
- **P48-PIP F** (the revision) on the back.

### XLR sandwich mount

The thin board edge slides **between** the three NC3MXX pins (7.62 mm cup
spacing) and the pins solder to the board faces, pins 1 and 2 on the front and
pin 3 on the back. The pads are centred on the board, so the board sits on the
connector axis:

| Pin | Net | Face | x (mm) |
| :-- | :-- | :-- | :-- |
| 1 | GND | front | 1.74 |
| 2 | hot | front | 9.36 |
| 3 | cold | back | 5.55 |

![Reverse side: the centred pin-3 pad](images/board_bottom.webp)

The three XLR pads are **8 mm long**: the internal Neutrik pin runs ~5 mm along
the board and the pad extends 3 mm past the pin tip so there's copper to hand-
solder to. The pin tips keep 5.3 mm clearance to the nearest component, and no
other net's track or via comes within 0.5 mm of an XLR pad on its own layer,
so a generous solder fillet cannot bridge onto a neighbouring net. Two columns of ground vias
run between the pads.

![The board slotted between the three pins of an XLR connector](images/board_with_connector.webp)

<sub>The connector is modelled from Neutrik's published NC3MXX dimensions
(pins, insert, solder cups, ground lug); the housing is drawn as a half section
so the sandwich mount stays visible.</sub>

## Schematic

The full circuit, drawn from the same connectivity as [`netlist.py`](netlist.py).
The grey part at the top is the phantom supply inside the preamp, shown so it is
clear where the 48 V comes from; it is not on this board.

![Schematic](images/schematic.webp)

Read it left to right: the capsule and its filtered supply on the left, the hot
leg (Q2, XLR pin 2) in the middle and the identical cold leg (Q3, XLR pin 3) on
the right. Both collectors drop into the VRAW rail along the bottom, which the
zener clamps and R9/C4 filter back up to the capsule.

## Bill of materials

All parts are SMD. Values were chosen and verified in simulation and may still
want small adjustments after a bench test.

| Ref | Value | Package | Specification | Function |
| :-- | :-- | :-- | :-- | :-- |
| Q2, Q3 | BC857C | SOT-23 | PNP, 45 V, hFE group C (420-800) | hot / cold output followers |
| D1 | 8.2 V zener | SOD-323 | 5 %, ≥ 200 mW | capsule supply clamp |
| D2, D3 | 1N4148WS | SOD-323 | switching diode | follower base-emitter protection |
| D4 | BAV99 | SOT-23 | dual series diode | capsule node clamp |
| R1, R2 | 330 Ω | 0603 | 1 % | emitter resistors |
| CB2, CB3 | 100 µF | 1206 | 6.3 V X5R | emitter bypass |
| RB2, RB3 | 47 Ω | 0603 | 1 % | output build-out (cable stability) |
| R3, R6 | 47 kΩ | 0603 | 1 % | base dividers, pin side |
| R4, R7 | 680 kΩ | 0603 | 1 % | base dividers, ground side |
| C2, C3 | 1 µF | 0805 | **50 V** X7R | base coupling / AC ground |
| R5 | 5.6 kΩ | 0603 | 1 % | cold-leg source-impedance match |
| C1 | 100 nF | 0603 | 16 V or higher, X7R | VRAW bypass |
| R9 | 2.2 kΩ | 0603 | 1 % | VRAW to VPIP filter |
| C4 | 47 µF | 1206 | 16 V X5R | VPIP filter reservoir |
| R10 | 6.8 kΩ | 0603 | 1 % | capsule load / bias |
| C5 | 22 pF | 0603 | 50 V C0G | capsule node RF shunt |
| C6, C7 | 470 pF | 0603 | C0G, 50 V or higher | XLR pin RF shunts |

Three things matter when sourcing:

- **Q2/Q3 must be the C gain group** (BC857C, or BC860C as a drop-in). The bias
  dividers and the leg matching both assume a gain of 420 or more.
- **C2/C3 must be 50 V parts.** They carry about 21 V DC.
- **CB2/CB3 can be 220 µF** in the same footprint for about 6 dB better
  worst-case hum rejection at 50 Hz; 100 µF is the baseline.

`python export_assembly.py` writes the same list to `assembly/bom.csv` and the
component positions to `assembly/cpl.csv`.

## Manufacturing status

- **4-layer, 11.1 × 35.3 × 0.8 mm, ENIG finish**, all parts top-side
  (single-sided assembly).
- **DRC: 0 violations at every severity, 0 unconnected pads, no courtyard
  overlaps** (`kicad-cli pcb drc --severity-all`).
- Track 0.15 mm (0.25 mm on the Power netclass), clearance 0.125 mm, vias
  0.6 / 0.3 mm and tented, copper-to-edge ≥ 0.25 mm, solid In1/In2 ground planes
  with GND via stitching, all within JLCPCB / PCBWay standard 4-layer capability.
- Fab package: Gerber X2 + Excellon drill (PTH/NPTH separated) in
  [`Gerbers_PCBWay/`](Gerbers_PCBWay), zipped as `P48_Adapter_PCBWay.zip`.
- Assembly package: [`assembly/bom.csv`](assembly/bom.csv) and
  [`assembly/cpl.csv`](assembly/cpl.csv). Check part rotations in the assembly
  house's preview before ordering.

Reference designators are not printed (they would be illegible at this
density); use the BOM and placement files.

## Mechanical fit test

Before committing to a fab run, print `fit_test/p48_fittest.stl` and check the
board actually fits inside your connector. It's a single manifold solid: the
exact 0.8 mm outline, capsule through-holes, every component embossed at true
body size and height, raised solder pads, and the three long flat XLR solder
pads running along the board from the connector edge. Print flat, components up.

![3D-printable fit-test coupon](images/fit_test.webp)

The outline is unchanged from rev E, so an existing fit test or housing still
applies. Only the XLR pads moved, by 0.16 mm, to centre them on the board.

### Soldering to the connector

The board mounts as a sandwich between the Neutrik pins: pins 1 and 2 solder to
the front face, pin 3 to the back. Verified geometry (official KiCad Neutrik
NC3FAAV footprint, corroborated by the printed fit test): pins 1 and 2 are
coplanar and 7.62 mm apart; pin 3 is centred 4.45 mm off their plane. With the
~3 mm solder cups and the 0.8 mm board, pin 3 clears by only ~1.4 mm (about
0.6 mm of total slack), so when the board is seated flush against pins 1 and 2,
the pin-3 cup sits roughly 0.5 to 0.7 mm off its back-face pad and needs a
deliberately fat fillet to bridge the gap.

Solder in this order:

1. **Pre-tin** the pin-3 back-face pad **and** the pin-3 solder cup separately.
2. Seat the board flush against pins 1 and 2 and **solder those two joints
   first**: they set the board position.
3. **Bridge pin 3 last**, reflowing both pre-tinned surfaces into one fat fillet
   across the ~0.6 mm gap.

Soldering pins 1 and 2 before pin 3 keeps the board from being stressed while
it is wedged between the cups.

### Wiring the capsule

Hold the board component side up with the capsule holes at the top:

- The **right-hand hole, marked +**, takes the capsule's output wire.
- The **left-hand hole, marked −**, takes the capsule's ground wire.

The same marks are printed on the back. On the AOM-5024 the ground pad is the
one with continuity to the metal can; the other is the output. If in doubt,
check with a meter: the board's − hole has continuity to the XLR pin-1 pad.

The adapter does not invert between the capsule's output and pin 2. Whether
positive sound pressure then gives a positive voltage on pin 2 depends on the
capsule, which its data sheet does not state. If a comparison against a known
microphone shows the polarity inverted, either flip it in software or swap the
two base networks as described in `netlist.py`.

## Automated build pipeline

The whole board is generated headlessly from `netlist.py`, with no manual KiCad
editing. Steps that touch `pcbnew` run under KiCad's bundled Python; the rest
run under any Python 3.

```bash
KPY="$LOCALAPPDATA/Programs/KiCad/10.0/bin/python.exe"

"$KPY" route.py            # build a pristine board + route it (build_pcb + Freerouting)
python export_gerbers.py   # Gerbers + drill -> Gerbers_PCBWay/ + zip
python export_assembly.py  # BOM + placement list -> assembly/
"$KPY" gen_fittest.py      # 3D-printable fit-test STL
python scripts/render_previews.py   # regenerate the images/ previews
pwsh -File sim/run.ps1     # ngspice design assertions
```

- **`build_pcb.py`**: schematic-free board synthesis. Loads standard + custom
  (XLR / capsule) footprints, assigns every pad to its net, sets the 4-layer
  stackup, the Power netclass and design rules, draws the outline and the
  silkscreen legends, places all parts from the row table in `netlist.py`
  (failing on any pad or courtyard overlap), lays the solid In1/In2 GND planes,
  gives every GND pad its own via and stub, adds the keep-clear strips around
  the XLR pads and drops the GND stitching vias.
- **`route.py`**: regenerates a pristine board, exports a Specctra DSN,
  **relabels the inner layers as plane layers** so signal routing stays on the
  outer copper and the GND planes stay unbroken, runs **Freerouting fully
  headless** with its telemetry switched off, imports the routes with a
  built-in SES parser, then floods F.Cu/B.Cu with GND and refills. Result:
  100 % routed, 0 unconnected.
- **`export_gerbers.py`**: Gerber X2 + Excellon via `kicad-cli`, zipped for fab.
- **`export_assembly.py`**: BOM from `netlist.py`, placements from the board.
- **`gen_fittest.py`**: extracts the routed geometry into the fit-test STL.
- **`scripts/render_previews.py`**: the preview images above, from the board
  (kicad-cli raytracer) and the fit-test STL (Blender).
- **`scripts/render_connector.py`**: the sandwich-mount render. Exports the
  board to GLB and renders it in Blender inside a modelled NC3MXX: pins, insert,
  solder cups and a half-section housing, built from Neutrik's published
  dimensions (no third-party connector model needed).
- **`scripts/gen_schematic.py`**: the schematic figure, drawn with schemdraw
  (SVG → WebP via Inkscape). It checks every value it prints against
  `netlist.py` and refuses to run if they disagree. The board is synthesized
  directly from the netlist, so there is no separate hand-drawn KiCad schematic
  to fall out of sync.

### Toolchain

Built with **KiCad 10**, `kicad-cli`, **Freerouting**, **ngspice**, **Blender**
(previews) and **OpenSCAD** (fit-test model). Tool paths in the scripts are set
for the author's Windows install (`build_pcb.py`, `route.py`,
`export_gerbers.py`, `gen_fittest.py`); adjust them for your own machine. The
render scripts and `export_assembly.py` find their tools through the
`KICAD_CLI` / `BLENDER` environment variables or PATH.

## Revision history

**Rev F** (current) redesigned the output stage and the board after a design
review of rev E. What changed and why:

| Rev E | Problem | Rev F |
| :-- | :-- | :-- |
| 7.5 k / 10 k emitter resistors with 22 µF 50 V bypass caps holding ~22 V | caps of that rating lose most of their capacitance under bias: bass loss and poor hum rejection | bases biased from the pins, so the bypass caps hold ~1 V and keep their value |
| hot leg 79 Ω, cold leg 59 Ω | common-mode rejection capped near 50 dB | legs matched to within about 2 Ω (R5) |
| no base-emitter protection | 13 to 21 V reverse stress when phantom drops quickly; ~250 mA through the junction if a pin is shorted | D2, D3 and D4 hold it under 1 V |
| filter capacitor directly across the zener | zener noise only filtered above ~15 to 35 Hz | zener at 5 mA, then a real R9/C4 low-pass |
| no RF parts | cable-borne RF reached the followers | C5, C6, C7 |
| pin 3 fed the supply as well as its follower | legs loaded unequally | both collectors feed the supply equally |
| no silkscreen legends | capsule polarity and pin numbers had to be traced | +, −, 1, 2, 3 and the revision are printed |
| courtyards overlapped; tracks ran 0.18 mm from an XLR pad | assembly and solder-bridge risk | no courtyard overlaps; 0.5 mm keep-clear around the XLR pads |
| four ground connections, including the XLR pin-1 pad, relied on the top copper pour alone | fragile grounding | every ground pad has its own via and stub; pin 1 is tied to a row of plane vias |

**If you have a rev E board:** it has no markings, and its capsule **+** hole is
the **left-hand** one (component side up, capsule holes at the top), the
opposite of rev F. Its − hole has continuity to the front-left XLR pad.

## Design notes

Dimensional provenance, the full derived netlist, and the reasoning behind the
circuit values, the placement and the design rules live in [SPEC.md](SPEC.md).

## License

[CC BY-NC 4.0](LICENSE) (Creative Commons Attribution-NonCommercial). You are
free to build, modify and share this design with attribution.
**Commercial use is not permitted.** Do not sell this board, assembled units,
or derivatives of the design.
