"""Split 3x3 hand-drawn sticker sheets, remove white background safely (anti-leak),
add die-cut white border, optional crisp Vietnamese caption, and animate into WebP.
"""

from __future__ import annotations

import io
from math import cos, pi, sin
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
SHEETS_DIR = Path(__file__).resolve().parent / ".cache_default_packs/illustrated_sheets"
FONT_BOLD = Path(r"C:\Windows\Fonts\segoeuib.ttf")


def _find_split_indices(proj: np.ndarray, total_len: int, parts: int = 3) -> list[tuple[int, int]]:
    """Find cut valleys near 1/3 and 2/3 of width/height so overlapping bounds are avoided."""
    cuts = [0]
    for k in range(1, parts):
        center = int(total_len * k / parts)
        lo = max(1, center - total_len // 9)
        hi = min(total_len - 1, center + total_len // 9)
        window = proj[lo:hi]
        min_val = float(window.min())
        # Pick midpoint of the widest minimal-ink band in the search window
        candidates = np.where(window <= min_val + 1e-6)[0]
        if len(candidates) > 0:
            cut = lo + int(np.median(candidates))
        else:
            cut = center
        cuts.append(cut)
    cuts.append(total_len)
    return [(cuts[i], cuts[i + 1]) for i in range(parts)]


def _resolve_sheet_path(sheet_name: str) -> Path | None:
    p = SHEETS_DIR / sheet_name
    if p.is_file():
        return p
    stem = Path(sheet_name).stem
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        cand = SHEETS_DIR / f"{stem}{ext}"
        if cand.is_file():
            return cand
    return None


def split_sheet_3x3(sheet_path: Path) -> list[np.ndarray]:
    """Load a 3x3 sticker sheet (PNG/JPG/WebP) and return 9 tightly padded cell crops (BGR)."""
    if not sheet_path.is_file():
        raise FileNotFoundError(f"Cannot read sheet: {sheet_path}")
    pil_rgb = Image.open(sheet_path).convert("RGBA")
    white_bg = Image.new("RGBA", pil_rgb.size, (255, 255, 255, 255))
    composited = Image.alpha_composite(white_bg, pil_rgb).convert("RGB")
    bgr = cv2.cvtColor(np.array(composited), cv2.COLOR_RGB2BGR)
    h, w = bgr.shape[:2]
    # Ink density: how far pixels are from pure white (255,255,255)
    ink = (255.0 - bgr.min(axis=2)).clip(0, 255)
    ink[ink < 18] = 0
    row_proj = ink.mean(axis=1)
    col_proj = ink.mean(axis=0)
    y_spans = _find_split_indices(row_proj, h, 3)
    x_spans = _find_split_indices(col_proj, w, 3)

    cells: list[np.ndarray] = []
    for y0, y1 in y_spans:
        for x0, x1 in x_spans:
            crop = bgr[y0:y1, x0:x1].copy()
            # Pad with pure white so edge-touching ink can flood-fill cleanly from border
            padded = cv2.copyMakeBorder(crop, 16, 16, 16, 16, cv2.BORDER_CONSTANT, value=(255, 255, 255))
            cells.append(padded)
    return cells


def extract_sticker_rgba(cell_bgr: np.ndarray, border_px: int = 5) -> Image.Image:
    """Remove outer white background safely without leaking into white/cream fur,
    trim tightly, center on square canvas, and add crisp white die-cut sticker border.
    """
    h, w = cell_bgr.shape[:2]
    hsv = cv2.cvtColor(cell_bgr, cv2.COLOR_BGR2HSV)
    gray = cv2.cvtColor(cell_bgr, cv2.COLOR_BGR2GRAY)

    # Background candidate: bright & low saturation (near-white)
    near_white = (gray > 234) & (hsv[:, :, 1] < 24)
    # Strong outline/feature barrier: dark ink OR noticeably colored pixels
    barrier = ((gray < 188) | (hsv[:, :, 1] > 28)).astype(np.uint8) * 255
    # Close tiny 1-2px gaps in ink outline on a working copy for flood-fill barrier
    kernel_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
    closed_barrier = cv2.morphologyEx(barrier, cv2.MORPH_CLOSE, kernel_close)

    # Traversable white region for flood fill from border
    walkable = (near_white & (closed_barrier == 0)).astype(np.uint8)
    # Flood fill connected white component starting from a 1px white frame around image
    ff_mask = np.zeros((h + 2, w + 2), np.uint8)
    # Any pixel on the 1px outer border that is near_white starts flood-fill
    bg_mask = np.zeros((h, w), np.uint8)
    num_labels, labels = cv2.connectedComponents(walkable, connectivity=4)
    border_labels = set(np.unique(labels[0, :])) | set(np.unique(labels[-1, :])) | set(np.unique(labels[:, 0])) | set(np.unique(labels[:, -1]))
    border_labels.discard(0)
    for lbl in border_labels:
        bg_mask[labels == lbl] = 255

    # Foreground is inverse of outer background
    fg = (bg_mask == 0).astype(np.uint8)

    # Remove tiny isolated dust specks (< 35 px), keep main character + floating hearts/sparkles
    cc_n, cc_labels, cc_stats, _ = cv2.connectedComponentsWithStats(fg, connectivity=8)
    clean_fg = np.zeros_like(fg)
    for idx in range(1, cc_n):
        if cc_stats[idx, cv2.CC_STAT_AREA] >= 35:
            clean_fg[cc_labels == idx] = 1

    # Also strip subtle 1px bright fringe right outside the closed ink outline
    alpha = (clean_fg * 255).astype(np.uint8)
    # Soft anti-aliased edge
    alpha = cv2.GaussianBlur(alpha, (3, 3), 0.65)
    # Clamp interior solid and suppress faint halo
    alpha = np.where(alpha < 40, 0, np.where(alpha > 215, 255, alpha)).astype(np.uint8)

    # Crop tightly to non-transparent bounding box
    ys, xs = np.where(alpha > 20)
    if len(xs) == 0 or len(ys) == 0:
        raise ValueError("Empty sticker cell after background removal")
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    rgb = cv2.cvtColor(cell_bgr[y0:y1, x0:x1], cv2.COLOR_BGR2RGB)
    a_crop = alpha[y0:y1, x0:x1]

    # Decontaminate edge pixels slightly toward warm dark ink instead of white halo
    rgba = np.dstack([rgb, a_crop])
    pil_fg = Image.fromarray(rgba, mode="RGBA")

    # Place onto padded square high-res working canvas (360x360) for smooth animation & border
    work = 360
    pad_margin = 34 if border_px > 0 else 24
    inner_box = work - 2 * pad_margin
    scale_ratio = min(inner_box / pil_fg.width, inner_box / pil_fg.height)
    nw = max(1, int(round(pil_fg.width * scale_ratio)))
    nh = max(1, int(round(pil_fg.height * scale_ratio)))
    resized = pil_fg.resize((nw, nh), Image.Resampling.LANCZOS)

    canvas = Image.new("RGBA", (work, work), (0, 0, 0, 0))
    px = (work - nw) // 2
    py = (work - nh) // 2
    canvas.paste(resized, (px, py), resized)

    if border_px <= 0:
        return canvas

    # Add crisp die-cut white sticker border around silhouette
    arr = np.array(canvas)
    a_src = arr[:, :, 3]
    k_size = border_px * 2 + 1
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k_size, k_size))
    dilated = cv2.dilate((a_src > 90).astype(np.uint8) * 255, k)
    dilated = cv2.GaussianBlur(dilated, (3, 3), 0.7)
    border_layer = np.zeros_like(arr)
    border_layer[:, :, 0] = 255
    border_layer[:, :, 1] = 252
    border_layer[:, :, 2] = 247
    border_layer[:, :, 3] = dilated
    border_img = Image.fromarray(border_layer, mode="RGBA")
    out = Image.alpha_composite(border_img, canvas)
    return out


