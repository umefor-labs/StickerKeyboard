"""Render crisp numbered contact-sheet PNGs for curated Zalo sticker packs."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import re
import unicodedata

import numpy as np
from PIL import Image, ImageDraw, ImageFont

DEFAULT_PACKS_DIR = Path(r"C:\Users\lightknight\Downloads\Zalo-Sticker-Packs")
DEFAULT_CURATED_LIST = Path(r"e:\Drive\Project\Sticker Keyboard\tools\curated_packs.txt")
DEFAULT_OUT_DIR = Path(
    r"C:\Users\lightknight\.gemini\antigravity\brain\13171fde-4b04-48db-80ae-df604cbc1b44\scratch\pack_sheets"
)
STICKER_EXTS = {".png", ".gif", ".webp"}


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"]
        if bold
        else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]
    )
    for fp in candidates:
        if Path(fp).is_file():
            return ImageFont.truetype(fp, size=size)
    return ImageFont.load_default()


FONT_HEADER = load_font(22, bold=True)
FONT_LABEL = load_font(16, bold=True)


def pick_sharpest_frame(path: Path) -> Image.Image:
    with Image.open(path) as im:
        n_frames = getattr(im, "n_frames", 1)
        if n_frames <= 1:
            rgba = im.convert("RGBA")
            bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            return Image.alpha_composite(bg, rgba).convert("RGB")

        indices = sorted({0, n_frames // 4, n_frames // 2, (3 * n_frames) // 4, n_frames - 1})
        best_img: Image.Image | None = None
        best_score = -1.0
        for fi in indices:
            if fi < 0 or fi >= n_frames:
                continue
            im.seek(fi)
            rgba = im.convert("RGBA")
            alpha = np.asarray(rgba.getchannel("A"), dtype=np.float32)
            opaque = float((alpha > 32).sum())
            bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            comp = Image.alpha_composite(bg, rgba).convert("RGB")
            arr = np.asarray(comp, dtype=np.float32)
            edge = float(np.abs(np.diff(arr, axis=1)).mean() + np.abs(np.diff(arr, axis=0)).mean())
            score = opaque * 0.02 + edge * 12.0
            if best_img is None or score > best_score:
                best_score = score
                best_img = comp
        assert best_img is not None
        return best_img


def safe_slug(name: str) -> str:
    nfd = unicodedata.normalize("NFD", name)
    ascii_ish = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn").replace("đ", "d").replace("Đ", "D")
    slug = re.sub(r"[^A-Za-z0-9]+", "_", ascii_ish).strip("_")
    return slug[:40] or "pack"


def render_pack_sheet(args_tuple: tuple[int, str, Path, Path]) -> dict:
    index, pack_name, pack_dir, out_dir = args_tuple
    files = sorted(
        (p for p in pack_dir.iterdir() if p.is_file() and p.suffix.lower() in STICKER_EXTS),
        key=lambda p: p.name.lower(),
    )
    cols = 5 if len(files) <= 25 else 6
    rows = max(1, math.ceil(len(files) / cols))
    cell_w, cell_h = 196, 224
    header_h = 48
    img_w = cols * cell_w
    img_h = header_h + rows * cell_h

    canvas = Image.new("RGB", (img_w, img_h), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, img_w, header_h], fill=(32, 62, 50))
    draw.text((14, 11), f"[{index:03d}] {pack_name} — {len(files)} stickers", fill=(255, 255, 255), font=FONT_HEADER)

    for idx, fpath in enumerate(files):
        r = idx // cols
        c = idx % cols
        x0 = c * cell_w
        y0 = header_h + r * cell_h
        draw.rectangle([x0, y0, x0 + cell_w - 1, y0 + cell_h - 1], outline=(218, 222, 220), width=1)

        im = pick_sharpest_frame(fpath)
        im.thumbnail((178, 178), Image.Resampling.LANCZOS)
        # If very tiny (<120px), upscale moderately for clearer reading of small captions
        if max(im.width, im.height) < 135:
            scale = min(176.0 / max(1, im.width), 176.0 / max(1, im.height))
            im = im.resize((round(im.width * scale), round(im.height * scale)), Image.Resampling.LANCZOS)

        px = x0 + (cell_w - im.width) // 2
        py = y0 + (186 - im.height) // 2 + 4
        canvas.paste(im, (px, py))

        label = fpath.name
        bbox = draw.textbbox((0, 0), label, font=FONT_LABEL)
        tw = bbox[2] - bbox[0]
        draw.rectangle([x0 + 1, y0 + 190, x0 + cell_w - 2, y0 + cell_h - 2], fill=(242, 245, 243))
        draw.text((x0 + (cell_w - tw) // 2, y0 + 195), label, fill=(22, 30, 26), font=FONT_LABEL)

    out_path = out_dir / f"{index:03d}_{safe_slug(pack_name)}.png"
    canvas.save(out_path, optimize=True)
    return {
        "index": index,
        "pack_name": pack_name,
        "sheet_path": str(out_path),
        "files": [f.name for f in files],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Render numbered contact sheets for curated sticker packs.")
    parser.add_argument("--packs-dir", type=Path, default=DEFAULT_PACKS_DIR)
    parser.add_argument("--curated", type=Path, default=DEFAULT_CURATED_LIST)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--batches", type=int, default=8)
    args = parser.parse_args()

    curated_names = [
        unicodedata.normalize("NFC", line.strip())
        for line in args.curated.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    disk = {unicodedata.normalize("NFC", d.name).lower(): d for d in args.packs_dir.iterdir() if d.is_dir()}
    missing = [n for n in curated_names if n.lower() not in disk]
    if missing:
        raise SystemExit(f"Missing packs on disk: {missing}")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    jobs = [(i, disk[n.lower()].name, disk[n.lower()], args.out_dir) for i, n in enumerate(curated_names)]

    with ThreadPoolExecutor(max_workers=8) as pool:
        manifest = list(pool.map(render_pack_sheet, jobs))

    manifest_path = args.out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # Evenly shard across N batch manifest files for parallel vision annotators
    total = len(manifest)
    q, rem = divmod(total, args.batches)
    cursor = 0
    for b in range(1, args.batches + 1):
        size = q + (1 if b <= rem else 0)
        part = manifest[cursor : cursor + size]
        cursor += size
        (args.out_dir / f"batch_{b}.json").write_text(
            json.dumps(part, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        cnt_files = sum(len(x["files"]) for x in part)
        print(f"batch_{b}: {len(part)} packs, {cnt_files} stickers", flush=True)

    print(f"Rendered {len(manifest)} contact sheets ({sum(len(x['files']) for x in manifest)} stickers) -> {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
