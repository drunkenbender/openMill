"""Erzeugt das Programmsymbol neu (braucht Pillow: ``pip install pillow``).

Schreibt ``src/openmill/data/icons/openmill.png`` (256 px, Fenster und Linux)
und ``packaging/windows/openmill.ico`` (16–256 px, Windows).
Motiv: Holzplatte mit gefräster Tasche und Fräser von oben.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
PNG = ROOT / "src/openmill/data/icons/openmill.png"
ICO = ROOT / "packaging/windows/openmill.ico"


def draw(size: int = 1024) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size / 256
    d.rounded_rectangle((8 * s, 8 * s, 248 * s, 248 * s), radius=44 * s, fill=(31, 36, 48))
    d.rounded_rectangle((36 * s, 52 * s, 220 * s, 204 * s), radius=14 * s,
                        fill=(222, 196, 150))
    d.rounded_rectangle((62 * s, 80 * s, 194 * s, 176 * s), radius=30 * s,
                        fill=(64, 92, 150))
    # Bahn (blau hell) und Fräser (orange Kreis)
    d.rounded_rectangle((82 * s, 100 * s, 174 * s, 156 * s), radius=16 * s,
                        outline=(120, 190, 255), width=round(7 * s))
    d.ellipse((150 * s, 132 * s, 198 * s, 180 * s), fill=(255, 176, 0),
              outline=(255, 255, 255), width=round(5 * s))
    return img


if __name__ == "__main__":
    big = draw()
    PNG.parent.mkdir(parents=True, exist_ok=True)
    big.resize((256, 256), Image.Resampling.LANCZOS).save(PNG)
    big.resize((256, 256), Image.Resampling.LANCZOS).save(
        ICO, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    )
    print(f"{PNG.name} und {ICO.name} geschrieben.")