def _draw_heart(draw: ImageDraw.ImageDraw, x: float, y: float, r: float, color: str) -> None:
    pts = []
    for i in range(36):
        t = (i / 36.0) * 2 * pi
        dx = (sin(t) ** 3) * r
        dy = -(13 * cos(t) - 5 * cos(2 * t) - 2 * cos(3 * t) - cos(4 * t)) * r / 16.0
        pts.append((x + dx, y + dy))
    draw.polygon(pts, fill=color, outline="#FFFFFF", width=2)


def _draw_sparkle(draw: ImageDraw.ImageDraw, x: float, y: float, r: float, color: str) -> None:
    pts = [
        (x, y - r),
        (x + r * 0.28, y - r * 0.28),
        (x + r, y),
        (x + r * 0.28, y + r * 0.28),
        (x, y + r),
        (x - r * 0.28, y + r * 0.28),
        (x - r, y),
        (x - r * 0.28, y - r * 0.28),
    ]
    draw.polygon(pts, fill=color, outline="#FFFFFF", width=2)


def save_shared_palette_gif(
    frames_rgba: list[Image.Image],
    dst_path: Path,
    durations: int | list[int],
    colors: int = 95,
) -> None:
    """Save RGBA frames as a clean transparent animated GIF using a shared palette."""
    if not frames_rgba:
        raise ValueError(f"Empty frame list for {dst_path}")
    mid = frames_rgba[len(frames_rgba) // 2]
    m_rgb = Image.new("RGB", mid.size, (255, 255, 255))
    m_rgb.paste(mid, mask=mid.getchannel("A"))
    base_q = m_rgb.quantize(colors=colors, method=Image.Quantize.MEDIANCUT)
    pal = base_q.getpalette() or []
    if len(pal) < 768:
        pal = pal + [0] * (768 - len(pal))
    base_q.putpalette(pal)

    qframes: list[Image.Image] = []
    for rgba in frames_rgba:
        alpha = rgba.getchannel("A")
        rgb = Image.new("RGB", rgba.size, (255, 255, 255))
        rgb.paste(rgba, mask=alpha)
        qf = rgb.quantize(palette=base_q, dither=Image.Dither.NONE)
        qf.putpalette(pal)
        qf.paste(255, mask=alpha.point(lambda v: 255 if v < 110 else 0))
        qframes.append(qf)

    dst_path.parent.mkdir(parents=True, exist_ok=True)
    if len(qframes) == 1:
        qframes[0].save(dst_path, format="GIF", transparency=255, optimize=True)
    else:
        qframes[0].save(
            dst_path,
            format="GIF",
            save_all=True,
            append_images=qframes[1:],
            duration=durations,
            loop=0,
            transparency=255,
            disposal=2,
            optimize=True,
        )


def animate_sticker(
    base_rgba: Image.Image,
    anim_mode: str,
    dst_path: Path,
    caption: str | None = None,
    caption_bg: str = "#FF6B6B",
    out_size: int = 168,
    quality: int = 72,
) -> None:
    """Animate a 360x360 RGBA sticker with squash/stretch + emotion props into animated GIF."""
    work = base_rgba.width
    # If caption is provided, slightly lift character up to leave clean badge space at bottom
    if caption:
        shifted = Image.new("RGBA", (work, work), (0, 0, 0, 0))
        char_fit = base_rgba.resize((int(work * 0.82), int(work * 0.82)), Image.Resampling.LANCZOS)
        shifted.paste(char_fit, ((work - char_fit.width) // 2, 2), char_fit)
        src = shifted
    else:
        src = base_rgba

    font = ImageFont.truetype(str(FONT_BOLD), 36 if caption and len(caption) <= 10 else 32) if caption else None
    n_frames = 8
    frames: list[Image.Image] = []

    for step in range(n_frames):
        phase = step * (2 * pi / n_frames)
        sx, sy, rot, dx, dy = 1.0, 1.0, 0.0, 0.0, 0.0

        if anim_mode == "bounce_happy":
            s = sin(phase)
            sy = 1.0 + 0.055 * s
            sx = 1.0 - 0.045 * s
            dy = -abs(s) * 14.0
            rot = 3.0 * cos(phase)
        elif anim_mode == "love_float":
            s = sin(phase)
            sy = 1.0 + 0.035 * s
            sx = 1.0 - 0.025 * s
            dy = -6.0 * (1.0 - cos(phase))
            rot = 3.5 * sin(phase)
        elif anim_mode == "shake_laugh":
            s = sin(phase * 2)
            sy = 1.0 + 0.05 * abs(s)
            sx = 1.0 - 0.03 * abs(s)
            dx = 6.0 * sin(phase * 2)
            dy = -6.0 * abs(cos(phase))
            rot = 4.5 * sin(phase)
        elif anim_mode == "angry_vibrate":
            dx = 6.0 * (1 if step % 2 == 0 else -1)
            dy = 3.0 * (-1 if (step // 2) % 2 == 0 else 1)
            sx = 1.03 if step % 2 == 0 else 0.98
            sy = 0.98 if step % 2 == 0 else 1.03
        elif anim_mode == "cry_sway":
            dx = 5.0 * sin(phase)
            rot = 3.2 * sin(phase)
            sy = 1.0 - 0.035 * abs(cos(phase))
            sx = 1.0 + 0.025 * abs(cos(phase))
        elif anim_mode == "sleep_breathe":
            s = sin(phase)
            sx = 1.0 + 0.03 * s
            sy = 1.0 - 0.03 * s
            rot = 1.5 * sin(phase)

        # Anchor scale + rotation near bottom-center
        nw = max(1, int(round(work * sx)))
        nh = max(1, int(round(work * sy)))
        scaled = src.resize((nw, nh), Image.Resampling.BICUBIC)
        if abs(rot) > 0.1:
            scaled = scaled.rotate(rot, resample=Image.Resampling.BICUBIC, expand=False)

        frame = Image.new("RGBA", (work, work), (0, 0, 0, 0))
        px = (work - nw) // 2 + int(round(dx))
        py = (work - nh) - 10 + int(round(dy))
        frame.paste(scaled, (px, py), scaled)

        # Subtle emotion particle overlays
        d = ImageDraw.Draw(frame)
        t_prog = step / float(n_frames)
        if anim_mode == "love_float":
            _draw_heart(d, 58, 92 - 22 * sin(phase), 15, "#FF5D8F")
            _draw_heart(d, work - 54, 78 + 16 * cos(phase), 12, "#FF85A1")
        elif anim_mode == "bounce_happy":
            _draw_sparkle(d, 52, 74 - 12 * sin(phase), 14, "#FFD166")
            _draw_sparkle(d, work - 50, 84 + 12 * cos(phase), 12, "#70D6FF")
        elif anim_mode == "angry_vibrate":
            # Comic anger cross in top-right
            cx, cy = work - 58, 64 + (4 if step % 2 == 0 else -4)
            d.arc((cx - 18, cy - 18, cx - 2, cy - 2), 20, 100, fill="#FF4D4D", width=5)
            d.arc((cx + 2, cy - 18, cx + 18, cy - 2), 80, 160, fill="#FF4D4D", width=5)
            d.arc((cx - 18, cy + 2, cx - 2, cy + 18), 260, 340, fill="#FF4D4D", width=5)
            d.arc((cx + 2, cy + 2, cx + 18, cy + 18), 200, 280, fill="#FF4D4D", width=5)
        elif anim_mode == "sleep_breathe":
            z_font = ImageFont.truetype(str(FONT_BOLD), 28)
            zy = 88 - int(t_prog * 34)
            zx = work - 76 + int(sin(phase) * 8)
            d.text((zx, zy), "Zzz", font=z_font, fill="#6C63FF", stroke_width=4, stroke_fill="#FFFFFF", anchor="mm")

        # Optional crisp Vietnamese caption badge at bottom
        if caption and font is not None:
            pill = (28, work - 76, work - 28, work - 14)
            d.rounded_rectangle((pill[0] - 4, pill[1] - 4, pill[2] + 4, pill[3] + 4), radius=34, fill="#FFFFFF")
            d.rounded_rectangle(pill, radius=30, fill=caption_bg, outline="#2A2421", width=4)
            d.text(
                (work / 2, work - 45),
                caption,
                font=font,
                fill="#FFFFFF",
                stroke_width=4,
                stroke_fill="#2A2421",
                anchor="mm",
            )

        frames.append(frame.resize((out_size, out_size), Image.Resampling.LANCZOS))

    save_shared_palette_gif(frames, dst_path, durations=105, colors=95)


ILLUSTRATED_PACK_SPECS: list[dict[str, Any]] = [
    {
        "id": "mochi_cat",
        "name": "Mèo Mochi Mập",
        "items": [
            ("xin_chao", "Mèo chào bạn", "mochi_cat_sheet1.png", 0, "bounce_happy", ["mèo mochi", "xin chào", "chào", "hello", "👋"]),
            ("cuoi_xiu", "Mèo cười lăn lộn", "mochi_cat_sheet1.png", 1, "shake_laugh", ["mèo mochi", "cười xỉu", "haha", "hihi", "😂", "🤣"]),
            ("om_tim", "Mèo ôm tim", "mochi_cat_sheet1.png", 2, "love_float", ["mèo mochi", "yêu", "thả tim", "thương", "❤️"]),
            ("tang_hoa", "Mèo tặng hoa", "mochi_cat_sheet1.png", 3, "love_float", ["mèo mochi", "tặng hoa", "năn nỉ", "yêu", "🌸"]),
            ("khoc_loc", "Mèo khóc thác đổ", "mochi_cat_sheet1.png", 4, "cry_sway", ["mèo mochi", "khóc", "huhu", "buồn", "😭"]),
            ("doi_roi", "Mèo dỗi quay lưng", "mochi_cat_sheet1.png", 5, "angry_vibrate", ["mèo mochi", "dỗi", "giận", "cáu", "😤"]),
            ("xin_loi", "Mèo chắp tay xin lỗi", "mochi_cat_sheet1.png", 6, "cry_sway", ["mèo mochi", "xin lỗi", "sorry", "sr", "🙇"]),
            ("het_pin", "Mèo xỉu hết pin", "mochi_cat_sheet1.png", 7, "sleep_breathe", ["mèo mochi", "mệt", "hết pin", "oải", "😩"]),
            ("vui_mung", "Mèo ăn mừng", "mochi_cat_sheet1.png", 8, "bounce_happy", ["mèo mochi", "chúc mừng", "vui quá", "tuyệt vời", "🎉"]),
            ("tra_sua", "Mèo uống trà sữa", "mochi_cat_sheet2.png", 0, "bounce_happy", ["mèo mochi", "trà sữa", "ts", "thèm", "🧋"]),
            ("deadline", "Mèo chạy deadline", "mochi_cat_sheet2.png", 1, "angry_vibrate", ["mèo mochi", "deadline", "dl", "đi làm", "ot", "💻"]),
            ("ok_luon", "Mèo OK luôn", "mochi_cat_sheet2.png", 2, "bounce_happy", ["mèo mochi", "ok", "okela", "đồng ý", "👍"]),
            ("ngu_ngon", "Mèo ngủ say", "mochi_cat_sheet2.png", 3, "sleep_breathe", ["mèo mochi", "ngủ ngon", "buồn ngủ", "g9", "😴", "🌙"]),
            ("het_hon", "Mèo hết hồn", "mochi_cat_sheet2.png", 4, "shake_laugh", ["mèo mochi", "hết hồn", "sốc", "bất ngờ", "😱"]),
            ("an_mi", "Mèo ăn mì ngon", "mochi_cat_sheet2.png", 5, "bounce_happy", ["mèo mochi", "ăn cơm", "đói", "mì", "🍜"]),
            ("tam_biet", "Mèo tạm biệt", "mochi_cat_sheet2.png", 6, "bounce_happy", ["mèo mochi", "tạm biệt", "bye", "pp", "👋"]),
        ],
    },
    {
        "id": "sugar_bears",
        "name": "Gấu Kem Ngọt Ngào",
        "items": [
            ("om_chat", "Gấu ôm chặt", "sugar_bears_sheet1.png", 0, "love_float", ["gấu kem", "ôm", "ôm chặt", "yêu", "🤗"]),
            ("thom_ma", "Gấu thơm má", "sugar_bears_sheet1.png", 1, "love_float", ["gấu kem", "hôn", "thơm má", "yêu", "😘"]),
            ("tha_tim", "Gấu thả tim đôi", "sugar_bears_sheet1.png", 2, "love_float", ["gấu kem", "yêu", "thả tim", "thương", "❤️"]),
            ("an_ui", "Gấu xoa đầu an ủi", "sugar_bears_sheet1.png", 3, "love_float", ["gấu kem", "an ủi", "ngoan xinh yêu", "thương", "🥰"]),
            ("do_danh", "Gấu dỗ dành", "sugar_bears_sheet1.png", 4, "cry_sway", ["gấu kem", "dỗi", "đừng giận", "xin lỗi", "🥺"]),
            ("ngu_ngon", "Gấu ngủ ngon", "sugar_bears_sheet1.png", 5, "sleep_breathe", ["gấu kem", "ngủ ngon", "g9", "chúc ngủ ngon", "😴"]),
            ("chao_sang", "Gấu chào buổi sáng", "sugar_bears_sheet1.png", 6, "bounce_happy", ["gấu kem", "chào buổi sáng", "xin chào", "☀️"]),
            ("tang_hoa", "Gấu tặng hoa", "sugar_bears_sheet1.png", 7, "love_float", ["gấu kem", "tặng hoa", "yêu", "💐"]),
            ("nhay_vui", "Gấu nhảy vui", "sugar_bears_sheet1.png", 8, "bounce_happy", ["gấu kem", "vui", "quẩy", "chúc mừng", "🎶"]),
            ("cuoi_tit_mat", "Gấu cười tít mắt", "sugar_bears_sheet2.png", 0, "shake_laugh", ["gấu kem", "haha", "cười", "vui quá", "😂"]),
            ("ngai_ngung", "Gấu ngại ngùng", "sugar_bears_sheet2.png", 1, "love_float", ["gấu kem", "ngại", "ngượng", "😳"]),
            ("di_choi", "Gấu đi chơi", "sugar_bears_sheet2.png", 2, "bounce_happy", ["gấu kem", "đi chơi", "chill", "yêu", "💕"]),
            ("sinh_nhat", "Gấu mừng sinh nhật", "sugar_bears_sheet2.png", 3, "bounce_happy", ["gấu kem", "sinh nhật", "hpbd", "cmsn", "🎂"]),
            ("cong_nhau", "Gấu cõng nhau", "sugar_bears_sheet2.png", 4, "bounce_happy", ["gấu kem", "thương", "đi chơi", "🥰"]),
            ("an_banh", "Gấu ăn bánh chung", "sugar_bears_sheet2.png", 5, "love_float", ["gấu kem", "ăn", "ngon", "🍰"]),
            ("tam_biet", "Gấu tạm biệt", "sugar_bears_sheet2.png", 6, "bounce_happy", ["gấu kem", "tạm biệt", "bye", "pp", "👋"]),
        ],
    },
    {
        "id": "chubby_duck",
        "name": "Vịt Bông Lầy Lội",
        "items": [
            ("mat_do_cafe", "Vịt mặt đơ uống cafe", "chubby_duck_sheet1.png", 0, "sleep_breathe", ["vịt bông", "vô tri", "cà phê", "mặt đơ", "☕"]),
            ("hong_bien", "Vịt ăn dưa hóng biến", "chubby_duck_sheet1.png", 1, "bounce_happy", ["vịt bông", "hóng biến", "ăn dưa", "hóng drama", "🍉"]),
            ("cuoi_lan", "Vịt cười lăn lộn", "chubby_duck_sheet1.png", 2, "shake_laugh", ["vịt bông", "cười xỉu", "haha", "🤣", "😂"]),
            ("het_cuu", "Vịt xỉu hết cứu", "chubby_duck_sheet1.png", 3, "sleep_breathe", ["vịt bông", "hết cứu", "toang rồi", "bất lực", "💀"]),
            ("soc_nang", "Vịt sốc nặng", "chubby_duck_sheet1.png", 4, "shake_laugh", ["vịt bông", "sốc", "hết hồn", "trời ơi", "😱"]),
            ("xin_loi", "Vịt quỳ xin lỗi", "chubby_duck_sheet1.png", 5, "cry_sway", ["vịt bông", "xin lỗi", "năn nỉ", "sorry", "🙏"]),
            ("okela", "Vịt OK kép", "chubby_duck_sheet1.png", 6, "bounce_happy", ["vịt bông", "okela", "ok", "đồng ý", "👍"]),
            ("tuc_gian", "Vịt đập bàn cáu", "chubby_duck_sheet1.png", 7, "angry_vibrate", ["vịt bông", "giận", "cáu", "tức", "😡"]),
            ("che_nha", "Vịt chê không chịu", "chubby_duck_sheet1.png", 8, "angry_vibrate", ["vịt bông", "chê", "không chịu", "từ chối", "👎"]),
            ("ke_di", "Vịt nhún vai kệ đi", "chubby_duck_sheet2.png", 0, "sleep_breathe", ["vịt bông", "kệ", "mặc kệ", "bơ đi", "🤷"]),
            ("do_mo_hoi", "Vịt toát mồ hôi", "chubby_duck_sheet2.png", 1, "cry_sway", ["vịt bông", "lo", "ngại", "deadline", "😅"]),
            ("ngau_loi", "Vịt đeo kính ngầu", "chubby_duck_sheet2.png", 2, "bounce_happy", ["vịt bông", "ngầu", "đỉnh", "chất", "😎"]),
            ("quay_len", "Vịt quẩy hết mình", "chubby_duck_sheet2.png", 3, "bounce_happy", ["vịt bông", "quẩy", "vui", "cố lên", "🎉"]),
            ("an_bap", "Vịt ăn bắp hóng drama", "chubby_duck_sheet2.png", 4, "bounce_happy", ["vịt bông", "hóng biến", "ăn", "🍿"]),
            ("buon_thiu", "Vịt ngồi góc buồn thiu", "chubby_duck_sheet2.png", 5, "cry_sway", ["vịt bông", "buồn", "tủi thân", "chán", "😢"]),
            ("tam_biet", "Vịt vẫy cánh bye", "chubby_duck_sheet2.png", 6, "bounce_happy", ["vịt bông", "bye", "tạm biệt", "👋"]),
        ],
    },
    {
        "id": "office_corgi",
        "name": "Cún Corgi Công Sở",
        "items": [
            ("deadline", "Corgi chạy deadline", "office_corgi_sheet1.png", 0, "angry_vibrate", ["corgi", "deadline", "dl", "đi làm", "ot", "💻"]),
            ("ca_phe_sang", "Corgi cần cà phê", "office_corgi_sheet1.png", 1, "sleep_breathe", ["corgi", "cà phê", "cf", "mệt", "buồn ngủ", "☕"]),
            ("nhan_luong", "Corgi mừng lương về", "office_corgi_sheet1.png", 2, "bounce_happy", ["corgi", "lương", "tiền", "giàu", "💰"]),
            ("kiet_suc", "Corgi gục bàn kiệt sức", "office_corgi_sheet1.png", 3, "sleep_breathe", ["corgi", "mệt mỏi", "kiệt sức", "oải", "😩"]),
            ("duyet_luon", "Corgi duyệt luôn", "office_corgi_sheet1.png", 4, "bounce_happy", ["corgi", "duyệt", "ok", "chốt đơn", "👍"]),
            ("di_tre", "Corgi chạy hớt hải", "office_corgi_sheet1.png", 5, "shake_laugh", ["corgi", "đang tới", "tới liền", "trễ giờ", "🏃"]),
            ("tan_lam", "Corgi tan làm vui", "office_corgi_sheet1.png", 6, "bounce_happy", ["corgi", "tan làm", "vui", "công sở", "🎉"]),
            ("chill_nhac", "Corgi đeo tai nghe chill", "office_corgi_sheet1.png", 7, "love_float", ["corgi", "chill", "nhạc", "🎧"]),
            ("co_len", "Corgi gồng cố lên", "office_corgi_sheet1.png", 8, "bounce_happy", ["corgi", "cố lên", "mạnh mẽ", "💪"]),
            ("hop_buon_ngu", "Corgi ngáp họp dài", "office_corgi_sheet2.png", 0, "sleep_breathe", ["corgi", "họp", "buồn ngủ", "chán", "🥱"]),
            ("y_tuong", "Corgi nảy ý tưởng", "office_corgi_sheet2.png", 1, "bounce_happy", ["corgi", "ý tưởng", "đỉnh", "💡"]),
            ("vo_tay", "Corgi vỗ tay khen", "office_corgi_sheet2.png", 2, "bounce_happy", ["corgi", "vỗ tay", "giỏi quá", "tuyệt vời", "👏"]),
            ("xin_nghi_phep", "Corgi xin nghỉ phép", "office_corgi_sheet2.png", 3, "cry_sway", ["corgi", "xin lỗi", "năn nỉ", "nghỉ phép", "🥺"]),
            ("sep_goi", "Corgi giật mình sếp gọi", "office_corgi_sheet2.png", 4, "shake_laugh", ["corgi", "sếp", "hết hồn", "sốc", "😱"]),
            ("vo_dich", "Corgi nhận cúp", "office_corgi_sheet2.png", 5, "bounce_happy", ["corgi", "vô địch", "giỏi quá", "🏆"]),
            ("cuoi_tuan", "Corgi chill cuối tuần", "office_corgi_sheet2.png", 6, "sleep_breathe", ["corgi", "cuối tuần", "nghỉ lễ", "chill", "😌"]),
        ],
    },
    {
        "id": "pastel_bunny",
        "name": "Thỏ Bông Nũng Nịu",
        "items": [
            ("xin_chao", "Thỏ vẫy tay chào", "pastel_bunny_sheet1.png", 0, "bounce_happy", ["thỏ bông", "xin chào", "chào", "hello", "👋"]),
            ("ngai_ngung", "Thỏ che tai ngại", "pastel_bunny_sheet1.png", 1, "love_float", ["thỏ bông", "ngại", "dễ thương", "😳"]),
            ("nan_ni", "Thỏ mắt long lanh", "pastel_bunny_sheet1.png", 2, "cry_sway", ["thỏ bông", "năn nỉ", "thương", "🥺"]),
            ("ngu_say", "Thỏ ôm gấu ngủ", "pastel_bunny_sheet1.png", 3, "sleep_breathe", ["thỏ bông", "ngủ ngon", "g9", "😴"]),
            ("tang_qua", "Thỏ ôm hộp quà", "pastel_bunny_sheet1.png", 4, "bounce_happy", ["thỏ bông", "quà", "sinh nhật", "🎁"]),
            ("vui_mung", "Thỏ nhảy ăn mừng", "pastel_bunny_sheet1.png", 5, "bounce_happy", ["thỏ bông", "vui", "chúc mừng", "🎉"]),
            ("hon_gio", "Thỏ hôn gió", "pastel_bunny_sheet1.png", 6, "love_float", ["thỏ bông", "hôn", "thơm má", "yêu", "😘"]),
            ("doi_roi", "Thỏ phồng má dỗi", "pastel_bunny_sheet1.png", 7, "angry_vibrate", ["thỏ bông", "dỗi", "giận", "😤"]),
            ("co_vu", "Thỏ vỗ tay cổ vũ", "pastel_bunny_sheet1.png", 8, "bounce_happy", ["thỏ bông", "cố lên", "vỗ tay", "👏"]),
            ("khoc_nhe", "Thỏ ôm gối khóc", "pastel_bunny_sheet2.png", 0, "cry_sway", ["thỏ bông", "khóc", "buồn", "😢"]),
            ("uong_tra", "Thỏ uống trà chiều", "pastel_bunny_sheet2.png", 1, "love_float", ["thỏ bông", "trà", "chill", "☕"]),
            ("doc_sach", "Thỏ đọc sách", "pastel_bunny_sheet2.png", 2, "sleep_breathe", ["thỏ bông", "học", "đọc sách", "📚"]),
            ("tang_hoa", "Thỏ tặng hoa cúc", "pastel_bunny_sheet2.png", 3, "love_float", ["thỏ bông", "hoa", "cảm ơn", "🌼"]),
            ("ok_ne", "Thỏ OK dễ thương", "pastel_bunny_sheet2.png", 4, "bounce_happy", ["thỏ bông", "ok", "đồng ý", "👌"]),
            ("giat_minh", "Thỏ giật mình", "pastel_bunny_sheet2.png", 5, "shake_laugh", ["thỏ bông", "hết hồn", "bất ngờ", "😱"]),
            ("li_xi", "Thỏ chúc tết lì xì", "pastel_bunny_sheet2.png", 6, "bounce_happy", ["thỏ bông", "tết", "lì xì", "chúc mừng năm mới", "🧧"]),
        ],
    },
    {
        "id": "capybara_chill",
        "name": "Capybara Chill Phết",
        "items": [
            ("suong_chill", "Capybara ngâm suối nóng", "capybara_chill_sheet1.png", 0, "sleep_breathe", ["capybara", "chill", "nghỉ lễ", "😌"]),
            ("tra_sua", "Capybara uống trà sữa", "capybara_chill_sheet1.png", 1, "sleep_breathe", ["capybara", "trà sữa", "ts", "🧋"]),
            ("mac_ke_doi", "Capybara mặc kệ đời", "capybara_chill_sheet1.png", 2, "sleep_breathe", ["capybara", "kệ", "mặc kệ", "vô tri", "😐"]),
            ("an_dua", "Capybara ôm dưa hấu", "capybara_chill_sheet1.png", 3, "bounce_happy", ["capybara", "hóng biến", "ăn dưa", "🍉"]),
            ("buon_ngu", "Capybara ngủ gật", "capybara_chill_sheet1.png", 4, "sleep_breathe", ["capybara", "buồn ngủ", "ngủ ngon", "😴"]),
            ("ngau_loi", "Capybara kính râm ngầu", "capybara_chill_sheet1.png", 5, "bounce_happy", ["capybara", "ngầu", "đỉnh", "😎"]),
            ("tha_tim", "Capybara thả tim nhỏ", "capybara_chill_sheet1.png", 6, "love_float", ["capybara", "yêu", "thả tim", "❤️"]),
            ("xin_chao", "Capybara vẫy tay chào", "capybara_chill_sheet1.png", 7, "bounce_happy", ["capybara", "chào", "xin chào", "👋"]),
            ("an_quyt", "Capybara ăn quýt ngon", "capybara_chill_sheet1.png", 8, "bounce_happy", ["capybara", "ăn", "ngon", "🍊"]),
            ("cho_vit", "Capybara cõng vịt con", "capybara_chill_sheet2.png", 0, "bounce_happy", ["capybara", "vịt", "đi chơi", "🐥"]),
            ("di_bien", "Capybara đi biển", "capybara_chill_sheet2.png", 1, "bounce_happy", ["capybara", "du lịch", "đi chơi", "🏖️"]),
            ("doc_sach", "Capybara đọc sách chill", "capybara_chill_sheet2.png", 2, "sleep_breathe", ["capybara", "chill", "đọc sách", "📚"]),
            ("bat_ngo", "Capybara bất ngờ nhẹ", "capybara_chill_sheet2.png", 3, "shake_laugh", ["capybara", "ủa", "bất ngờ", "😮"]),
            ("ok_chill", "Capybara OK bình thản", "capybara_chill_sheet2.png", 4, "bounce_happy", ["capybara", "ok", "đồng ý", "👍"]),
            ("ca_phe", "Capybara cà phê sáng", "capybara_chill_sheet2.png", 5, "sleep_breathe", ["capybara", "cà phê", "cf", "☕"]),
            ("tam_biet", "Capybara tạm biệt", "capybara_chill_sheet2.png", 6, "bounce_happy", ["capybara", "bye", "tạm biệt", "👋"]),
        ],
    },
    {
        "id": "vn_pop_stickers",
        "name": "Chat Việt Sinh Động",
        "items": [
            ("okela", "OKELA!", "sugar_bears_sheet2.png", 8, "bounce_happy", ("OKELA!", "#2EB872"), ["okela", "ok", "đồng ý", "được rồi", "👍"]),
            ("dang_toi", "ĐANG TỚI!", "office_corgi_sheet1.png", 5, "shake_laugh", ("ĐANG TỚI!", "#3B82F6"), ["đang tới", "tới liền", "chờ xíu", "đang đi", "🏃"]),
            ("het_cuu", "HẾT CỨU", "chubby_duck_sheet1.png", 3, "cry_sway", ("HẾT CỨU", "#EF4444"), ["hết cứu", "toang rồi", "bó tay", "cạn lời", "💀"]),
            ("ua_gi_dzo", "ỦA GÌ DZỢ?", "chubby_duck_sheet2.png", 7, "shake_laugh", ("ỦA GÌ DZỢ?", "#F59E0B"), ["ủa", "ủa gì vậy", "hỏi chấm", "không hiểu", "❓"]),
            ("chot_don", "CHỐT ĐƠN", "office_corgi_sheet1.png", 4, "bounce_happy", ("CHỐT ĐƠN", "#10B981"), ["chốt đơn", "chốt", "ok", "duyệt", "👍"]),
            ("cam_on", "CẢM ƠN NHA", "mochi_cat_sheet2.png", 8, "love_float", ("CẢM ƠN NHA", "#EC4899"), ["cảm ơn", "cám ơn", "tks", "thank you", "🙏"]),
            ("xin_loi", "XIN LỖI MÀ", "chubby_duck_sheet1.png", 5, "cry_sway", ("XIN LỖI MÀ", "#6366F1"), ["xin lỗi", "sorry", "sr", "tủi thân", "🙇"]),
            ("mai_dinh", "MÃI ĐỈNH", "mochi_cat_sheet2.png", 7, "bounce_happy", ("MÃI ĐỈNH", "#F97316"), ["mãi đỉnh", "đỉnh", "quá đỉnh", "tuyệt vời", "🔥"]),
            ("hong_bien", "HÓNG BIẾN", "chubby_duck_sheet1.png", 1, "bounce_happy", ("HÓNG BIẾN", "#8B5CF6"), ["hóng biến", "hóng drama", "ăn dưa", "🍿", "🍉"]),
            ("xu_ca_na", "XU CÀ NA", "capybara_chill_sheet2.png", 7, "cry_sway", ("XU CÀ NA", "#64748B"), ["xu cà na", "xui xẻo", "buồn", "😭"]),
            ("deadline", "DEADLINE DÍ", "office_corgi_sheet1.png", 0, "angry_vibrate", ("DEADLINE DÍ", "#DC2626"), ["deadline", "dl", "chạy deadline", "ot", "đi làm", "💻"]),
            ("di_ngu", "ĐI NGỦ THÔI", "capybara_chill_sheet2.png", 8, "sleep_breathe", ("ĐI NGỦ THÔI", "#4F46E5"), ["đi ngủ", "ngủ ngon", "buồn ngủ", "g9", "😴"]),
            ("tra_sua", "TRÀ SỮA KO?", "mochi_cat_sheet2.png", 0, "bounce_happy", ("TRÀ SỮA KO?", "#DB2777"), ["trà sữa", "ts", "uống trà sữa", "🧋"]),
            ("het_pin", "HẾT PIN RỒI", "office_corgi_sheet2.png", 8, "sleep_breathe", ("HẾT PIN RỒI", "#0EA5E9"), ["hết pin", "mệt", "kiệt sức", "🔋"]),
            ("yeu_lam", "YÊU LẮM Á", "pastel_bunny_sheet2.png", 7, "love_float", ("YÊU LẮM Á", "#F43F5E"), ["yêu", "thương", "yêu lắm", "❤️", "🥰"]),
            ("bye_nhe", "BYE NHÉ!", "office_corgi_sheet2.png", 7, "bounce_happy", ("BYE NHÉ!", "#14B8A6"), ["bye", "tạm biệt", "pp", "bb", "👋"]),
        ],
    },
]


EXTRA_10_PACK_SPECS: list[dict[str, Any]] = [
    {
        "id": "lop_cat",
        "name": "Mèo Tai Cụp Làm Nũng",
        "sheet": "lop_cat.png",
        "items": [
            ("keo_ao", "Mèo kéo áo năn nỉ", 0, "cry_sway", ["mèo tai cụp", "năn nỉ", "làm nũng", "xin lỗi", "🥺"]),
            ("dui_ma", "Mèo dụi má nhớ nhung", 1, "love_float", ["mèo tai cụp", "nhớ", "nhớ quá", "thương", "🥰"]),
            ("doi_be", "Mèo giơ tay đòi bế", 2, "bounce_happy", ["mèo tai cụp", "ôm", "bế", "đòi bế", "🤗"]),
            ("ngong_cho", "Mèo thò đầu ngóng chờ", 3, "bounce_happy", ["mèo tai cụp", "chờ", "nhớ", "alo", "👀"]),
            ("an_va", "Mèo lăn ra ăn vạ", 4, "shake_laugh", ["mèo tai cụp", "không chịu", "ăn vạ", "dỗi", "😭"]),
            ("gai_dau", "Mèo gãi đầu ngượng", 5, "cry_sway", ["mèo tai cụp", "ngại", "xin lỗi", "sorry", "😅"]),
            ("om_chan", "Mèo ôm chân níu kéo", 6, "cry_sway", ["mèo tai cụp", "đừng đi", "níu kéo", "nhớ", "🥺"]),
            ("xoa_dau", "Mèo đòi xoa đầu", 7, "love_float", ["mèo tai cụp", "ngoan xinh yêu", "xoa đầu", "thương", "🥰"]),
            ("biu_moi", "Mèo bĩu môi đòi dỗ", 8, "cry_sway", ["mèo tai cụp", "tủi thân", "dỗi", "đừng giận", "😢"]),
        ],
    },
    {
        "id": "poodle_tea",
        "name": "Cún Poodle Trà Sữa",
        "sheet": "poodle_tea.png",
        "items": [
            ("vay_duoi", "Cún vẫy đuôi đón về", 0, "bounce_happy", ["poodle", "cún", "chào", "mừng", "👋"]),
            ("vuong_mien", "Cún dâng vương miện", 1, "love_float", ["poodle", "đỉnh", "mãi đỉnh", "tuyệt vời", "👑"]),
            ("cam_loa", "Cún cầm loa cổ vũ", 2, "shake_laugh", ["poodle", "cố lên", "cổ vũ", "fighting", "📣"]),
            ("tung_hoa", "Cún tung hoa chúc mừng", 3, "bounce_happy", ["poodle", "chúc mừng", "tuyệt vời", "🎉"]),
            ("dap_tay", "Cún đập tay high-five", 4, "bounce_happy", ["poodle", "ok", "chốt", "tuyệt vời", "🙌"]),
            ("sung_bai", "Cún mắt sao ngưỡng mộ", 5, "love_float", ["poodle", "giỏi quá", "đỉnh", "ngưỡng mộ", "🤩"]),
            ("ban_tim", "Cún bắn tim liên thanh", 6, "love_float", ["poodle", "yêu", "thả tim", "thương", "❤️"]),
            ("cam_on", "Cún cúi đầu cảm ơn", 7, "love_float", ["poodle", "cảm ơn", "cám ơn", "tks", "🙏"]),
            ("cup_vang", "Cún giơ cúp xuất sắc", 8, "bounce_happy", ["poodle", "giỏi quá", "vô địch", "🏆"]),
        ],
    },
    {
        "id": "bao_panda",
        "name": "Gấu Trúc Bánh Bao",
        "sheet": "bao_panda.png",
        "items": [
            ("them_an", "Gấu trúc thèm chảy dãi", 0, "shake_laugh", ["gấu trúc", "thèm", "đói", "ngon", "🤤"]),
            ("om_lau", "Gấu trúc ôm nồi lẩu", 1, "bounce_happy", ["gấu trúc", "ăn", "lẩu", "đói bụng", "🍲"]),
            ("go_bat", "Gấu trúc gõ bát kêu đói", 2, "angry_vibrate", ["gấu trúc", "đói", "đói bụng", "ăn cơm", "🍚"]),
            ("nhai_banh", "Gấu trúc nhai phồng má", 3, "bounce_happy", ["gấu trúc", "ngon", "ăn", "😋"]),
            ("no_lan", "Gấu trúc no căng bụng", 4, "sleep_breathe", ["gấu trúc", "no", "chill", "😌"]),
            ("tra_sua", "Gấu trúc mời trà sữa", 5, "bounce_happy", ["gấu trúc", "trà sữa", "ts", "uống trà sữa", "🧋"]),
            ("an_vung", "Gấu trúc ăn vụng bánh", 6, "shake_laugh", ["gấu trúc", "ăn", "bánh", "tinh nghịch", "🍰"]),
            ("an_pho", "Gấu trúc húp mì phở", 7, "bounce_happy", ["gấu trúc", "ăn cơm", "mì", "phở", "🍜"]),
            ("bung_do_an", "Gấu trúc bưng đồ ăn vặt", 8, "bounce_happy", ["gấu trúc", "ăn", "đi ăn", "🍔"]),
        ],
    },
    {
        "id": "peach_fox",
        "name": "Cáo Hồng Tai To",
        "sheet": "peach_fox.png",
        "items": [
            ("che_duoi", "Cáo lấy đuôi che mặt", 0, "love_float", ["cáo hồng", "ngại", "ngượng", "😳"]),
            ("chot_tay", "Cáo chọt tay ngập ngừng", 1, "cry_sway", ["cáo hồng", "ngại", "làm ơn", "năn nỉ", "🥺"]),
            ("lap_lo", "Cáo lấp ló nhìn trộm", 2, "love_float", ["cáo hồng", "nhớ", "nhìn trộm", "👀"]),
            ("cai_hoa", "Cáo cài hoa làm điệu", 3, "love_float", ["cáo hồng", "xinh", "dễ thương", "🌸"]),
            ("boc_khoi", "Cáo đỏ mặt bốc khói", 4, "shake_laugh", ["cáo hồng", "ngại quá", "yêu", "😳"]),
            ("thu_tinh", "Cáo viết thư tình", 5, "love_float", ["cáo hồng", "nhắn tin", "yêu", "💌"]),
            ("tang_hong", "Cáo tặng hoa thẹn thùng", 6, "love_float", ["cáo hồng", "tặng hoa", "yêu", "🌹"]),
            ("nhan_tin", "Cáo ôm điện thoại cười", 7, "love_float", ["cáo hồng", "nhắn tin", "vui", "yêu", "🥰"]),
            ("nhay_sao", "Cáo nhảy chân sáo", 8, "bounce_happy", ["cáo hồng", "vui quá", "yêu", "✨"]),
        ],
    },
    {
        "id": "mochi_seal",
        "name": "Hải Cẩu Mochi",
        "sheet": "mochi_seal.png",
        "items": [
            ("gai_bung", "Hải cẩu nằm gãi bụng", 0, "sleep_breathe", ["hải cẩu", "lười", "chill", "😌"]),
            ("ken_chan", "Hải cẩu cuộn chăn kén", 1, "sleep_breathe", ["hải cẩu", "ngủ", "lạnh", "ngủ ngon", "😴"]),
            ("chay_dai", "Hải cẩu tan chảy trên sàn", 2, "sleep_breathe", ["hải cẩu", "mệt", "oải", "lười", "😩"]),
            ("tat_bao_thuc", "Hải cẩu tắt báo thức", 3, "sleep_breathe", ["hải cẩu", "buồn ngủ", "ngủ nướng", "⏰"]),
            ("luot_dt", "Hải cẩu nằm bấm điện thoại", 4, "sleep_breathe", ["hải cẩu", "chill", "rảnh", "📱"]),
            ("vay_luoi", "Hải cẩu vẫy vây siêu lười", 5, "sleep_breathe", ["hải cẩu", "chào", "bye", "lười", "👋"]),
            ("mat_na_ngu", "Hải cẩu ngủ gục gối ôm", 6, "sleep_breathe", ["hải cẩu", "ngủ ngon", "g9", "😴"]),
            ("nhin_tran", "Hải cẩu nhìn trần suy tư", 7, "sleep_breathe", ["hải cẩu", "chán", "mặc kệ", "vô tri", "😐"]),
            ("do_ap", "Hải cẩu gượng rồi đổ ập", 8, "cry_sway", ["hải cẩu", "hết pin", "mệt", "kiệt sức", "🔋"]),
        ],
    },
    {
        "id": "rosy_pig",
        "name": "Heo Hồng Mũm Mĩm",
        "sheet": "rosy_pig.png",
        "items": [
            ("phong_ma", "Heo phồng má dỗi", 0, "angry_vibrate", ["heo hồng", "dỗi", "giận", "😤"]),
            ("quay_lung", "Heo khoanh tay liếc trộm", 1, "angry_vibrate", ["heo hồng", "dỗi", "chê", "lạnh nhạt", "😒"]),
            ("dam_chan", "Heo dậm chân bình bịch", 2, "angry_vibrate", ["heo hồng", "không chịu", "tức", "giận", "😡"]),
            ("tia_set", "Heo lườm tia sét ghen", 3, "angry_vibrate", ["heo hồng", "cáu", "giận", "ghen", "😠"]),
            ("lam_bam", "Heo ngồi lẩm bẩm cáu", 4, "angry_vibrate", ["heo hồng", "bực", "giận", "😤"]),
            ("nem_goi", "Heo ném gối bông", 5, "shake_laugh", ["heo hồng", "dỗi", "bực", "tức", "😤"]),
            ("cham_khan", "Heo chấm khăn tủi thân", 6, "cry_sway", ["heo hồng", "tủi thân", "khóc", "buồn", "😢"]),
            ("day_nhe", "Heo đẩy nhẹ kiểu thôi đi", 7, "angry_vibrate", ["heo hồng", "thôi đi", "chê", "không", "🙅"]),
            ("choc_ma", "Heo bị chọc má hết dỗi", 8, "love_float", ["heo hồng", "hết giận", "cười", "thương", "🥰"]),
        ],
    },
    {
        "id": "cheeky_squirrel",
        "name": "Sóc Nhỏ Má Phính",
        "sheet": "cheeky_squirrel.png",
        "items": [
            ("nghe_len", "Sóc áp tai nghe lén", 0, "bounce_happy", ["sóc nhỏ", "hóng biến", "nghe lén", "👂"]),
            ("kinh_lup", "Sóc cầm kính lúp soi", 1, "bounce_happy", ["sóc nhỏ", "soi", "hóng biến", "🔍"]),
            ("can_hat", "Sóc ăn hạt hóng drama", 2, "bounce_happy", ["sóc nhỏ", "hóng biến", "hóng drama", "ăn dưa", "🌻"]),
            ("ha_hoc", "Sóc há hốc bất ngờ", 3, "shake_laugh", ["sóc nhỏ", "sốc", "trời ơi", "ủa", "😱"]),
            ("buon_chuyen", "Sóc gọi điện buôn chuyện", 4, "bounce_happy", ["sóc nhỏ", "nhắn tin", "alo", "hóng biến", "📞"]),
            ("ghi_chep", "Sóc ghi chép hóng tin", 5, "bounce_happy", ["sóc nhỏ", "ghi chú", "hóng biến", "📝"]),
            ("chi_tay", "Sóc chỉ tay phát hiện", 6, "bounce_happy", ["sóc nhỏ", "ủa", "kìa", "bất ngờ", "👉"]),
            ("thi_tham", "Sóc thì thầm bí mật", 7, "love_float", ["sóc nhỏ", "bí mật", "suỵt", "🤫"]),
            ("vo_dui", "Sóc vỗ đùi cười lớn", 8, "shake_laugh", ["sóc nhỏ", "haha", "cười xỉu", "buồn cười", "😂"]),
        ],
    },
    {
        "id": "healing_otter",
        "name": "Rái Cá Ôm Tim",
        "sheet": "healing_otter.png",
        "items": [
            ("dap_chan", "Rái cá đắp chăn ấm", 0, "love_float", ["rái cá", "thương", "ngủ ngon", "an ủi", "🤗"]),
            ("ca_cao", "Rái cá mời ca cao nóng", 1, "love_float", ["rái cá", "cà phê", "ấm áp", "cảm ơn", "☕"]),
            ("xoa_lung", "Rái cá vỗ về an ủi", 2, "love_float", ["rái cá", "an ủi", "đừng buồn", "thương", "🥰"]),
            ("bang_ca_nhan", "Rái cá dán băng an ủi", 3, "love_float", ["rái cá", "thương", "an ủi", "bình an", "🩹"]),
            ("che_o", "Rái cá che ô lá sen", 4, "love_float", ["rái cá", "che chở", "mưa", "thương", "☂️"]),
            ("ngoi_sao", "Rái cá tặng sao may mắn", 5, "bounce_happy", ["rái cá", "cố lên", "may mắn", "tuyệt vời", "🌟"]),
            ("lang_nghe", "Rái cá chăm chú lắng nghe", 6, "love_float", ["rái cá", "nghe", "thương", "an ủi", "💛"]),
            ("lau_nuoc_mat", "Rái cá đưa khăn lau lệ", 7, "cry_sway", ["rái cá", "đừng khóc", "an ủi", "thương", "🥺"]),
            ("che_cho", "Rái cá dang tay che chở", 8, "love_float", ["rái cá", "ôm", "thương", "yêu", "🤗"]),
        ],
    },
    {
        "id": "fluffy_penguin",
        "name": "Cánh Cụt Bông Xù",
        "sheet": "fluffy_penguin.png",
        "items": [
            ("deo_balo", "Cánh cụt đeo balo đi chơi", 0, "bounce_happy", ["cánh cụt", "đi chơi", "du lịch", "🎒"]),
            ("co_ro_lanh", "Cánh cụt quấn khăn lạnh", 1, "cry_sway", ["cánh cụt", "lạnh", "mùa đông", "🧣"]),
            ("quat_mini", "Cánh cụt cầm quạt nóng", 2, "shake_laugh", ["cánh cụt", "nóng", "mệt", "🥵"]),
            ("phao_boi", "Cánh cụt nổi phao bơi chill", 3, "bounce_happy", ["cánh cụt", "nghỉ lễ", "đi biển", "chill", "🏖️"]),
            ("chup_anh", "Cánh cụt chụp ảnh check-in", 4, "bounce_happy", ["cánh cụt", "chụp ảnh", "đi chơi", "📷"]),
            ("thoi_ken", "Cánh cụt thổi kèn tiệc", 5, "bounce_happy", ["cánh cụt", "sinh nhật", "chúc mừng", "🎉"]),
            ("dap_xe", "Cánh cụt đạp xe tung tăng", 6, "bounce_happy", ["cánh cụt", "đi chơi", "đang tới", "🚲"]),
            ("ngam_sao", "Cánh cụt ngắm pháo hoa", 7, "love_float", ["cánh cụt", "tết", "chúc mừng năm mới", "✨"]),
            ("keo_vali", "Cánh cụt kéo vali nghỉ lễ", 8, "bounce_happy", ["cánh cụt", "du lịch", "nghỉ phép", "🧳"]),
        ],
    },
    {
        "id": "cat_dog_duo",
        "name": "Cặp Đôi Mèo & Cún",
        "sheet": "cat_dog_duo.png",
        "items": [
            ("cong_nhau", "Cún cõng mèo đi dạo", 0, "bounce_happy", ["mèo và cún", "đi chơi", "thương", "yêu", "🥰"]),
            ("veo_ma", "Mèo véo má cún mềm", 1, "love_float", ["mèo và cún", "dễ thương", "yêu", "😘"]),
            ("chung_o", "Chung một chiếc ô mưa", 2, "love_float", ["mèo và cún", "yêu", "mưa", "thương", "☂️"]),
            ("dut_an", "Cún đút dâu cho mèo", 3, "love_float", ["mèo và cún", "ăn", "thương", "yêu", "🍓"]),
            ("tranh_chan", "Ôm nhau ngủ chung chăn", 4, "sleep_breathe", ["mèo và cún", "ngủ ngon", "g9", "😴"]),
            ("goi_bung", "Mèo gối đầu bụng cún", 5, "sleep_breathe", ["mèo và cún", "chill", "thương", "yêu", "💕"]),
            ("be_vac", "Cún bế vác mèo lúc dỗi", 6, "shake_laugh", ["mèo và cún", "dỗi", "ôm", "cười", "😂"]),
            ("cung_tran", "Hai đứa cụng trán thân mật", 7, "love_float", ["mèo và cún", "yêu", "thương", "❤️"]),
            ("ngam_sao", "Tựa vai ngắm sao đêm", 8, "love_float", ["mèo và cún", "ngủ ngon", "yêu", "🌙"]),
        ],
    },
]


def build_illustrated_packs(packs_out_dir: Path) -> tuple[list[tuple[dict[str, Any], list[Path]]], int]:
    """Extract, clean, border, animate, and save the 7 base illustrated packs
    plus any of the 10 extra packs whose sheet image exists in SHEETS_DIR.
    Returns (built_packs, extra_pack_count).
    """
    sheet_cache: dict[str, list[Image.Image]] = {}

    def get_cell_rgba(sheet_name: str, idx: int) -> Image.Image:
        if sheet_name not in sheet_cache:
            resolved = _resolve_sheet_path(sheet_name)
            if resolved is None:
                raise FileNotFoundError(f"Sheet not found in {SHEETS_DIR}: {sheet_name}")
            cells = split_sheet_3x3(resolved)
            sheet_cache[sheet_name] = [extract_sticker_rgba(c, border_px=5) for c in cells]
        return sheet_cache[sheet_name][idx]

    built: list[tuple[dict[str, Any], list[Path]]] = []
    for pack in ILLUSTRATED_PACK_SPECS:
        pid = pack["id"]
        pdir = packs_out_dir / pid
        pdir.mkdir(parents=True, exist_ok=True)
        items_out: list[dict[str, Any]] = []
        samples: list[Path] = []
        for entry in pack["items"]:
            if len(entry) == 6:
                slug, label, sheet_name, cell_idx, mode, terms = entry
                caption, cap_bg = None, "#FF6B6B"
            else:
                slug, label, sheet_name, cell_idx, mode, cap_info, terms = entry
                caption, cap_bg = cap_info
            rgba = get_cell_rgba(sheet_name, cell_idx)
            dst = pdir / f"{slug}.gif"
            animate_sticker(
                rgba,
                mode,
                dst,
                caption=caption,
                caption_bg=cap_bg,
                out_size=168,
            )
            items_out.append(
                {
                    "id": f"bi_{pid}_{slug}",
                    "name": label,
                    "file": f"packs/{pid}/{slug}.gif",
                    "mime": "image/gif",
                    "terms": terms,
                }
            )
            samples.append(dst)
        built.append(({"id": pid, "name": pack["name"], "stickers": items_out}, samples))

    extra_count = 0
    for pack in EXTRA_10_PACK_SPECS:
        resolved = _resolve_sheet_path(pack["sheet"])
        if resolved is None:
            continue
        extra_count += 1
        pid = pack["id"]
        pdir = packs_out_dir / pid
        pdir.mkdir(parents=True, exist_ok=True)
        items_out = []
        samples = []
        for slug, label, cell_idx, mode, terms in pack["items"]:
            rgba = get_cell_rgba(pack["sheet"], cell_idx)
            dst = pdir / f"{slug}.gif"
            animate_sticker(rgba, mode, dst, out_size=168)
            items_out.append(
                {
                    "id": f"bi_{pid}_{slug}",
                    "name": label,
                    "file": f"packs/{pid}/{slug}.gif",
                    "mime": "image/gif",
                    "terms": terms,
                }
            )
            samples.append(dst)
        built.append(({"id": pid, "name": pack["name"], "stickers": items_out}, samples))

    return built, extra_count


if __name__ == "__main__":
    pilot_sheet = SHEETS_DIR / "mochi_cat_sheet1.png"
    if pilot_sheet.is_file():
        render_pilot_check(
            pilot_sheet,
            SHEETS_DIR.parent / "pilot_webps",
            SHEETS_DIR.parent / "pilot_check.png",
        )
