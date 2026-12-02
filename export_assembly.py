"""
Assembly outputs: a bill of materials and a component placement list, for
hand assembly or a turnkey assembly service.  Runs with the plain system
Python (it only shells out to kicad-cli, found through the KICAD_CLI
environment variable, PATH, or the usual install locations):

    python export_assembly.py

Writes:
    assembly/bom.csv   one line per distinct part, grouped designators
    assembly/cpl.csv   one line per placed part: centre X/Y (mm), rotation, side

The BOM comes from netlist.py (values, footprints, BOM_NOTES), the placement
list from the routed board, so both follow the single source of truth.

Coordinates are KiCad's: origin at the board's top-left corner (capsule end),
X to the right, Y negative towards the XLR end.  Rotation conventions differ
between assembly houses, so check their placement preview before ordering,
especially the SOT-23 and diode orientations.

The XLR pads (J1) and the capsule holes (MIC1) are hand-soldered and are not
parts to place, so they are left out of both files.
"""
import csv
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import netlist as NL  # noqa: E402

BOARD = os.path.join(HERE, "p48_pip_adapter.kicad_pcb")
OUTDIR = os.path.join(HERE, "assembly")
HAND_SOLDERED = {"J1", "MIC1"}

PACKAGE = {
    NL.FP_R0603: "0603", NL.FP_C0603: "0603", NL.FP_C0805: "0805",
    NL.FP_C1206: "1206", NL.FP_SOT23: "SOT-23", NL.FP_SOD323: "SOD-323",
}


def find_kicad_cli():
    """KICAD_CLI environment variable, then PATH, then the usual install dirs."""
    env = os.environ.get("KICAD_CLI")
    if env and os.path.exists(env):
        return env
    found = shutil.which("kicad-cli")
    if found:
        return found
    for cand in (os.path.expandvars(r"%LOCALAPPDATA%\Programs\KiCad\10.0\bin\kicad-cli.exe"),
                 r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"):
        if os.path.exists(cand):
            return cand
    sys.exit("kicad-cli not found (set the KICAD_CLI environment variable)")


def _refkey(ref):
    head = ref.rstrip("0123456789")
    return (head, int(ref[len(head):] or 0))


def write_bom(path):
    groups = {}
    for ref, (value, _sym, fp) in NL.COMPONENTS.items():
        if ref in HAND_SOLDERED:
            continue
        spec, _function = NL.BOM_NOTES[ref]
        groups.setdefault((value, PACKAGE[fp], spec), []).append(ref)
    rows = []
    for (value, package, spec), refs in groups.items():
        refs = sorted(refs, key=_refkey)
        functions = sorted({NL.BOM_NOTES[r][1] for r in refs})
        rows.append((refs, value, package, spec, "; ".join(functions)))
    rows.sort(key=lambda r: _refkey(r[0][0]))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Designators", "Qty", "Value", "Package", "Specification", "Function"])
        for refs, value, package, spec, function in rows:
            w.writerow([" ".join(refs), len(refs), value, package, spec, function])
    return len(rows), sum(len(r[0]) for r in rows)


def write_cpl(path):
    with tempfile.TemporaryDirectory() as tmp:
        raw = os.path.join(tmp, "pos.csv")
        subprocess.run([find_kicad_cli(), "pcb", "export", "pos", "--format", "csv", "--units", "mm",
                        "--side", "both", "-o", raw, BOARD],
                       check=True, stdout=subprocess.DEVNULL)
        with open(raw, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    keep = [r for r in rows if r["Ref"] not in HAND_SOLDERED]
    placed = {r["Ref"] for r in keep}
    expected = set(NL.COMPONENTS) - HAND_SOLDERED
    if placed != expected:
        raise SystemExit("placement list does not match the netlist: missing %s, extra %s"
                         % (sorted(expected - placed), sorted(placed - expected)))
    keep.sort(key=lambda r: _refkey(r["Ref"]))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Value", "Package", "Mid X (mm)", "Mid Y (mm)", "Rotation", "Layer"])
        for r in keep:
            fp = NL.COMPONENTS[r["Ref"]][2]
            w.writerow([r["Ref"], r["Val"], PACKAGE[fp], r["PosX"], r["PosY"], r["Rot"], r["Side"]])
    return len(keep)


def main():
    os.makedirs(OUTDIR, exist_ok=True)
    lines, parts = write_bom(os.path.join(OUTDIR, "bom.csv"))
    placed = write_cpl(os.path.join(OUTDIR, "cpl.csv"))
    print("assembly/bom.csv: %d lines, %d parts" % (lines, parts))
    print("assembly/cpl.csv: %d placements" % placed)


if __name__ == "__main__":
    sys.exit(main())
