"""Optional offline OCR tagger for downloaded Zalo sticker packs.

Scans caption text inside sticker PNG/GIF frames with RapidOCR, matches against a
curated Vietnamese/English chat lexicon to suppress noisy OCR artifacts, writes per-pack
``tags.json`` files compatible with Sticker Keyboard, and optionally rebuilds a ZIP archive.

Requires Pillow 12+, numpy, and rapidocr_onnxruntime.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
import time
import unicodedata
import zipfile

import numpy as np
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

DEFAULT_PACKS_DIR = Path(r"C:\Users\lightknight\Downloads\Zalo-Sticker-Packs")
STICKER_EXTS = {".png", ".gif", ".webp"}

# Canonical chat phrases -> normalized folded match patterns + emitted tags/emoji.
PHRASE_LEXICON: list[tuple[list[str], list[str]]] = [
    (["xin chao", "chao ban", "chao ba con"], ["xin chào", "chào", "👋"]),
    (["hello"], ["hello", "chào", "👋"]),
    (["hi hi", "hihi"], ["hihi", "cười", "😂"]),
    (["bye bye", "bye"], ["bye", "tạm biệt", "👋"]),
    (["tam biet"], ["tạm biệt", "bye", "👋"]),
    (["cam on nhieu", "cam on"], ["cảm ơn", "cám ơn", "🙏"]),
    (["thank you", "thanks"], ["thank you", "cảm ơn", "🙏"]),
    (["xin loi"], ["xin lỗi", "sorry", "🙇"]),
    (["sorry"], ["sorry", "xin lỗi", "🙇"]),
    (["ngu ngon", "chuc ngu ngon", "di ngu", "buon ngu"], ["ngủ ngon", "buồn ngủ", "😴", "🌙"]),
    (["good night"], ["good night", "ngủ ngon", "😴", "🌙"]),
    (["an com chua", "doi qua", "them an"], ["ăn cơm", "đói", "😋"]),
    (["ca phe hok", "ca phe"], ["cà phê", "cafe", "☕"]),
    (["mlem"], ["ngon", "mlem", "😋"]),
    (["lam quen nha", "lam quen"], ["làm quen", "chào", "👋"]),
    (["khong"], ["không", "no", "🙅"]),
    (["ok", "duoc roi", "dong y"], ["ok", "đồng ý", "👍"]),
    (["yes"], ["yes", "ok", "👍"]),
    (["yeu qua", "yeu", "thuong"], ["yêu", "thương", "❤️", "🥰"]),
    (["love you", "love"], ["love", "yêu", "❤️"]),
    (["nho qua"], ["nhớ quá", "nhớ", "🥺"]),
    (["trom via", "trom viaa"], ["trộm vía", "🙏"]),
    (["pha san roi", "pha san", "het tien"], ["phá sản", "hết tiền", "💸"]),
    (["co len"], ["cố lên", "💪"]),
    (["chuc mung", "sinh nhat"], ["chúc mừng", "🎉"]),
    (["vui qua", "thich qua", "thich quaa"], ["vui quá", "thích", "😄", "🎉"]),
    (["cuoi xiu", "haha"], ["haha", "cười", "😂"]),
    (["buon qua", "khoc"], ["buồn", "khóc", "😢", "😭"]),
    (["gian roi", "cau kinh"], ["giận", "cáu", "😡"]),
    (["met qua", "di lam", "deadline"], ["mệt", "đi làm", "😫"]),
    (["chan qua", "chan"], ["chán", "😐"]),
    (["o kia"], ["ủa", "ơ kìa", "😮"]),
    (["biet roi kho lam", "biet roi", "kho lam"], ["biết rồi", "khổ lắm", "😅"]),
    (["nhuong em"], ["nhường em"]),
    (["ta giun"], ["run", "sợ", "😨"]),
    (["nong the", "nong qua"], ["nóng", "🥵"]),
    (["miss you"], ["nhớ", "miss you", "🥺"]),
    (["waiting", "cho chut", "doi xiu"], ["chờ", "đợi"]),
]

_OCR_ENGINE: RapidOCR | None = None


def fold_text(text: str) -> str:
    nfc = unicodedata.normalize("NFC", text).lower().strip()
    nfd = unicodedata.normalize("NFD", nfc)
    stripped = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    folded = stripped.replace("đ", "d")
    folded = re.sub(r"[^a-z0-9\s]", " ", folded)
    return re.sub(r"\s+", " ", folded).strip()


def match_ocr_lines(raw_lines: list[str]) -> list[str]:
    joined = fold_text(" ".join(raw_lines))
    candidates = [fold_text(line) for line in raw_lines]
    if joined:
        candidates.append(joined)
    candidates = [c for c in candidates if len(c) >= 2]
    if not candidates:
        return []

    tags: list[str] = []
    seen: set[str] = set()

    def add_tag(tag: str) -> None:
        if tag not in seen:
            seen.add(tag)
            tags.append(tag)

    for patterns, emitted in PHRASE_LEXICON:
        matched = False
        for pat in patterns:
            if len(pat) <= 3:
                pat_re = re.compile(rf"(?:^|\s){re.escape(pat)}(?:$|\s)")
                if any(pat_re.search(c) for c in candidates):
                    matched = True
                    break
            else:
                for cand in candidates:
                    if re.search(rf"(?:^|\s){re.escape(pat)}(?:$|\s)", cand):
                        matched = True
                        break
                    if abs(len(cand) - len(pat)) <= 3 and len(cand) >= 5:
                        if SequenceMatcher(None, cand, pat).ratio() >= 0.86:
                            matched = True
                            break
                if matched:
                    break
        if matched:
            for item in emitted:
                add_tag(item)
    return tags


def _init_worker() -> None:
    global _OCR_ENGINE
    _OCR_ENGINE = RapidOCR(intra_op_num_threads=1, inter_op_num_threads=1)


def _scan_sticker(path_str: str) -> tuple[str, list[str], list[str]]:
    assert _OCR_ENGINE is not None
    path = Path(path_str)
    lines: list[str] = []
    seen_lines: set[str] = set()
    try:
        with Image.open(path) as im:
            n_frames = getattr(im, "n_frames", 1)
            indices = [0] if n_frames <= 1 else sorted({0, n_frames // 2, n_frames - 1})
            for fi in indices:
                im.seek(fi)
                rgba = im.convert("RGBA")
                bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
                comp = Image.alpha_composite(bg, rgba).convert("RGB")
                if comp.width < 260:
                    comp = comp.resize((comp.width * 2, comp.height * 2), Image.Resampling.BICUBIC)
                res, _ = _OCR_ENGINE(np.array(comp))
                if not res:
                    continue
                for _, text, score in res:
                    if float(score) >= 0.65:
                        cleaned = text.strip()
                        key = fold_text(cleaned)
                        if cleaned and key not in seen_lines:
                            seen_lines.add(key)
                            lines.append(cleaned)
    except Exception:
        return path_str, [], []
    return path_str, lines, match_ocr_lines(lines)


def build_zip(packs_dir: Path, zip_path: Path) -> tuple[int, int]:
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_zip = zip_path.with_suffix(".zip.tmp")
    count = 0
    with zipfile.ZipFile(tmp_zip, "w", compression=zipfile.ZIP_STORED) as zf:
        for pack_dir in sorted((p for p in packs_dir.iterdir() if p.is_dir()), key=lambda p: p.name.lower()):
            for file_path in sorted(pack_dir.iterdir(), key=lambda p: p.name.lower()):
                if not file_path.is_file():
                    continue
                if file_path.suffix.lower() in STICKER_EXTS or file_path.name.lower() == "tags.json":
                    zf.write(file_path, arcname=f"{pack_dir.name}/{file_path.name}")
                    count += 1
    tmp_zip.replace(zip_path)
    return count, zip_path.stat().st_size


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate per-sticker tags.json via offline RapidOCR.")
    parser.add_argument("--dir", type=Path, default=DEFAULT_PACKS_DIR)
    parser.add_argument("--packs", nargs="*", default=None, help="Optional folder names to scan.")
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--zip", type=Path, default=None, help="Optional output ZIP including tags.json.")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    root: Path = args.dir
    if not root.is_dir():
        raise SystemExit(f"Directory not found: {root}")

    selected_names = {p.strip().lower() for p in args.packs} if args.packs else None
    pack_dirs = [
        p
        for p in sorted((d for d in root.iterdir() if d.is_dir()), key=lambda d: d.name.lower())
        if selected_names is None or p.name.lower() in selected_names
    ]
    tasks: list[str] = []
    for pack_dir in pack_dirs:
        for file_path in sorted(pack_dir.iterdir(), key=lambda f: f.name.lower()):
            if file_path.is_file() and file_path.suffix.lower() in STICKER_EXTS:
                tasks.append(str(file_path))

    print(f"Scanning {len(tasks)} stickers across {len(pack_dirs)} packs with {args.workers} workers...", flush=True)
    started = time.time()
    by_pack: dict[Path, dict[str, list[str]]] = {}
    tagged_count = 0

    with ProcessPoolExecutor(max_workers=max(1, args.workers), initializer=_init_worker) as pool:
        for idx, (path_str, raw_lines, matched_tags) in enumerate(pool.map(_scan_sticker, tasks, chunksize=4), 1):
            if matched_tags:
                p = Path(path_str)
                by_pack.setdefault(p.parent, {})[p.name] = matched_tags
                tagged_count += 1
                if args.dry_run:
                    print(f"  {p.parent.name}/{p.name}: {matched_tags} (ocr={raw_lines})", flush=True)
            if idx % 200 == 0 or idx == len(tasks):
                print(
                    f"Progress: {idx}/{len(tasks)} ({tagged_count} tagged) in {time.time() - started:.1f}s",
                    flush=True,
                )

    if not args.dry_run:
        written = 0
        for pack_dir, mapping in by_pack.items():
            out_file = pack_dir / "tags.json"
            out_file.write_text(json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8")
            written += 1
        print(f"Wrote tags.json for {written} packs ({tagged_count} tagged stickers).", flush=True)
        if args.zip is not None:
            zipped, zbytes = build_zip(root, args.zip)
            print(f"ZIP written to {args.zip}: {zipped} files ({zbytes / (1024 * 1024):.2f} MiB).", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
