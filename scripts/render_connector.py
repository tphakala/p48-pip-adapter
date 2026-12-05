#!/usr/bin/env python3
"""
Render images/board_with_connector.webp: the routed board soldered into a
Neutrik NC3MXX male XLR, showing the sandwich mount: pins 1 and 2 on the front
(component) face, pin 3 on the back.

The board is exported to GLB by kicad-cli.  The connector (pins, insert, solder
cups, ground lug and a half section of the housing) is modelled in Blender from
Neutrik's published dimensions, so no third-party connector model is needed;
see scripts/render_connector_blender.py.  Blender renders on a transparent film
and the result is composited over grey.

    python scripts/render_connector.py

Tools auto-detected from PATH / common install dirs; override with KICAD_CLI /
BLENDER.  Camera via AZ / EL env vars; HOUSING=0 leaves the housing out; OUT
overrides the output path.
"""
import os
import shutil
import subprocess
import sys
import tempfile

from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import netlist as NL  # noqa: E402
BOARD = os.path.join(ROOT, "p48_pip_adapter.kicad_pcb")
OUT = os.environ.get("OUT") or os.path.join(ROOT, "images", "board_with_connector.webp")
SCENE = os.path.join(ROOT, "scripts", "render_connector_blender.py")
BG = (235, 235, 237)


def find_tool(env, name, *fallbacks):
    p = os.environ.get(env)
    if p and os.path.exists(p):
        return p
    p = shutil.which(name)
    if p:
        return p
    return next((f for f in fallbacks if f and os.path.exists(f)), None)


USER = os.environ.get("USERNAME", "")
KCLI = find_tool("KICAD_CLI", "kicad-cli",
                 r"C:\Users\%s\AppData\Local\Programs\KiCad\10.0\bin\kicad-cli.exe" % USER,
                 r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")
BLENDER = find_tool("BLENDER", "blender",
                    r"C:\Program Files\Blender Foundation\Blender 5.1\blender.exe")


def main():
    if not KCLI or not BLENDER:
        sys.exit("kicad-cli and Blender are required (set KICAD_CLI / BLENDER).")
    tmp = tempfile.mkdtemp()
    try:
        glb = os.path.join(tmp, "board.glb")
        subprocess.run([KCLI, "pcb", "export", "glb", "-o", glb,
                        "--include-tracks", "--include-pads", "--include-zones",
                        "--include-silkscreen", "--include-soldermask",
                        "--subst-models", "--force", BOARD], check=True)
        raw = os.path.join(tmp, "raw.png")
        env = dict(os.environ)
        env["BOARD_T"] = "%.3f" % NL.BOARD_T
        # the hand-soldered pads stay bare ENIG gold: how far each group reaches
        # in from its end of the board (XLR pads, capsule pads)
        env["GOLD_XLR"] = "%.3f" % (NL.XLR_EDGE_GAP + NL.XLR_PAD_LEN + 0.3)
        env["GOLD_MIC"] = "%.3f" % (NL.placement()["MIC1"][1] + NL.MIC_SIZE[1] / 2.0 + 0.2)
        subprocess.run([BLENDER, "-b", "-P", SCENE, "--", glb, raw], check=True, env=env)
        fg = Image.open(raw).convert("RGBA")
        bg = Image.new("RGBA", fg.size, BG + (255,))
        bg.alpha_composite(fg)
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        bg.convert("RGB").save(OUT, "WEBP", quality=90, method=6)
        print("wrote", OUT)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
