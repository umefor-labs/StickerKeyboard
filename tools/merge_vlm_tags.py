"""Validate, normalize, merge, audit, and package parallel vision annotations into tags.json & ZIPs."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
import re
import unicodedata
import zipfile

from PIL import Image, ImageDraw, ImageFont

import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_pack_sheets import pick_sharpest_frame, load_font

DEFAULT_MANIFEST = Path(
    r"C:\Users\lightknight\.gemini\antigravity\brain\13171fde-4b04-48db-80ae-df604cbc1b44\scratch\pack_sheets\manifest.json"
)
DEFAULT_BATCH_DIR = Path(
    r"C:\Users\lightknight\.gemini\antigravity\brain\13171fde-4b04-48db-80ae-df604cbc1b44\scratch\vlm_tags"
)
DEFAULT_PACKS_DIR = Path(r"C:\Users\lightknight\Downloads\Zalo-Sticker-Packs")
DEFAULT_TAGS_ZIP = Path(r"C:\Users\lightknight\Downloads\Zalo-Sticker-Tags.zip")
DEFAULT_FULL_ZIP = Path(r"C:\Users\lightknight\Downloads\Zalo-Sticker-Packs.zip")
DEFAULT_AUDIT_IMG = Path(
    r"C:\Users\lightknight\.gemini\antigravity\brain\13171fde-4b04-48db-80ae-df604cbc1b44\scratch\qa-062-vlm-tag-audit.png"
)
STICKER_EXTS = {".png", ".gif", ".webp"}
WATERMARKS = {"360mobi", "360mobl", "zma2018", "zalo", "zagoo", "stony mobi", "line"}


def fold_ascii(text: str) -> str:
    nfd = unicodedata.normalize("NFD", unicodedata.normalize("NFC", text).lower())
    stripped = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return stripped.replace("đ", "d")


def is_emoji_or_symbol(tag: str) -> bool:
    return not any(ch.isalnum() for ch in tag)


def clean_tag(raw: str) -> str | None:
    if not isinstance(raw, str):
        return None
    t = unicodedata.normalize("NFC", raw).strip().lower()
    t = re.sub(r"\s+", " ", t)
    if not t:
        return None
    if t.startswith("_mode"):
        return None
    if fold_ascii(t) in WATERMARKS:
        return None
    # Remove trailing punctuation except emoji symbols
    if any(ch.isalnum() for ch in t):
        t = t.strip(".,!?;:\"'~-_()[]{}*/\\|<>•·")
        t = re.sub(r"\s+", " ", t).strip()
    if not t:
        return None
    return t[:60]


def normalize_tag_list(raw_tags: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    over_4_words: list[str] = []

    for raw in raw_tags:
        t = clean_tag(raw)
        if t is None:
            continue
        key = t.lower()
        if key in seen:
            continue
        words = t.split() if any(ch.isalnum() for ch in t) else [t]
        if len(words) > 4:
            over_4_words.append(t)
            continue
        seen.add(key)
        cleaned.append(t)
        if len(cleaned) >= 16:
            break

    # Backfill if filtering >4 words left fewer than 4 tags
    for t in over_4_words:
        if len(cleaned) >= 4:
            break
        short = " ".join(t.split()[-4:])
        key = short.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(short)

    return cleaned[:16]


def build_tags_zip(packs_dir: Path, zip_path: Path) -> tuple[int, int]:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = zip_path.with_suffix(".zip.tmp")
    count = 0
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for pack_dir in sorted((p for p in packs_dir.iterdir() if p.is_dir()), key=lambda p: p.name.lower()):
            tags_file = pack_dir / "tags.json"
            if tags_file.is_file():
                zf.write(tags_file, arcname=f"{pack_dir.name}/tags.json")
                count += 1
    tmp.replace(zip_path)
    return count, zip_path.stat().st_size


def build_full_zip(packs_dir: Path, zip_path: Path) -> tuple[int, int]:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = zip_path.with_suffix(".zip.tmp")
    count = 0
    with zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_STORED) as zf:
        for pack_dir in sorted((p for p in packs_dir.iterdir() if p.is_dir()), key=lambda p: p.name.lower()):
            for file_path in sorted(pack_dir.iterdir(), key=lambda p: p.name.lower()):
                if not file_path.is_file():
                    continue
                if file_path.suffix.lower() in STICKER_EXTS or file_path.name.lower() == "tags.json":
                    zf.write(file_path, arcname=f"{pack_dir.name}/{file_path.name}")
                    count += 1
    tmp.replace(zip_path)
    return count, zip_path.stat().st_size


def render_audit_sheet(samples: list[tuple[str, str, Path, list[str]]], out_path: Path) -> None:
    font_title = load_font(16, bold=True)
    font_body = load_font(15, bold=False)
    row_h = 128
    img_w = 1080
    img_h = 46 + len(samples) * row_h
    canvas = Image.new("RGB", (img_w, img_h), (255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, img_w, 46], fill=(32, 62, 50))
    draw.text((14, 12), f"VLM Tag Audit — {len(samples)} random stickers across batches", fill=(255, 255, 255), font=font_title)

    for idx, (pack_name, fname, fpath, tags) in enumerate(samples):
        y0 = 46 + idx * row_h
        draw.rectangle([0, y0, img_w - 1, y0 + row_h - 1], outline=(224, 228, 226), width=1)
        im = pick_sharpest_frame(fpath)
        im.thumbnail((112, 112), Image.Resampling.LANCZOS)
        canvas.paste(im, (10 + (116 - im.width) // 2, y0 + (row_h - im.height) // 2))
        draw.text((138, y0 + 12), f"[{idx+1:02d}] {pack_name} / {fname}", fill=(24, 48, 38), font=font_title)
        joined = ", ".join(tags)
        # Wrap neatly into 2 lines around 75 chars
        line1 = joined
        line2 = ""
        if len(joined) > 82:
            split_at = joined.rfind(", ", 0, 82)
            if split_at > 20:
                line1 = joined[:split_at]
                line2 = joined[split_at + 2 :]
        draw.text((138, y0 + 44), line1, fill=(40, 44, 42), font=font_body)
        if line2:
            draw.text((138, y0 + 72), line2[:96], fill=(40, 44, 42), font=font_body)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, optimize=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Merge & verify batch vision annotations and rebuild ZIPs.")
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--batch-dir", type=Path, default=DEFAULT_BATCH_DIR)
    parser.add_argument("--packs-dir", type=Path, default=DEFAULT_PACKS_DIR)
    parser.add_argument("--tags-zip", type=Path, default=DEFAULT_TAGS_ZIP)
    parser.add_argument("--full-zip", type=Path, default=DEFAULT_FULL_ZIP)
    parser.add_argument("--audit-img", type=Path, default=DEFAULT_AUDIT_IMG)
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    expected_packs: dict[str, list[str]] = {entry["pack_name"]: list(entry["files"]) for entry in manifest}

    merged: dict[str, dict[str, list[str]]] = {}
    batch_sources: list[tuple[int, str, str, list[str]]] = []

    for b in range(1, 9):
        bpath = args.batch_dir / f"batch_{b}.json"
        if not bpath.is_file():
            raise SystemExit(f"Missing batch file: {bpath}")
        raw = json.loads(bpath.read_text(encoding="utf-8"))
        for pack_name, file_map in raw.items():
            target = merged.setdefault(pack_name, {})
            for fname, tag_list in file_map.items():
                cleaned = normalize_tag_list(tag_list)
                target[fname] = cleaned
                batch_sources.append((b, pack_name, fname, cleaned))

    missing_packs = [p for p in expected_packs if p not in merged]
    extra_packs = [p for p in merged if p not in expected_packs]
    if missing_packs or extra_packs:
        raise SystemExit(f"Pack mismatch! missing={missing_packs}, extra={extra_packs}")

    missing_files: list[str] = []
    extra_files: list[str] = []
    too_few: list[tuple[str, str, int]] = []
    unique_phrases: set[str] = set()
    freq: dict[str, int] = {}
    total_stickers = 0
    total_tag_refs = 0

    for pack_name, files in expected_packs.items():
        got_map = merged[pack_name]
        exp_set = set(files)
        got_set = set(got_map.keys())
        for mf in sorted(exp_set - got_set):
            missing_files.append(f"{pack_name}/{mf}")
        for ef in sorted(got_set - exp_set):
            extra_files.append(f"{pack_name}/{ef}")
        for f in files:
            if f not in got_map:
                continue
            tags = got_map[f]
            total_stickers += 1
            total_tag_refs += len(tags)
            if len(tags) < 4:
                too_few.append((pack_name, f, len(tags)))
            for t in tags:
                unique_phrases.add(t)
                freq[t] = freq.get(t, 0) + 1

    if missing_files or extra_files or too_few:
        raise SystemExit(
            f"Validation error! missing_files={missing_files[:20]} ({len(missing_files)}), "
            f"extra_files={extra_files[:10]}, too_few(<4)={too_few[:10]}"
        )

    print(
        f"VALIDATION PASSED: {len(expected_packs)}/{len(expected_packs)} packs, "
        f"{total_stickers}/{total_stickers} stickers, 0 missing, 0 extra, 0 <4-tag items."
    )
    print(f"Tag stats: {len(unique_phrases)} unique tags, avg {total_tag_refs / max(1, total_stickers):.2f} tags/sticker")
    print("Top 30 triggers:", sorted(freq.items(), key=lambda kv: -kv[1])[:30])

    # Write _mode: replace tags.json per pack
    for pack_name, files in expected_packs.items():
        pack_dir = args.packs_dir / pack_name
        assert pack_dir.is_dir(), pack_dir
        out_obj: dict[str, object] = {"_mode": "replace"}
        for fname in sorted(files, key=lambda x: x.lower()):
            out_obj[fname] = merged[pack_name][fname]
        (pack_dir / "tags.json").write_text(json.dumps(out_obj, ensure_ascii=False, indent=2), encoding="utf-8")

    # Rebuild both ZIPs and verify CRC
    t_cnt, t_bytes = build_tags_zip(args.packs_dir, args.tags_zip)
    f_cnt, f_bytes = build_full_zip(args.packs_dir, args.full_zip)
    for zp in (args.tags_zip, args.full_zip):
        with zipfile.ZipFile(zp) as zf:
            bad = zf.testzip()
            assert bad is None, f"CRC error in {zp}: {bad}"
            names = zf.namelist()
            t_in_zip = [n for n in names if n.endswith("tags.json")]
            assert len(t_in_zip) == 116, len(t_in_zip)
    print(f"Tags ZIP CRC OK: {args.tags_zip} ({t_cnt} packs, {t_bytes / 1024:.1f} KiB)")
    print(f"Full ZIP CRC OK: {args.full_zip} ({f_cnt} entries, {f_bytes / (1024 * 1024):.2f} MiB)")

    # Pick 12 deterministic stratified random stickers across batches 1..8 (at least 1 from each batch)
    rng = random.Random(2026062)
    samples: list[tuple[str, str, Path, list[str]]] = []
    by_batch: dict[int, list[tuple[int, str, str, list[str]]]] = {}
    for item in batch_sources:
        by_batch.setdefault(item[0], []).append(item)
    pick_batches = [1, 2, 3, 4, 5, 6, 7, 8, 1, 3, 5, 8]
    used_keys: set[str] = set()
    for b in pick_batches:
        pool = by_batch[b]
        for _ in range(20):
            _, pn, fn, tags = rng.choice(pool)
            key = f"{pn}/{fn}"
            if key not in used_keys:
                used_keys.add(key)
                samples.append((pn, fn, args.packs_dir / pn / fn, tags))
                break
    render_audit_sheet(samples, args.audit_img)
    print(f"Saved audit image -> {args.audit_img}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
