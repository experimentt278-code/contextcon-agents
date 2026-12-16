"""Render a captured run into a legible mp4. Frames are generated, not recorded."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1280, 720
BG = (13, 17, 23)
FG = (201, 209, 217)
ACCENT = (126, 231, 165)
DIM = (139, 148, 158)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
FONT_B = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
FPS = 20
HOLD = 9  # frames per line, ~0.45s

def frame(lines, title=None, accent_lines=(), sub=None):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    f = ImageFont.truetype(FONT, 22)
    fb = ImageFont.truetype(FONT_B, 30)
    if title:
        d.text((60, 240), title, font=fb, fill=FG)
        if sub:
            d.text((60, 300), sub, font=f, fill=DIM)
        return img
    y = 55
    for i, line in enumerate(lines):
        color = ACCENT if i in accent_lines else FG
        if line.startswith("  ") and ("%" in line or "identical" in line):
            color = ACCENT
        d.text((60, y), line, font=f, fill=color)
        y += 29
    if y < H - 70:
        d.text((60, H - 45), "contextcon-agents  ·  live Meko MCP 3.2.4  ·  superteam + devpost", font=ImageFont.truetype(FONT, 16), fill=DIM)
    return img


def main() -> None:
    out = Path("/tmp/frames")
    out.mkdir(exist_ok=True)
    for p in out.glob("*.png"):
        p.unlink()
    lines = Path("/tmp/demo_out.txt").read_text().rstrip().splitlines()
    lines = [l for l in lines if l.strip() or l == ""]
    idx = 0
    seq = []
    seq += [frame(None, title="Three agents, one memory", sub="ContextCon entry  ·  a live run, nothing staged")] * (FPS * 3)
    for n in range(1, len(lines) + 1):
        seq += [frame(lines[:n])] * HOLD
    seq += [frame(lines)] * (FPS * 2)
    seq += [frame(None, title="github.com/experimentt278-code/contextcon-agents", sub="every number measured, every bug found by a check")] * (FPS * 4)
    for i, img in enumerate(seq):
        img.save(out / f"f{i:05d}.png")
    print(f"{len(seq)} frames")
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS),
        "-i", str(out / "f%05d.png"), "-c:v", "libx264", "-pix_fmt", "yuv420p",
        "-crf", "26", "/downloads/drafts/contextcon-demo.mp4",
    ], check=True)
    print("wrote /downloads/drafts/contextcon-demo.mp4", os.path.getsize("/downloads/drafts/contextcon-demo.mp4"))


if __name__ == "__main__":
    main()
