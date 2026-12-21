#!/usr/bin/env python3
"""Write docs/logos/<slug>.webp for every team in ~/projects/d3-bball-npi's logo_thumbs.json.

Each file is a 64 by 64 WebP. The thumb of a small original has a wide empty margin, so when the art is
under 48 pixels, the file comes from the 160 pixel hero image, cropped to the art.
Run it with `uv run --with pillow python tools/make_logos.py`. The page loads a logo only when its card scrolls into view.
GitHub Actions cannot read that repo, so the files are committed. Rerun this script by
hand when a school changes its logo or a team joins.
"""
import base64
import io
import json
import re
from pathlib import Path

from PIL import Image

SOURCE = Path.home() / "projects" / "d3-bball-npi" / "myapp" / "data" / "logo_thumbs.json"
OUT = Path(__file__).resolve().parent.parent / "docs" / "logos"
PREFIX = "data:image/webp;base64,"
SIZE, ART, SMALL = 64, 60, 48  # the file, the art inside an enlarged one, and the art size that needs enlarging


def slug(name):
    """Return the file name for a team. logoSlug() in build_site.LIVE_JS must match
    this.
    """
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def decode(uri):
    return Image.open(io.BytesIO(base64.b64decode(uri[len(PREFIX):]))).convert("RGBA")


def art_box(im):
    """The bounds of the visible pixels."""
    return im.getchannel("A").point(lambda v: 255 * (v > 40)).getbbox()


def logo_bytes(entry):
    """The team's 64 by 64 WebP, with small art enlarged to fill it."""
    thumb = entry["thumb"]
    box = art_box(decode(thumb))
    if not box or max(box[2] - box[0], box[3] - box[1]) >= SMALL or not entry.get("hero", "").startswith(PREFIX):
        return base64.b64decode(thumb[len(PREFIX):])
    hero = decode(entry["hero"])
    art = hero.crop(art_box(hero))
    scale = ART / max(art.size)
    art = art.resize((max(1, round(art.width * scale)), max(1, round(art.height * scale))), Image.LANCZOS)
    canvas = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    canvas.paste(art, ((SIZE - art.width) // 2, (SIZE - art.height) // 2))
    out = io.BytesIO()
    canvas.save(out, "WEBP", quality=90, method=6)
    return out.getvalue()


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    written = 0
    for team, entry in json.loads(SOURCE.read_text()).items():
        thumb = entry.get("thumb", "")
        if thumb.startswith(PREFIX):
            (OUT / f"{slug(team)}.webp").write_bytes(logo_bytes(entry))
            written += 1
    print(f"wrote {written} logos to {OUT}")


if __name__ == "__main__":
    main()
