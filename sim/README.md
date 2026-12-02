# P48 → 8 V PIP adapter: ngspice simulation harness

Headless SPICE verification of the adapter circuit. The deck is **generated from
`../netlist.py`**, the same single source of truth the PCB derives from, so the
simulation cannot drift away from the board.

The tables below are the **rev F** results; `run.ps1` range-checks 37 assertions
and all pass.

```
sim/
├── gen_deck.py            # imports ../netlist.py, writes p48.cir (stdlib only)
├── run.ps1                # regenerate → run ngspice → parse → assert (exit code)
├── tolerance.py           # tolerance sweep of the common-mode rejection
├── plot_response.py       # wide-band AC sweep → ../images/frequency_response.webp
├── models/
│   ├── zener_bzx84c8v2.lib     # D1, datasheet-derived (Nexperia BZX84-C8V2)
│   ├── bjt_bc857c.lib          # Q2/Q3, representative BC857C parameters
│   ├── diode_small_signal.lib  # D2/D3 and both halves of D4 (1N4148 class)
│   └── jfet_j201.lib           # capsule stand-in (NOT a board part)
├── p48.cir                # GENERATED, do not edit (git-ignored)
└── out.log                # ngspice listing (git-ignored)
```

## Install ngspice (Windows)

KiCad 10 ships only `ngspice.dll` (its Eeschema engine); there is **no CLI**
under `%LOCALAPPDATA%\Programs\KiCad\10.0\bin`, so install the standalone CLI:

1. Download the official Windows build (64-bit) from the ngspice project on
   SourceForge, current release **v46**, file `ngspice-46_64.7z`
   (`ng-spice-rework/46/`). Verify the md5 shown on the download page.
