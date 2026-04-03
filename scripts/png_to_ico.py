"""从 assets/keyflow_app_icon.png 生成 Windows keyflow.ico"""
from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
png = ROOT / "assets" / "keyflow_app_icon.png"
im = Image.open(png).convert("RGBA")
sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
images = [im.resize(s, Image.Resampling.LANCZOS) for s in sizes]
ico = ROOT / "assets" / "keyflow.ico"
images[0].save(ico, format="ICO", sizes=[(i.width, i.height) for i in images], append_images=images[1:])
print("Wrote", ico)
