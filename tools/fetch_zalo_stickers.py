"""Fetch public Zalo sticker packs as animated GIFs (from spritesheets) and 360px PNGs.

Requires Pillow 12+. Downloaded assets are for personal local import only.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import io
import json
from pathlib import Path
import re
import struct
import threading
import time
import urllib.error
import urllib.request
import zipfile

from PIL import Image

CATALOG_URL = "https://stickers.zaloapp.com/sticker"
PACK_URL = "https://stickers.zaloapp.com/cate-stickers?cid={cid}"
SPRITE_URL = "https://zalo-api.zadn.vn/api/emoticon/sprite?eid={eid}&size=130&version={ver}"
STATIC_URL = "https://zalo-api.zadn.vn/api/emoticon/sticker/webpc?eid={eid}&size=360&version={ver}"

DEFAULT_OUT = Path(r"C:\Users\lightknight\Downloads\Zalo-Sticker-Packs")
DEFAULT_ZIP = Path(r"C:\Users\lightknight\Downloads\Zalo-Sticker-Packs.zip")
HEADERS = {"User-Agent": "Mozilla/5.0", "Accept-Encoding": "gzip"}
INVALID_CHARS = re.compile(r'[<>:"/\\|?*]')
EID_RE = re.compile(r"eid=(\d+)")
VER_RE = re.compile(r"version=(\d+)")


def fetch_bytes(url: str, retries: int = 3, timeout: int = 20) -> bytes:
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip" or raw[:2] == b"\x1f\x8b":
                    raw = gzip.decompress(raw)
                return raw
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            last_err = err
            if attempt + 1 < retries:
                time.sleep(0.5 * (attempt + 1))
    assert last_err is not None
    raise last_err


def sanitize_folder_name(name: str, used: set[str], pack_id: str) -> str:
    cleaned = INVALID_CHARS.sub("-", name.strip()).rstrip(". ").strip()
    if not cleaned:
        cleaned = f"Zalo-{pack_id[:8]}"
    candidate = cleaned
    if candidate.lower() in used:
        candidate = f"{cleaned} ({pack_id[:6]})"
    used.add(candidate.lower())
    return candidate


def extract_sprite_frames(sheet: Image.Image) -> list[Image.Image]:
    w, h = sheet.size
    if h <= 0 or w <= 0:
        return []
    if w >= 2 * h and w % h == 0:
        return [sheet.crop((i * h, 0, (i + 1) * h, h)) for i in range(w // h)]
    if w % 130 == 0 and h % 130 == 0 and (w > 130 or h > 130):
        cells: list[Image.Image] = []
        for row in range(h // 130):
            for col in range(w // 130):
                cells.append(sheet.crop((col * 130, row * 130, (col + 1) * 130, (row + 1) * 130)))
        while cells and cells[-1].getchannel("A").getextrema()[1] == 0:
            cells.pop()
        if len(cells) >= 2:
            return cells
    return [sheet]


def to_gif_frame(rgba: Image.Image) -> Image.Image:
    indexed = rgba.convert("RGB").quantize(
        colors=240,
        method=Image.Quantize.MEDIANCUT,
        dither=Image.Dither.NONE,
    )
    palette = indexed.getpalette() or []
    if len(palette) < 768:
        palette = palette + [0] * (768 - len(palette))
    indexed.putpalette(palette)
    transparent = rgba.getchannel("A").point(lambda alpha: 255 if alpha < 128 else 0)
    indexed.paste(255, mask=transparent)
    return indexed


def _parse_single_frame_gif(raw: bytes) -> tuple[bytes, bytes, bytes]:
    """Extract (768-byte color table, 10-byte image descriptor, LZW block) from a 1-frame GIF."""
    if raw[:6] not in (b"GIF87a", b"GIF89a") or len(raw) < 13:
        raise ValueError("Invalid single-frame GIF header")
    packed = raw[10]
    pos = 13
    gct = b""
    if packed & 0x80:
        gct_size = 3 * (1 << ((packed & 0x07) + 1))
        gct = raw[pos : pos + gct_size]
        pos += gct_size
    img_desc = b""
    lct = b""
    lzw_data = b""
    while pos < len(raw):
        intro = raw[pos]
        if intro == 0x3B:
            break
        if intro == 0x21:
            pos += 2
            while pos < len(raw):
                sz = raw[pos]
                pos += 1
                if sz == 0:
                    break
                pos += sz
        elif intro == 0x2C:
            img_desc = raw[pos : pos + 10]
            lp = raw[pos + 9]
            pos += 10
            if lp & 0x80:
                lct_size = 3 * (1 << ((lp & 0x07) + 1))
                lct = raw[pos : pos + lct_size]
                pos += lct_size
            lzw_start = pos
            pos += 1  # LZW minimum code size
            while pos < len(raw):
                sz = raw[pos]
                pos += 1
                if sz == 0:
                    break
                pos += sz
            lzw_data = raw[lzw_start:pos]
        else:
            raise ValueError(f"Unexpected GIF block introducer 0x{intro:02x}")
    table = lct or gct
    if not img_desc or not lzw_data or not table:
        raise ValueError("Missing image data in single-frame GIF")
    if len(table) < 768:
        table = table + b"\x00" * (768 - len(table))
    return table[:768], img_desc, lzw_data


def validate_gif_stream(data: bytes) -> bool:
    """Verify binary GIF89a block structure from header to trailer 0x3B."""
    if len(data) < 14 or data[:6] != b"GIF89a":
        return False
    packed = data[10]
    pos = 13
    if packed & 0x80:
        pos += 3 * (1 << ((packed & 0x07) + 1))
    frames = 0
    while pos < len(data):
        intro = data[pos]
        if intro == 0x3B:
            return frames >= 2 and pos == len(data) - 1
        if intro == 0x21:
            pos += 2
            if pos > len(data):
                return False
            while pos < len(data):
                sz = data[pos]
                pos += 1
                if sz == 0:
                    break
                pos += sz
        elif intro == 0x2C:
            if pos + 10 > len(data):
                return False
            frames += 1
            lp = data[pos + 9]
            pos += 10
            if lp & 0x80:
                pos += 3 * (1 << ((lp & 0x07) + 1))
            if pos >= len(data):
                return False
            pos += 1  # LZW minimum code size
            while pos < len(data):
                sz = data[pos]
                pos += 1
                if sz == 0:
                    break
                pos += sz
        else:
            return False
    return False


def encode_animated_gif(frames: list[Image.Image], delay_cs: int = 10) -> bytes:
    """Assemble a spec-compliant GIF89a animation directly from per-frame LZW streams.

    Avoids Pillow 12's multi-frame writer bug where all-transparent or solid-black frames
    with disposal=2 emit nested GIF89a headers mid-stream.
    """
    if len(frames) < 2:
        raise ValueError("Need at least 2 frames for animated GIF")
    encoded_frames: list[tuple[bytes, bytes, bytes]] = []
    for frame in frames:
        gf = to_gif_frame(frame)
        buf = io.BytesIO()
        gf.save(buf, format="GIF", transparency=255, optimize=False)
        encoded_frames.append(_parse_single_frame_gif(buf.getvalue()))

    w, h = frames[0].size
    gct0 = encoded_frames[0][0]
    out = bytearray()
    out += b"GIF89a"
    out += struct.pack("<HHBBB", w, h, 0xF7, 255, 0)
    out += gct0
    out += b"\x21\xFF\x0BNETSCAPE2.0\x03\x01\x00\x00\x00"

    for idx, (table, img_desc, lzw_data) in enumerate(encoded_frames):
        out += struct.pack("<BBBBHBB", 0x21, 0xF9, 0x04, 0x09, delay_cs, 255, 0x00)
        left, top, iw, ih, lp = struct.unpack("<xHHHHB", img_desc)
        if idx == 0 or table == gct0:
            out += struct.pack("<BHHHHB", 0x2C, left, top, iw, ih, lp & 0x40)
            out += lzw_data
        else:
            out += struct.pack("<BHHHHB", 0x2C, left, top, iw, ih, (lp & 0x40) | 0x87)
            out += table
            out += lzw_data

    out += b"\x3B"
    result = bytes(out)
    if not validate_gif_stream(result):
        raise ValueError("Generated invalid GIF89a stream")
    return result


def write_atomic(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(target)


def process_sticker(
    pack_dir: Path,
    pack_name: str,
    index: int,
    item: dict,
    force: bool,
) -> tuple[str, str, str | None]:
    stem = f"{index:02d}"
    gif_path = pack_dir / f"{stem}.gif"
    png_path = pack_dir / f"{stem}.png"
    if not force:
        if gif_path.is_file() and gif_path.stat().st_size > 0:
            return pack_name, "gif", None
        if png_path.is_file() and png_path.stat().st_size > 0:
            return pack_name, "png", None

    raw_url = item.get("url", "")
    eid_m = EID_RE.search(raw_url)
    if not eid_m:
        return pack_name, "error", f"{stem}: missing eid in {raw_url}"
    eid = eid_m.group(1)
    ver_m = VER_RE.search(raw_url)
    ver = ver_m.group(1) if ver_m else "2"

    try:
        try:
            sprite_bytes = fetch_bytes(SPRITE_URL.format(eid=eid, ver=ver))
            sheet = Image.open(io.BytesIO(sprite_bytes)).convert("RGBA")
            frames = extract_sprite_frames(sheet)
        except Exception:
            sprite_bytes = b""
            frames = []

        if len(frames) >= 2:
            gif_bytes = encode_animated_gif(frames)
            write_atomic(gif_path, gif_bytes)
            if png_path.is_file():
                png_path.unlink()
            return pack_name, "gif", None

        try:
            static_bytes = fetch_bytes(STATIC_URL.format(eid=eid, ver=ver))
            with Image.open(io.BytesIO(static_bytes)) as check_img:
                check_img.load()
            png_bytes = static_bytes
        except Exception:
            if not sprite_bytes:
                raise
            png_bytes = sprite_bytes
            with Image.open(io.BytesIO(png_bytes)) as check_img:
                check_img.load()

        write_atomic(png_path, png_bytes)
        if gif_path.is_file():
            gif_path.unlink()
        return pack_name, "png", None
    except Exception as exc:
        return pack_name, "error", f"{pack_name}/{stem} (eid={eid}): {exc}"


def build_zip(out_dir: Path, zip_path: Path) -> tuple[int, int]:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = zip_path.with_suffix(".zip.tmp")
    count = 0
    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_STORED) as zf:
        for pack_dir in sorted((p for p in out_dir.iterdir() if p.is_dir()), key=lambda p: p.name.lower()):
            for file_path in sorted(pack_dir.iterdir(), key=lambda p: p.name.lower()):
                if file_path.is_file() and file_path.suffix.lower() in (".gif", ".png"):
                    zf.write(file_path, arcname=f"{pack_dir.name}/{file_path.name}")
                    count += 1
    tmp_zip.replace(zip_path)
    return count, zip_path.stat().st_size


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch public Zalo sticker packs (GIF + 360px PNG).")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--zip", type=Path, default=None)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    out_dir: Path = args.out
    out_dir.mkdir(parents=True, exist_ok=True)

    print("Fetching Zalo sticker catalog...", flush=True)
    catalog = json.loads(fetch_bytes(CATALOG_URL).decode("utf-8", "replace"))["value"]
    unique: dict[str, dict] = {}
    for section in ("hot", "popular", "event", "promote", "all"):
        for pack in catalog.get(section, []):
            unique.setdefault(pack["id"], pack)
    packs = list(unique.values())
    print(f"Found {len(packs)} unique packs. Fetching pack item lists...", flush=True)

    used_names: set[str] = set()
    pack_specs: list[tuple[dict, str, list[dict]]] = []

    def load_pack(pack: dict) -> tuple[dict, list[dict]]:
        raw = fetch_bytes(PACK_URL.format(cid=pack["id"]))
        return pack, json.loads(raw.decode("utf-8", "replace")).get("value", [])

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        pack_results = list(pool.map(load_pack, packs))

    tasks: list[tuple[Path, str, int, dict]] = []
    pack_stats: dict[str, dict] = {}
    for pack, items in pack_results:
        folder_name = sanitize_folder_name(pack["name"], used_names, pack["id"])
        pack_dir = out_dir / folder_name
        pack_dir.mkdir(parents=True, exist_ok=True)
        pack_specs.append((pack, folder_name, items))
        pack_stats[folder_name] = {
            "id": pack["id"],
            "name": pack["name"],
            "folder": folder_name,
            "expected": len(items),
            "gif": 0,
            "png": 0,
            "errors": 0,
        }
        for idx, item in enumerate(items, 1):
            tasks.append((pack_dir, folder_name, idx, item))

    print(f"Downloading/converting {len(tasks)} stickers across {len(pack_specs)} packs with {args.workers} workers...", flush=True)
    lock = threading.Lock()
    done = 0
    total_gif = 0
    total_png = 0
    errors: list[str] = []
    started = time.time()

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [
            pool.submit(process_sticker, pack_dir, folder_name, idx, item, args.force)
            for pack_dir, folder_name, idx, item in tasks
        ]
        for fut in as_completed(futures):
            folder_name, kind, err = fut.result()
            with lock:
                done += 1
                if kind == "gif":
                    total_gif += 1
                    pack_stats[folder_name]["gif"] += 1
                elif kind == "png":
                    total_png += 1
                    pack_stats[folder_name]["png"] += 1
                else:
                    pack_stats[folder_name]["errors"] += 1
                    if err:
                        errors.append(err)
                if done % 250 == 0 or done == len(tasks):
                    elapsed = time.time() - started
                    print(
                        f"Progress: {done}/{len(tasks)} ({total_gif} gif, {total_png} png, {len(errors)} err) in {elapsed:.1f}s",
                        flush=True,
                    )

    summary = {
        "totalPacks": len(pack_specs),
        "totalStickers": len(tasks),
        "gifCount": total_gif,
        "pngCount": total_png,
        "errorCount": len(errors),
        "errors": errors,
        "packs": list(pack_stats.values()),
    }
    (out_dir / "catalog.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Catalog written to {out_dir / 'catalog.json'}", flush=True)

    if args.zip is not None:
        zipped_count, zip_size = build_zip(out_dir, args.zip)
        print(f"ZIP written to {args.zip}: {zipped_count} files, {zip_size / (1024 * 1024):.2f} MiB", flush=True)

    return 1 if errors and (len(errors) / max(1, len(tasks)) > 0.05) else 0


if __name__ == "__main__":
    raise SystemExit(main())