2. Extract with 7-Zip; it unpacks to `Spice64\`. Put `Spice64\bin` on your PATH
   (that dir holds `ngspice_con.exe`, the console/batch binary this harness uses).
3. Check: `ngspice_con.exe --version` → `ngspice-46 ...`.

Alternatives: `choco install ngspice` (needs an elevated shell; currently
packages v46). `winget` does not carry it as of this writing.

## Run

```powershell
pwsh -File sim\run.ps1        # or: powershell -File sim\run.ps1
```

`run.ps1` regenerates `p48.cir`, finds ngspice (PATH → common install dirs),
runs `ngspice_con -b p48.cir`, parses every `name = value` it prints, and
range-checks the pass criteria. **Exit 0 = all pass, exit 1 = a failure**
(ngspice does not fail its own process on a `.meas` miss, so the script does it).

Run the deck by hand:

```powershell
ngspice_con.exe -b sim\p48.cir      # (run from the sim/ dir so .include resolves)
```

## What each analysis checks

The harness drives the circuit the way a preamp does: 48 V through two 6.81 kΩ
feed resistors, a 2 kΩ AC-coupled differential load and 3 nF of cable on each
pin.

| # | Analysis | What it confirms | rev F result |
|---|----------|------------------|--------------|
| 1 | `.op` operating point | bias, balance, ratings | pins at 28.0 V, 2.93 mA each (0 µA imbalance), VRAW 8.21 V, VPIP 7.50 V, zener 5.5 mA, follower Vce 18.7 V at 54 mW, 0.96 V across CB2, 21 V across C2 |
| 2 | `.ac` source impedance of each leg | low and matched output | hot 68 Ω, cold 66 Ω at 1 kHz; 83 / 81 Ω at 50 Hz; flat to 20 kHz |
| 3 | `.ac` gain, capsule node → differential | flat near-unity buffer | −0.59 dB at 1 kHz, 0.02 dB flatness 20 Hz to 20 kHz |
| 4 | `.ac` common-mode rejection | the two legs cancel | −66 dB at 50 Hz, −71 dB at 1 kHz and 10 kHz (nominal parts) |
| 5 | `.tran` cold start, then power-off in 1 ms | start-up and switch-off stress | pins ramp to 28 V within 1 s and never exceed it; capsule node peaks at 5.4 V; reverse base-emitter voltage at switch-off 0.65 V |
| 6 | `.tran` polarity blip | sign of the transfer | agrees with test 3 |
| 7 | `.tran` 1 kHz at 1.3 Vrms from the capsule | headroom | 0.02 % THD |
| 8 | `.noise` at the output | informational | see caveat |

Two things in that table deserve a note:

- **Leg impedance and rejection with nominal parts** are limited here by the
  capsule stand-in, whose output resistance is higher than R5 assumes. Real
  capsules will land on one side or the other. `tolerance.py` covers that
  spread together with every part tolerance.
- **The 1.3 Vrms test level** is a little above what the AOM-5024 produces at
  its rated 110 dB SPL maximum with a 6.8 kΩ load.

### Tolerance sweep

```
python sim/tolerance.py 200 7
```

moves every resistor (1 %), CB2/CB3 (20 %), C2/C3 (20 %), the small capacitors
(5 %), each transistor's gain (420 to 800) and the capsule's output resistance
(10 k to 200 k), and repeats the common-mode test. With 200 runs:

| | best | median | worst |
|---|---|---|---|
| 50 Hz | −82 dB | −62 dB | −52 dB |
| 1 kHz | −100 dB | −72 dB | −62 dB |
| 10 kHz | −92 dB | −72 dB | −62 dB |

The 50 Hz worst case is set by the two 100 µF bypass capacitors being at
opposite ends of their 20 % tolerance, which parts from one reel will not be.

### The harness fails when the design is broken

Two deliberate faults were tried to make sure the checks have teeth:

- R5 changed from 5.6 kΩ to 56 Ω: five assertions fail (leg mismatch and all
  three common-mode figures).
- D2 and D3 removed: the power-off reverse base-emitter voltage reads 21 V
  against a 1 V limit.

## Frequency-response plot

```
python sim/plot_response.py          # needs: pip install matplotlib pillow
```

`plot_response.py` reuses `gen_deck`'s component cards and harness, sweeps
10 Hz to 384 kHz (the audio band plus the ultrasonic range up to the 192 kHz
Nyquist of a 384 kHz sample rate) and writes
`../images/frequency_response.webp`: differential gain, and the source
impedance of both legs on one axis. The gain trace is referred to the capsule
output node, so it shows the adapter electronics in isolation.

## Model caveats (read before trusting the numbers)

- **Capacitors are simulated at their in-circuit value, not their marking.**
  Class-2 ceramics lose capacitance under DC bias, so `gen_deck.py` uses 0.5 µF
  for C2/C3 (1 µF 50 V parts at 21 V) and 20 µF for C4 (47 µF 16 V at 7 V).
  CB2/CB3 see only 1 V and are used at 100 µF.
- **Zener (`BZX84C8V2`) is datasheet-DERIVED, not a vendor `.lib`.** The model is
  fitted to the Nexperia Rev.7 datasheet reverse curve (Vz = 8.2 V and
  rdif = 15 Ω at 5 mA, rdif = 80 Ω at 1 mA). At the rev F operating point of
  about 5 mA it sits essentially at its test current. If you obtain the official
  vendor model, drop it in `models/` (keep the name `BZX84C8V2`) and re-run.
- **Zener noise is not modelled.** SPICE has no avalanche-noise magnitude, so
  analysis 8 leaves it out entirely. What the simulation does give is the
  attenuation between the zener and the output: about 31 dB at 100 Hz and 51 dB
  at 1 kHz.
- **The transistor model is representative, not a vendor file.**
  `bjt_bc857c.lib` is a typical parameter set for this transistor family with
  the gain set to the middle of the C group. Bias, output impedance, balance and
  headroom are set by the surrounding resistors and were checked at gains of 420
  and 800; noise and high-frequency detail depend on the real device.
- **Capsule** is a J201 JFET proxy for the electret's internal common-source
  buffer (gate at Vgs≈0, ~Idss), plus the 43 pF the capsule has built in. It
  sets absolute gain and the capsule DC operating point; the real AOM-5024
  transconductance and output polarity are bench items.
- **Noise (analysis 8)** therefore includes the proxy FET's own noise and
  excludes the zener. Replacing the proxy with a noiseless source gives about
  15 nV/√Hz and 1.7 µV A-weighted for the adapter's own transistors and
  resistors, roughly a tenth of the capsule's expected self-noise.

## Using the harness for further tweaks

Edit `../netlist.py`, re-run `run.ps1`, and re-run `tolerance.py` if the change
touches the output legs. Candidates worth trying on a bench build first:

- **C2 ↔ C3/R5 swap** if the capsule turns out to invert. It moves the driven
  leg to pin 3. Documented in `netlist.py`.
- **CB2/CB3 = 220 µF** for about 6 dB better worst-case rejection at 50 Hz.
- **R1/R2** to trade supply current against headroom on weak phantom supplies:
  470 Ω gives 2.5 mA per pin and a few dB less headroom on IEC P24.
