"""Build 20 copyright-clean default sticker/GIF/WebP packs into app/src/main/assets/stickers/.

Sources:
  - Google Noto Emoji Animation (CC BY 4.0)
  - Microsoft Fluent UI Emoji Animated & 3D (MIT License)
  - Blobfox (Apache License 2.0)
  - OpenMoji (CC BY-SA 4.0, unmodified original PNGs)
  - 5 Original Vietnamese character & typography GIF packs (Sticker Keyboard Original Artwork)
"""

from __future__ import annotations

import concurrent.futures
import io
import json
import shutil
import subprocess
import sys
import tarfile
from math import cos, pi, sin
from pathlib import Path
from typing import Any
from urllib.parse import quote

import requests
from PIL import Image, ImageDraw, ImageFont, ImageSequence

from build_illustrated_packs import build_illustrated_packs, save_shared_palette_gif

ROOT = Path(__file__).resolve().parents[1]
ASSETS_DIR = ROOT / "app/src/main/assets/stickers"
PACKS_OUT = ASSETS_DIR / "packs"
CACHE_DIR = Path(__file__).resolve().parent / ".cache_default_packs"
DL_CACHE = CACHE_DIR / "downloads"
FONT_BOLD = Path(r"C:\Windows\Fonts\segoeuib.ttf")
FONT_REG = Path(r"C:\Windows\Fonts\segoeui.ttf")

HEADERS = {"User-Agent": "StickerKeyboardDefaultPacksBuilder/1.0"}


def _session() -> requests.Session:
    s = requests.Session()
    s.headers.update(HEADERS)
    return s


def download_bytes(url: str, cache_name: str, expected_prefix: bytes | None = None) -> bytes:
    DL_CACHE.mkdir(parents=True, exist_ok=True)
    target = DL_CACHE / cache_name
    if target.is_file() and target.stat().st_size > 200:
        data = target.read_bytes()
        if expected_prefix is None or data.startswith(expected_prefix):
            return data
    s = _session()
    last_err: Exception | None = None
    for _ in range(3):
        try:
            resp = s.get(url, timeout=30)
            resp.raise_for_status()
            data = resp.content
            if expected_prefix is not None and not data.startswith(expected_prefix):
                raise ValueError(f"Unexpected file signature from {url}: {data[:24]!r}")
            target.write_bytes(data)
            return data
        except Exception as exc:  # noqa: BLE001
            last_err = exc
    raise RuntimeError(f"Failed to download {url}: {last_err}")


def run_ffmpeg_webp(src_path: Path, dst_path: Path, size: int, fps: int | None, quality: int) -> None:
    vf_parts = []
    if fps is not None:
        vf_parts.append(f"fps={fps}")
    vf_parts.append(f"scale={size}:{size}:flags=lanczos")
    vf = ",".join(vf_parts)
    cmd = [
        "ffmpeg",
        "-y",
        "-loglevel",
        "error",
        "-i",
        str(src_path),
        "-vf",
        vf,
        "-c:v",
        "libwebp_anim",
        "-lossless",
        "0",
        "-quality",
        str(quality),
        "-loop",
        "0",
        str(dst_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not dst_path.is_file() or dst_path.stat().st_size < 100:
        raise RuntimeError(f"ffmpeg failed for {src_path} -> {dst_path}: {res.stderr}")


def resize_animated_webp_pillow(raw_webp: bytes, dst_path: Path, size: int, quality: int, max_frames: int = 18) -> None:
    im = Image.open(io.BytesIO(raw_webp))
    n = getattr(im, "n_frames", 1)
    step = max(1, (n + max_frames - 1) // max_frames)
    frames: list[Image.Image] = []
    durations: list[int] = []
    for idx, frame in enumerate(ImageSequence.Iterator(im)):
        if idx % step != 0:
            continue
        dur = int(frame.info.get("duration", im.info.get("duration", 40))) * step
        durations.append(max(30, dur))
        rgba = frame.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
        frames.append(rgba)
    if not frames:
        raise RuntimeError(f"No frames in WebP for {dst_path}")
    if len(frames) == 1:
        frames[0].save(dst_path, format="WEBP", quality=quality, method=6)
    else:
        frames[0].save(
            dst_path,
            format="WEBP",
            save_all=True,
            append_images=frames[1:],
            duration=durations,
            loop=0,
            quality=quality,
            method=4,
        )


def convert_animated_to_gif(
    raw_bytes: bytes,
    dst_path: Path,
    size: int = 144,
    max_frames: int = 12,
    colors: int = 95,
) -> None:
    """Convert animated WebP or APNG bytes into a compact transparent animated GIF."""
    im = Image.open(io.BytesIO(raw_bytes))
    n = getattr(im, "n_frames", 1)
    step = max(1, (n + max_frames - 1) // max_frames)
    frames: list[Image.Image] = []
    durations: list[int] = []
    for idx, frame in enumerate(ImageSequence.Iterator(im)):
        if idx % step != 0:
            continue
        dur = int(frame.info.get("duration", im.info.get("duration", 50))) * step
        durations.append(max(45, dur))
        rgba = frame.convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)
        frames.append(rgba)
    if not frames:
        raise RuntimeError(f"No frames in image for {dst_path}")
    save_shared_palette_gif(frames, dst_path, durations=durations, colors=colors)


def save_static_webp(raw_png: bytes, dst_path: Path, size: int, quality: int = 85) -> None:
    im = Image.open(io.BytesIO(raw_png)).convert("RGBA")
    if im.size != (size, size):
        im = im.resize((size, size), Image.Resampling.LANCZOS)
    im.save(dst_path, format="WEBP", quality=quality, method=6)


# ---------------------------------------------------------------------------
# Pack definitions: 15 Open-License packs + 5 Original Vietnamese GIF packs
# ---------------------------------------------------------------------------

# Group A: 5 Google Noto Emoji Animation packs (CC BY 4.0)
NOTO_PACKS: list[dict[str, Any]] = [
    {
        "id": "noto_cam_xuc",
        "name": "Cảm Xúc Động",
        "items": [
            ("cuoi_xiu", "Cười xỉu", "1f923", ["cười xỉu", "cười lăn", "haha", "hihi", "😂", "🤣"]),
            ("cuoi_ra_nuoc_mat", "Cười ra nước mắt", "1f602", ["cười ra nước mắt", "buồn cười", "haha", "🤣", "😂"]),
            ("cuoi_tuoi", "Cười tươi", "1f604", ["vui", "cười tươi", "vui vẻ", "😄", "😀"]),
            ("cuoi_hi_hi", "Cười hihi", "1f601", ["cười", "hihi", "nhe răng", "😁"]),
            ("nhay_mat", "Nháy mắt", "1f609", ["nháy mắt", "tinh nghịch", "ok", "😉"]),
            ("mat_trai_tim", "Mắt trái tim", "1f60d", ["yêu", "thích", "đẹp quá", "😍"]),
            ("hon_gio", "Hôn gió", "1f618", ["hôn", "thơm", "yêu", "😘"]),
            ("khoc_to", "Khóc huhu", "1f62d", ["khóc", "buồn", "huhu", "😭", "😢"]),
            ("buon_ba", "Buồn bã", "1f622", ["buồn", "tủi thân", "rưng rưng", "😢"]),
            ("gian_du", "Giận dữ", "1f621", ["giận", "cáu", "tức", "😡", "😤"]),
            ("boc_hoi", "Bốc khói", "1f624", ["bực", "dỗi", "cáu", "😤"]),
            ("soc_no_nao", "Sốc nổ não", "1f92f", ["sốc", "bất ngờ", "trời ơi", "🤯", "😱"]),
            ("kinh_ngac", "Kinh ngạc", "1f631", ["hết hồn", "sốc", "sợ quá", "😱"]),
            ("buon_ngu", "Buồn ngủ", "1f634", ["ngủ", "ngủ ngon", "buồn ngủ", "😴"]),
            ("nguong_ngung", "Ngượng ngùng", "1f97a", ["ngại", "xin lỗi", "năn nỉ", "🥺"]),
            ("ngau_loi", "Ngầu lòi", "1f60e", ["ngầu", "chất", "đỉnh", "😎"]),
            ("suy_nghi", "Suy nghĩ", "1f914", ["nghĩ", "ủa", "thắc mắc", "🤔"]),
            ("im_lang", "Suỵt im lặng", "1f92b", ["suỵt", "im lặng", "bí mật", "🤫"]),
        ],
    },
    {
        "id": "noto_yeu_thuong",
        "name": "Yêu Thương Động",
        "items": [
            ("tim_do", "Tim đỏ", "2764_fe0f", ["yêu", "thương", "tim", "❤️"]),
            ("hai_tim", "Hai trái tim", "1f495", ["yêu", "thương", "💕", "❤️"]),
            ("tim_lap_lanh", "Tim lấp lánh", "1f496", ["yêu", "dễ thương", "💖", "❤️"]),
            ("tim_dap", "Tim đập mạnh", "1f493", ["yêu", "rung động", "💓"]),
            ("tim_xoay", "Tim xoay tròn", "1f49e", ["yêu", "thích", "💞"]),
            ("tim_tang_qua", "Tim gói quà", "1f49d", ["quà", "yêu", "tặng", "💝"]),
            ("tim_vo", "Tim tan vỡ", "1f494", ["tan vỡ", "buồn", "chia tay", "💔"]),
            ("mat_tim_3", "Yêu quá đi", "1f970", ["yêu quá", "ngoan xinh yêu", "🥰", "❤️"]),
            ("om_cai_nao", "Ôm cái nào", "1f917", ["ôm", "an ủi", "thương", "🤗"]),
            ("dau_hon", "Nụ hôn", "1f48b", ["hôn", "thơm má", "💋"]),
            ("thu_tinh", "Thư tình", "1f48c", ["nhắn tin", "yêu", "thư", "💌"]),
            ("hoa_hong", "Hoa hồng", "1f339", ["hoa", "tặng hoa", "yêu", "🌹"]),
            ("bo_hoa", "Bó hoa", "1f490", ["chúc mừng", "tặng hoa", "cảm ơn", "💐"]),
            ("nhan_kim_cuong", "Nhẫn kim cương", "1f48d", ["cưới", "yêu", "đính hôn", "💍"]),
            ("lap_lanh", "Lấp lánh", "2728", ["lấp lánh", "xinh", "tuyệt vời", "✨"]),
            ("cau_vong", "Cầu vồng", "1f308", ["cầu vồng", "vui vẻ", "đẹp", "🌈"]),
        ],
    },
    {
        "id": "noto_thu_cung",
        "name": "Thú Cưng Động",
        "items": [
            ("meo_cuoi", "Mèo cười tươi", "1f63a", ["mèo", "vui", "chào", "😺"]),
            ("meo_cuoi_xiu", "Mèo cười xỉu", "1f639", ["mèo", "haha", "cười xỉu", "😹"]),
            ("meo_mat_tim", "Mèo mắt tim", "1f63b", ["mèo", "yêu", "thích", "😻"]),
            ("meo_hon", "Mèo hôn gió", "1f63d", ["mèo", "hôn", "thương", "😽"]),
            ("meo_khoc", "Mèo khóc", "1f63f", ["mèo", "khóc", "buồn", "😿"]),
            ("meo_soc", "Mèo hết hồn", "1f640", ["mèo", "sốc", "hết hồn", "🙀"]),
            ("meo_gian", "Mèo dỗi", "1f63e", ["mèo", "giận", "dỗi", "😾"]),
            ("cho_con", "Cún con", "1f415", ["chó", "cún", "dễ thương", "🐕"]),
            ("gau_nau", "Gấu nâu", "1f43b", ["gấu", "dễ thương", "🐻"]),
            ("gau_truc", "Gấu trúc", "1f43c", ["gấu trúc", "panda", "🐼"]),
            ("tho_trang", "Thỏ trắng", "1f407", ["thỏ", "dễ thương", "🐇", "🐰"]),
            ("cao_cam", "Cáo cam", "1f98a", ["cáo", "tinh ranh", "🦊"]),
            ("ech_xanh", "Ếch xanh", "1f438", ["ếch", "vô tri", "🐸"]),
            ("ga_con", "Gà con", "1f425", ["gà", "dễ thương", "🐥"]),
            ("canh_cut", "Chim cánh cụt", "1f427", ["cánh cụt", "lạnh", "🐧"]),
            ("ky_lan", "Kỳ lân", "1f984", ["kỳ lân", "lấp lánh", "🦄"]),
        ],
    },
    {
        "id": "noto_an_uong",
        "name": "Ăn Uống Động",
        "items": [
            ("ca_phe", "Cà phê nóng", "2615", ["cà phê", "cafe", "sáng", "☕"]),
            ("tra_sua", "Trà sữa trân châu", "1f9cb", ["trà sữa", "thèm", "uống", "🧋"]),
            ("bia_ly", "Cạn ly bia", "1f37b", ["bia", "nhậu", "zô", "🍻"]),
            ("nang_ly", "Nâng ly chúc mừng", "1f942", ["chúc mừng", "tiệc", "🥂"]),
            ("pizza", "Pizza nóng", "1f355", ["pizza", "đói", "ăn", "🍕"]),
            ("banh_mi_kep", "Burger", "1f354", ["burger", "đói bụng", "ăn", "🍔"]),
            ("my_to", "Mì nóng hổi", "1f35c", ["mì", "phở", "ăn cơm", "đói", "🍜"]),
            ("dui_ga", "Đùi gà rán", "1f357", ["gà rán", "ngon", "ăn", "🍗"]),
            ("banh_sinh_nhat", "Bánh sinh nhật", "1f382", ["sinh nhật", "bánh kem", "hpbd", "🎂"]),
            ("kem_oc_que", "Kem ốc quế", "1f366", ["kem", "mát", "ngon", "🍦"]),
            ("donut", "Bánh donut", "1f369", ["bánh", "ngọt", "ăn vặt", "🍩"]),
            ("banh_quy", "Bánh quy", "1f36a", ["bánh quy", "ăn vặt", "🍪"]),
            ("dua_hau", "Dưa hấu", "1f349", ["dưa hấu", "hóng biến", "ăn dưa", "🍉"]),
            ("bo_xanh", "Quả bơ", "1f951", ["bơ", "bơ đi", "mặc kệ", "🥑"]),
            ("dau_tay", "Dâu tây", "1f353", ["dâu tây", "ngọt", "🍓"]),
            ("bong_ngo", "Bỏng ngô hóng biến", "1f37f", ["hóng biến", "hóng drama", "xem phim", "🍿"]),
        ],
    },
    {
        "id": "noto_le_hoi",
        "name": "Chúc Mừng Động",
        "items": [
            ("phao_giay", "Pháo giấy chúc mừng", "1f389", ["chúc mừng", "tuyệt vời", "sinh nhật", "🎉"]),
            ("phao_hoa", "Pháo hoa", "1f386", ["chúc mừng năm mới", "tết", "chúc mừng", "🎆"]),
            ("bong_phao", "Tiệc vui", "1f38a", ["tiệc", "chúc mừng", "vui", "🎊"]),
            ("hop_qua", "Hộp quà", "1f381", ["quà", "sinh nhật", "tặng", "🎁"]),
            ("bong_bay", "Bóng bay", "1f388", ["sinh nhật", "vui", "🎈"]),
            ("cup_vo_dich", "Cúp vô địch", "1f3c6", ["vô địch", "đỉnh", "giỏi quá", "🏆"]),
            ("huy_chuong", "Huy chương vàng", "1f947", ["nhất", "giỏi", "đỉnh", "🥇"]),
            ("vo_tay", "Vỗ tay", "1f44f", ["vỗ tay", "hoan hô", "giỏi quá", "👏"]),
            ("vay_tay", "Vẫy tay chào", "1f44b", ["chào", "xin chào", "bye", "👋"]),
            ("like_ok", "Tuyệt vời", "1f44d", ["ok", "like", "đồng ý", "đỉnh", "👍"]),
            ("ok_tay", "Ok luôn", "1f44c", ["ok", "chuẩn", "được rồi", "👌"]),
            ("cam_on_tay", "Cảm ơn nhiều", "1f64f", ["cảm ơn", "xin lỗi", "năn nỉ", "🙏"]),
            ("co_len", "Cố lên nào", "1f4aa", ["cố lên", "mạnh mẽ", "chiến thôi", "💪"]),
            ("diem_100", "100 điểm", "1f4af", ["100 điểm", "chuẩn", "đỉnh", "💯"]),
            ("ten_lua", "Tên lửa tăng tốc", "1f680", ["tới liền", "nhanh", "đỉnh", "🚀"]),
            ("lua_chay", "Quá cháy", "1f525", ["cháy", "đỉnh", "quá đỉnh", "🔥"]),
        ],
    },
]

# Group B: 4 Microsoft Fluent UI Emoji Animated packs (MIT License)
FLUENT_ANIM_PACKS: list[dict[str, Any]] = [
    {
        "id": "fluent_anim_feelings",
        "name": "3D Cảm Xúc",
        "items": [
            ("cuoi_lan", "Cười lăn lộn", "Rolling on the floor laughing", ["cười xỉu", "haha", "🤣", "😂"]),
            ("cuoi_tuoi", "Cười rạng rỡ", "Beaming face with smiling eyes", ["vui", "cười", "😁", "😄"]),
            ("cuoi_te_ghe", "Cười té ghế", "Face with tears of joy", ["cười", "haha", "😂"]),
            ("cuoi_nguong", "Cười ngại", "Grinning face with sweat", ["cười trừ", "ngại", "😅"]),
            ("khoc_lon", "Khóc lớn", "Loudly crying face", ["khóc", "huhu", "buồn", "😭"]),
            ("buon_thiu", "Buồn thiu", "Pensive face", ["buồn", "chán", "😔"]),
            ("nin_khoc", "Rưng rưng", "Face holding back tears", ["tủi thân", "ngại", "🥹"]),
            ("gian_tim", "Giận đỏ mặt", "Angry face", ["giận", "cáu", "😡"]),
            ("chui_the", "Cáu gắt", "Face with symbols on mouth", ["tức", "cáu", "🤬"]),
            ("mat_do", "Mặt đơ", "Neutral face", ["cạn lời", "chán", "😑", "😐"]),
            ("hoa_da", "Sốc há hốc", "Astonished face", ["sốc", "bất ngờ", "😲"]),
            ("la_het", "Hết hồn", "Face screaming in fear", ["hết hồn", "sợ", "😱"]),
            ("ngu_say", "Ngủ say", "Sleeping face", ["ngủ", "ngủ ngon", "😴"]),
            ("ngao_ngop", "Chóng mặt", "Face with spiral eyes", ["xỉu", "chóng mặt", "😵", "😵‍💫"]),
            ("suy_nghi", "Đang nghĩ", "Thinking face", ["nghĩ", "ủa", "🤔"]),
            ("no_nao", "Nổ não", "Exploding head", ["sốc", "nổ não", "🤯"]),
        ],
    },
    {
        "id": "fluent_anim_hearts",
        "name": "3D Yêu Thương",
        "items": [
            ("tim_do", "Tim đỏ", "Red heart", ["yêu", "thả tim", "❤️"]),
            ("tim_hong", "Tim hồng", "Pink heart", ["yêu", "dễ thương", "🩷"]),
            ("tim_lap_lanh", "Tim lấp lánh", "Sparkling heart", ["yêu", "lấp lánh", "💖"]),
            ("tim_boc_chay", "Tim rực cháy", "Heart on fire", ["yêu", "đam mê", "❤️‍🔥"]),
            ("tim_ten_ban", "Trúng tiếng sét", "Heart with arrow", ["yêu", "thích", "💘"]),
            ("tim_dap", "Tim rung rinh", "Beating heart", ["yêu", "hồi hộp", "💓"]),
            ("hai_tim", "Hai trái tim", "Two hearts", ["yêu", "thương", "💕"]),
            ("tim_vo", "Tim vỡ", "Broken heart", ["buồn", "tan vỡ", "💔"]),
            ("thu_tinh", "Thư yêu thương", "Love letter", ["yêu", "nhắn tin", "💌"]),
            ("om_nhau", "Ôm nhau", "People hugging", ["ôm", "an ủi", "thương", "🫂"]),
            ("mat_tim", "Mắt trái tim", "Smiling face with heart-eyes", ["yêu", "đẹp quá", "😍"]),
            ("day_tim", "Đầy yêu thương", "Smiling face with hearts", ["yêu", "ngoan xinh yêu", "🥰"]),
            ("hon_gio", "Hôn gió", "Face blowing a kiss", ["hôn", "thơm", "😘"]),
            ("mat_sao", "Mê mẩn", "Star-struck", ["đỉnh", "thích", "🤩"]),
        ],
    },
    {
        "id": "fluent_anim_animals",
        "name": "3D Động Vật",
        "items": [
            ("meo_cuoi", "Mèo cười", "Grinning cat", ["mèo", "vui", "😺"]),
            ("meo_khoc", "Mèo khóc", "Crying cat", ["mèo", "khóc", "😿"]),
            ("meo_tim", "Mèo yêu", "Smiling cat with heart-eyes", ["mèo", "yêu", "😻"]),
            ("meo_hon", "Mèo hôn", "Kissing cat", ["mèo", "hôn", "😽"]),
            ("meo_het_hon", "Mèo hết hồn", "Weary cat", ["mèo", "sốc", "🙀"]),
            ("cun_con", "Cún cưng", "Dog face", ["chó", "cún", "🐶"]),
            ("gau_nau", "Gấu nâu", "Bear", ["gấu", "🐻"]),
            ("gau_bong", "Gấu bông", "Teddy bear", ["gấu", "dễ thương", "🧸"]),
            ("tho_hong", "Thỏ xinh", "Rabbit face", ["thỏ", "🐰"]),
            ("cao_nho", "Cáo nhỏ", "Fox", ["cáo", "🦊"]),
            ("gau_truc", "Gấu trúc", "Panda", ["gấu trúc", "🐼"]),
            ("ech_xanh", "Ếch xanh", "Frog", ["ếch", "🐸"]),
            ("vit_con", "Vịt con", "Duck", ["vịt", "🦆"]),
            ("canh_cut", "Cánh cụt", "Penguin", ["cánh cụt", "🐧"]),
        ],
    },
    {
        "id": "fluent_anim_party",
        "name": "3D Tiệc Tùng",
        "items": [
            ("tiec_vui", "Mặt tiệc tùng", "Partying face", ["sinh nhật", "tiệc", "chúc mừng", "🥳"]),
            ("phao_giay", "Pháo giấy", "Party popper", ["chúc mừng", "tuyệt vời", "🎉"]),
            ("banh_kem", "Bánh sinh nhật", "Birthday cake", ["sinh nhật", "bánh kem", "🎂"]),
            ("cung_ly", "Cụng ly", "Clinking glasses", ["chúc mừng", "tiệc", "🥂"]),
            ("can_bia", "Zô bia", "Clinking beer mugs", ["bia", "nhậu", "🍻"]),
            ("tra_nong", "Cà phê sáng", "Hot beverage", ["cà phê", "trà", "☕"]),
            ("nhac_vui", "Âm nhạc", "Musical notes", ["nhạc", "chill", "vui", "🎶"]),
            ("ngoi_sao", "Ngôi sao sáng", "Glowing star", ["đỉnh", "tuyệt vời", "🌟"]),
            ("ten_lua", "Tên lửa", "Rocket", ["tới liền", "nhanh", "🚀"]),
            ("lua_do", "Rất cháy", "Fire", ["cháy", "đỉnh", "🔥"]),
            ("100_diem", "100 điểm", "Hundred points", ["100 điểm", "chuẩn", "💯"]),
            ("zzz_ngu", "Buồn ngủ Zzz", "Zzz", ["ngủ", "ngủ ngon", "💤"]),
            ("ky_lan", "Kỳ lân", "Unicorn", ["kỳ lân", "🦄"]),
            ("cau_vong", "Cầu vồng", "Rainbow", ["cầu vồng", "🌈"]),
        ],
    },
]

# Group C: 3 Microsoft Fluent UI Emoji 3D static packs (MIT License)
FLUENT_3D_PACKS: list[dict[str, Any]] = [
    {
        "id": "fluent_3d_office",
        "name": "3D Văn Phòng",
        "items": [
            ("laptop", "Laptop làm việc", "Laptop", ["đi làm", "làm việc", "deadline", "ot", "💻"]),
            ("bao_thuc", "Báo thức", "Alarm clock", ["dậy đi", "sáng", "trễ giờ", "⏰"]),
            ("lich", "Lịch deadline", "Calendar", ["deadline", "lịch", "họp", "📅"]),
            ("ghi_chu", "Ghi chú", "Memo", ["ghi chú", "việc", "📝"]),
            ("cap_sach", "Đi làm", "Briefcase", ["đi làm", "công sở", "💼"]),
            ("tui_tien", "Nhận lương", "Money bag", ["lương", "tiền", "giàu", "💰"]),
            ("tang_truong", "Lên đỉnh", "Chart increasing", ["đỉnh", "tăng", "lời", "📈"]),
            ("giam_sut", "Toang rồi", "Chart decreasing", ["toang", "rớt", "lỗ", "📉"]),
            ("bong_den", "Có ý tưởng", "Light bulb", ["ý tưởng", "nghĩ ra rồi", "💡"]),
            ("sach_vo", "Ôn bài", "Books", ["học", "đọc sách", "📚"]),
            ("tot_nghiep", "Tốt nghiệp", "Graduation cap", ["tốt nghiệp", "chúc mừng", "🎓"]),
            ("cup_vang", "Quán quân", "Trophy", ["vô địch", "giỏi quá", "🏆"]),
            ("pin_yeu", "Hết pin", "Battery", ["hết pin", "mệt", "🔋"]),
            ("nao_bo", "Căng não", "Brain", ["lú", "nghĩ", "căng não", "🧠"]),
            ("dong_ho_cat", "Chờ xíu", "Hourglass done", ["chờ", "hết giờ", "deadline", "⌛"]),
            ("loa_thong_bao", "Thông báo gấp", "Loudspeaker", ["hóng biến", "alo", "gấp", "📢"]),
        ],
    },
    {
        "id": "fluent_3d_food",
        "name": "3D Trà Sữa",
        "items": [
            ("tra_sua", "Trà sữa", "Bubble tea", ["trà sữa", "ts", "thèm", "🧋"]),
            ("ca_phe", "Cà phê", "Hot beverage", ["cà phê", "cf", "cafe", "☕"]),
            ("pizza", "Pizza", "Pizza", ["pizza", "ăn", "đói", "🍕"]),
            ("burger", "Burger", "Hamburger", ["burger", "ăn", "đói", "🍔"]),
            ("khoai_tay", "Khoai tây chiên", "French fries", ["khoai tây", "ăn vặt", "🍟"]),
            ("mi_ramen", "Mì ramen", "Steaming bowl", ["mì", "phở", "ăn cơm", "🍜"]),
            ("tom_chien", "Tôm chiên", "Fried shrimp", ["ăn", "ngon", "🍤"]),
            ("sushi", "Sushi", "Sushi", ["sushi", "ăn", "🍣"]),
            ("com_hop", "Cơm hộp", "Bento box", ["ăn cơm", "cơm trưa", "🍱"]),
            ("kem", "Kem tươi", "Ice cream", ["kem", "ngon", "🍨"]),
            ("banh_ngot", "Bánh ngọt", "Shortcake", ["bánh", "sinh nhật", "🍰"]),
            ("donut", "Donut", "Doughnut", ["bánh", "donut", "🍩"]),
            ("dua_hau", "Ăn dưa hấu", "Watermelon", ["hóng biến", "ăn dưa", "dưa hấu", "🍉"]),
            ("dau_tay", "Dâu tây", "Strawberry", ["dâu", "ngon", "🍓"]),
            ("qua_bo", "Quả bơ", "Avocado", ["bơ", "mặc kệ", "🥑"]),
            ("bia", "Ly bia", "Beer mug", ["bia", "nhậu", "🍺"]),
        ],
    },
    {
        "id": "fluent_3d_travel",
        "name": "3D Du Lịch",
        "items": [
            ("may_bay", "Đi du lịch", "Airplane", ["du lịch", "đi chơi", "bay", "✈️"]),
            ("bai_bien", "Đi biển", "Beach with umbrella", ["nghỉ lễ", "biển", "chill", "🏖️"]),
            ("mat_troi", "Nắng đẹp", "Sun", ["chào buổi sáng", "nắng", "vui", "☀️"]),
            ("mua_roi", "Trời mưa", "Cloud with rain", ["mưa", "buồn", "lạnh", "🌧️"]),
            ("cau_vong", "Cầu vồng", "Rainbow", ["cầu vồng", "đẹp", "🌈"]),
            ("trang_khuyet", "Trăng đêm", "Crescent moon", ["ngủ ngon", "tối", "🌙"]),
            ("cam_trai", "Cắm trại", "Camping", ["đi chơi", "chill", "🏕️"]),
            ("o_to", "Đi xe hơi", "Automobile", ["đang tới", "đi", "🚗"]),
            ("xe_may", "Phượt xe máy", "Motor scooter", ["đang tới", "chạy xe", "🛵"]),
            ("xe_dap", "Đạp xe", "Bicycle", ["đi chơi", "thể dục", "🚲"]),
            ("may_anh", "Chụp ảnh", "Camera", ["chụp ảnh", "check in", "📷"]),
            ("vali", "Xách vali", "Luggage", ["du lịch", "nghỉ phép", "🧳"]),
            ("la_ban", "Khám phá", "Compass", ["du lịch", "tìm đường", "🧭"]),
            ("o_du", "Che ô", "Umbrella", ["mưa", "che", "☂️"]),
        ],
    },
]

# Group D: 2 Blobfox packs (Apache License 2.0)
BLOBFOX_ANIM_ITEMS: list[tuple[str, str, str, list[str]]] = [
    ("bongo_hyper", "Cáo gõ trống cực sung", "ablobfoxbongohyper.png", ["blobfox", "vui", "quẩy", "cố lên", "🎉"]),
    ("bongo", "Cáo gõ trống", "ablobfoxbongo.png", ["blobfox", "vui", "nhạc", "😄"]),
    ("bongo_het_hon", "Cáo gõ trống hết hồn", "ablobfoxbongoterrified.png", ["blobfox", "sốc", "hết hồn", "😱"]),
    ("dundundun", "Cáo căng thẳng", "ablobfoxdundundun.png", ["blobfox", "sốc", "hóng biến", "😱"]),
    ("dundundun_owo", "Cáo bất ngờ", "ablobfoxdundundunowo.png", ["blobfox", "ủa", "hóng biến", "😮"]),
    ("hyper_cafe", "Cáo quẩy cà phê", "ablobfoxhypercofe.png", ["blobfox", "cà phê", "tỉnh táo", "☕"]),
    ("hyper_vui", "Cáo phấn khích", "ablobfoxhyper.png", ["blobfox", "vui quá", "quẩy", "🎉"]),
    ("hyper_owo", "Cáo háo hức", "ablobfoxhyperowo.png", ["blobfox", "thích", "háo hức", "😍"]),
    ("hyper_om", "Cáo cuộn chăn", "ablobfoxhypersnugowo.png", ["blobfox", "ấm áp", "ngủ", "🤗"]),
    ("hyper_nghi", "Cáo nghĩ nhanh", "ablobfoxhyperthinking.png", ["blobfox", "suy nghĩ", "lú", "🤔"]),
    ("hyper_what", "Cáo ủa gì vậy", "ablobfoxhyperwhaaaat.png", ["blobfox", "ủa", "cái gì", "😱"]),
    ("loading", "Cáo đang load não", "ablobfoxloading.png", ["blobfox", "lú", "chờ", "không hiểu", "🤔"]),
    ("ree", "Cáo gào thét", "ablobfoxree.png", ["blobfox", "tức", "bực", "deadline", "😡"]),
]

BLOBFOX_STATIC_ITEMS: list[tuple[str, str, str, list[str]]] = [
    ("vay_chao", "Cáo vẫy tay", "blobfoxwave.png", ["blobfox", "chào", "xin chào", "bye", "👋"]),
    ("tha_tim", "Cáo thả tim", "blobfoxheart.png", ["blobfox", "yêu", "thả tim", "❤️"]),
    ("ngai_ngung", "Cáo đỏ mặt", "blobfoxblush.png", ["blobfox", "ngại", "ngượng", "😳"]),
    ("khoc", "Cáo khóc", "blobfoxcry.png", ["blobfox", "khóc", "buồn", "huhu", "😭"]),
    ("gian", "Cáo giận", "blobfoxangry.png", ["blobfox", "giận", "cáu", "😡"]),
    ("nam_cuon", "Cáo thư giãn", "blobfoxcomfy.png", ["blobfox", "chill", "nghỉ ngơi", "😌"]),
    ("ca_phe", "Cáo uống cà phê", "blobfoxcofe.png", ["blobfox", "cà phê", "cf", "☕"]),
    ("suy_nghi", "Cáo suy nghĩ", "blobfoxthinking.png", ["blobfox", "suy nghĩ", "ủa", "🤔"]),
    ("ok_like", "Cáo đồng ý", "blobfoxthumbsup.png", ["blobfox", "ok", "đồng ý", "like", "👍"]),
    ("che_dislike", "Cáo không chịu", "blobfoxthumbsdown.png", ["blobfox", "chê", "không", "từ chối", "👎"]),
    ("do_mo_hoi", "Cáo toát mồ hôi", "blobfoxsweating.png", ["blobfox", "lo", "sợ", "deadline", "😅"]),
    ("het_hon", "Cáo sốc", "blobfoxshocked.png", ["blobfox", "sốc", "bất ngờ", "😱"]),
    ("nham_hiem", "Cáo cười đểu", "blobfoxsmug.png", ["blobfox", "tinh quái", "cười", "😏"]),
    ("uong_tra", "Cáo uống trà", "blobfoxtea.png", ["blobfox", "trà", "chill", "🍵"]),
    ("nhom_ngom", "Cáo hóng biến", "blobfoxpeek.png", ["blobfox", "hóng biến", "nhìn trộm", "👀"]),
    ("cuoi_ha_ha", "Cáo cười vui", "blobfoxlaugh.png", ["blobfox", "haha", "cười", "😂"]),
    ("ngu_say", "Cáo đi ngủ", "blobfoxsleep.png", ["blobfox", "ngủ", "ngủ ngon", "😴"]),
    ("xoa_dau", "Cáo được xoa đầu", "blobfoxpat.png", ["blobfox", "ngoan", "thương", "🥰"]),
    ("om_chan", "Cáo ôm ấm", "blobfoxsnuggle.png", ["blobfox", "ôm", "thương", "🤗"]),
    ("buon_thiu", "Cáo buồn thiu", "blobfoxsad.png", ["blobfox", "buồn", "tủi thân", "😢"]),
]

# Group E: 1 OpenMoji Sketch pack (CC BY-SA 4.0, keep raw unmodified PNG!)
OPENMOJI_ITEMS: list[tuple[str, str, str, list[str]]] = [
    ("cuoi_lon", "OpenMoji cười lớn", "1F604", ["openmoji", "cười", "vui", "😄"]),
    ("cuoi_xiu", "OpenMoji cười xỉu", "1F602", ["openmoji", "haha", "cười xỉu", "😂"]),
    ("yeu_thich", "OpenMoji mắt tim", "1F60D", ["openmoji", "yêu", "thích", "😍"]),
    ("hon_gio", "OpenMoji hôn gió", "1F618", ["openmoji", "hôn", "😘"]),
    ("khoc_loc", "OpenMoji khóc", "1F62D", ["openmoji", "khóc", "buồn", "😭"]),
    ("gian_doi", "OpenMoji giận", "1F621", ["openmoji", "giận", "cáu", "😡"]),
    ("ngac_nhien", "OpenMoji bất ngờ", "1F632", ["openmoji", "sốc", "bất ngờ", "😲"]),
    ("buon_ngu", "OpenMoji ngủ", "1F634", ["openmoji", "ngủ ngon", "😴"]),
    ("suy_nghi", "OpenMoji suy nghĩ", "1F914", ["openmoji", "suy nghĩ", "🤔"]),
    ("ngau", "OpenMoji ngầu", "1F60E", ["openmoji", "ngầu", "😎"]),
    ("like", "OpenMoji like", "1F44D", ["openmoji", "ok", "like", "👍"]),
    ("vo_tay", "OpenMoji vỗ tay", "1F44F", ["openmoji", "vỗ tay", "giỏi", "👏"]),
    ("vay_tay", "OpenMoji chào", "1F44B", ["openmoji", "chào", "bye", "👋"]),
    ("cam_on", "OpenMoji cảm ơn", "1F64F", ["openmoji", "cảm ơn", "🙏"]),
    ("phao_giay", "OpenMoji chúc mừng", "1F389", ["openmoji", "chúc mừng", "🎉"]),
    ("trai_tim", "OpenMoji tim đỏ", "2764", ["openmoji", "yêu", "❤️"]),
]


# ---------------------------------------------------------------------------
# Group F: 5 Original Vietnamese GIF packs (Pillow 3x supersampling -> GIF)
# ---------------------------------------------------------------------------

def _load_font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size)


def _quantize_gif_frame(rgba: Image.Image) -> Image.Image:
    alpha = rgba.getchannel("A")
    rgb = Image.new("RGB", rgba.size, (255, 255, 255))
    rgb.paste(rgba, mask=alpha)
    indexed = rgb.quantize(colors=96, method=Image.Quantize.MEDIANCUT)
    palette = indexed.getpalette() or []
    if len(palette) < 768:
        palette = palette + [0] * (768 - len(palette))
    indexed.putpalette(palette)
    transparent = alpha.point(lambda a: 255 if a < 110 else 0)
    indexed.paste(255, mask=transparent)
    return indexed


def _save_gif(frames_rgba: list[Image.Image], dst: Path, duration_ms: int = 110) -> None:
    indexed = [_quantize_gif_frame(f) for f in frames_rgba]
    indexed[0].save(
        dst,
        format="GIF",
        save_all=True,
        append_images=indexed[1:],
        duration=duration_ms,
        loop=0,
        transparency=255,
        disposal=2,
        optimize=True,
    )


def _save_anim_webp(frames_rgba: list[Image.Image], dst: Path, duration_ms: int = 95, quality: int = 75) -> None:
    frames_rgba[0].save(
        dst,
        format="WEBP",
        save_all=True,
        append_images=frames_rgba[1:],
        duration=duration_ms,
        loop=0,
        quality=quality,
        method=4,
    )


def _draw_outlined_text(
    draw: ImageDraw.ImageDraw,
    pos: tuple[float, float],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: str,
    stroke: str = "#FFFFFF",
    stroke_w: int = 8,
    anchor: str = "mm",
) -> None:
    draw.text(
        pos,
        text,
        font=font,
        fill=fill,
        anchor=anchor,
        stroke_width=stroke_w,
        stroke_fill=stroke,
    )


def _draw_sparkle(draw: ImageDraw.ImageDraw, x: float, y: float, r: float, color: str, stroke: str = "#FFFFFF") -> None:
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
    draw.polygon(pts, fill=color, outline=stroke, width=4)


def _draw_heart(draw: ImageDraw.ImageDraw, x: float, y: float, r: float, color: str, stroke: str = "#FFFFFF") -> None:
    pts = []
    for i in range(48):
        t = (i / 48.0) * 2 * pi
        dx = (sin(t) ** 3) * r
        dy = -(13 * cos(t) - 5 * cos(2 * t) - 2 * cos(3 * t) - cos(4 * t)) * r / 16.0
        pts.append((x + dx, y + dy))
    draw.polygon(pts, fill=color, outline=stroke, width=4)


def render_vn_typo_gif(caption: str, bg: str, border: str, text_col: str, accent: str, motif: str, dst: Path) -> None:
    size = 180
    scale = 3
    w = 224 * scale
    lines = caption.split("\n")
    font_size = 94 if len(lines) == 1 and len(caption) <= 8 else (78 if len(lines) == 1 else 74)
    font = _load_font(FONT_BOLD, font_size)
    frames: list[Image.Image] = []
    for step in range(8):
        phase = step * (2 * pi / 8)
        bob = round(sin(phase) * 18)
        pulse = 1.0 + 0.045 * sin(phase)
        img = Image.new("RGBA", (w, w), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)

        # Sticker outer white card + colored pop-art speech pill
        pad_x = round(54 / pulse)
        pad_y = round(140 / pulse)
        box_outer = (pad_x - 16, pad_y + bob - 16, w - pad_x + 16, w - pad_y + bob + 16)
        box_inner = (pad_x, pad_y + bob, w - pad_x, w - pad_y + bob)
        # Drop shadow badge
        d.rounded_rectangle(
            (box_inner[0] + 10, box_inner[1] + 14, box_inner[2] + 10, box_inner[3] + 14),
            radius=96,
            fill="#1E2924",
        )
        d.rounded_rectangle(box_outer, radius=108, fill="#FFFDF8")
        d.rounded_rectangle(box_inner, radius=94, fill=bg, outline=border, width=10)

        # Speech tail
        tail = [(185, w - pad_y + bob - 4), (150, w - pad_y + bob + 68), (260, w - pad_y + bob - 4)]
        d.polygon(tail, fill=bg, outline="#FFFDF8", width=6)

        # Text centered inside pill with crisp dark outline for high contrast
        cy = w / 2 + bob - 6
        if len(lines) == 1:
            _draw_outlined_text(d, (w / 2, cy), lines[0], font, text_col, border, 8)
        else:
            _draw_outlined_text(d, (w / 2, cy - 42), lines[0], font, text_col, border, 7)
            _draw_outlined_text(d, (w / 2, cy + 44), lines[1], font, text_col, border, 7)

        # Animated motif decorations
        dy = round(cos(phase) * 14)
        if motif == "heart":
            _draw_heart(d, 118, 128 + dy, 34, accent, "#FFFDF8")
            _draw_heart(d, w - 114, 146 - dy, 26, accent, "#FFFDF8")
        elif motif == "sweat":
            _draw_sparkle(d, 114, 126 + dy, 28, accent, "#FFFDF8")
            d.ellipse((w - 135, 108 + dy, w - 95, 165 + dy), fill="#6EC6F5", outline="#FFFDF8", width=6)
        else:
            _draw_sparkle(d, 114, 126 + dy, 32, accent, "#FFFDF8")
            _draw_sparkle(d, w - 112, 134 - dy, 26, accent, "#FFFDF8")

        frames.append(img.resize((size, size), Image.Resampling.LANCZOS))
    _save_gif(frames, dst, duration_ms=115)


def render_character_gif(
    species: str,
    mood: str,
    caption: str,
    palette: tuple[str, str, str],
    dst: Path,
    as_webp: bool = True,
) -> None:
    """Render an original animated character sticker (meo_mochi / vit_bong / gau_van_phong / be_dau_do)."""
    size = 192 if as_webp else 180
    scale = 3
    w = 224 * scale
    ink = "#24342F"
    white = "#FFFDF7"
    fur, belly, accent = palette
    font = _load_font(FONT_BOLD, 66 if len(caption) <= 10 else 58)
    frames: list[Image.Image] = []
    n_steps = 10 if as_webp else 8

    for step in range(n_steps):
        phase = step * (2 * pi / n_steps)
        bob = round(sin(phase) * (14 if mood in ("cheer", "happy", "party") else 7))
        wave = round(sin(phase) * 18)
        img = Image.new("RGBA", (w, w), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)

        def oval(x1: float, y1: float, x2: float, y2: float, fill: str, outline: str | None = None, width: int = 8) -> None:
            d.ellipse((round(x1), round(y1), round(x2), round(y2)), fill=fill, outline=outline, width=width)

        # Body base
        oval(186, 420 + bob, 486, 560 + bob, fur, white, 14)
        oval(192, 426 + bob, 480, 554 + bob, fur, ink, 8)
        oval(245, 448 + bob, 427, 540 + bob, belly)

        if species == "gau_van_phong":
            # Shirt collar & tie
            d.polygon([(295, 434 + bob), (336, 474 + bob), (377, 434 + bob)], fill="#FFFFFF", outline=ink, width=5)
            d.polygon([(325, 456 + bob), (347, 456 + bob), (355, 526 + bob), (336, 542 + bob), (317, 526 + bob)], fill=accent, outline=ink, width=4)

        # Ears / top features
        if species == "meo_mochi":
            for pts in [
                [(180, 225 + bob), (156, 94 + bob), (275, 168 + bob)],
                [(492, 225 + bob), (516, 94 + bob), (397, 168 + bob)],
            ]:
                d.polygon(pts, fill=fur, outline=white, width=16)
                d.polygon(pts, fill=fur, outline=ink, width=9)
            d.polygon([(192, 200 + bob), (176, 126 + bob), (252, 174 + bob)], fill="#F7B8C8")
            d.polygon([(480, 200 + bob), (496, 126 + bob), (420, 174 + bob)], fill="#F7B8C8")
        elif species == "gau_van_phong":
            for cx in (198, 474):
                oval(cx - 56, 112 + bob, cx + 56, 224 + bob, fur, white, 14)
                oval(cx - 50, 118 + bob, cx + 50, 218 + bob, fur, ink, 8)
                oval(cx - 26, 142 + bob, cx + 26, 194 + bob, belly)
        elif species == "vit_bong":
            # Cute head tuft
            d.line([(336, 142 + bob), (314, 92 + bob)], fill=ink, width=10)
            d.line([(336, 142 + bob), (362, 98 + bob)], fill=ink, width=10)
        elif species == "be_dau_do":
            # Tiny green sprout on top of bean
            d.line([(336, 142 + bob), (336, 96 + bob)], fill="#4E9F67", width=10)
            oval(292, 74 + bob, 338, 114 + bob, "#70C27E", ink, 5)
            oval(334, 74 + bob, 380, 114 + bob, "#70C27E", ink, 5)

        # Head
        oval(140, 138 + bob, 532, 468 + bob, fur, white, 16)
        oval(148, 146 + bob, 524, 460 + bob, fur, ink, 9)
        if species != "vit_bong":
            oval(184, 184 + bob, 488, 436 + bob, belly)

        # Cheeks
        oval(185, 316 + bob, 245, 354 + bob, "#F7A6AD")
        oval(427, 316 + bob, 487, 354 + bob, "#F7A6AD")

        # Eyes by mood
        for ex in (256, 416):
            if mood in ("happy", "cheer", "laugh"):
                d.arc((ex - 28, 255 + bob, ex + 28, 305 + bob), 190, 350, fill=ink, width=10)
            elif mood in ("sleep", "chill"):
                d.arc((ex - 28, 265 + bob, ex + 28, 305 + bob), 10, 170, fill=ink, width=10)
            elif mood == "love":
                _draw_heart(d, ex, 282 + bob, 24, "#E95A78", white)
            elif mood in ("angry", "deadline"):
                oval(ex - 16, 262 + bob, ex + 16, 298 + bob, ink)
                oval(ex - 8, 268 + bob, ex + 2, 278 + bob, white)
            elif mood == "cry":
                d.line([(ex - 24, 276 + bob), (ex + 24, 276 + bob)], fill=ink, width=10)
                oval(ex - 10, 290 + bob, ex + 10, 368 + bob + abs(wave // 2), "#74C0FC", white, 3)
            elif mood == "shock":
                oval(ex - 24, 252 + bob, ex + 24, 304 + bob, "#FFFFFF", ink, 7)
                oval(ex - 8, 270 + bob, ex + 8, 286 + bob, ink)
            else:
                # classic dot eyes (blank / cute)
                oval(ex - 15, 260 + bob, ex + 15, 296 + bob, ink)
                oval(ex - 7, 266 + bob, ex + 2, 275 + bob, white)

        # Eyebrows for angry / sulk / confused
        if mood in ("angry", "deadline"):
            d.line([(224, 240 + bob), (284, 260 + bob)], fill=ink, width=9)
            d.line([(448, 240 + bob), (388, 260 + bob)], fill=ink, width=9)
        elif mood in ("sad", "sorry", "sulk"):
            d.line([(224, 256 + bob), (282, 240 + bob)], fill=ink, width=8)
            d.line([(448, 256 + bob), (390, 240 + bob)], fill=ink, width=8)
        elif mood == "confused":
            d.line([(226, 244 + bob), (282, 244 + bob)], fill=ink, width=8)
            d.arc((388, 224 + bob, 444, 258 + bob), 190, 350, fill=ink, width=8)

        # Mouth / Beak
        if species == "vit_bong":
            oval(276, 306 + bob, 396, 366 + bob, "#FFA94D", ink, 7)
            if mood in ("laugh", "happy", "shock"):
                oval(304, 326 + bob, 368, 358 + bob, "#C94A4A")
        else:
            if mood == "laugh":
                oval(292, 314 + bob, 380, 384 + bob, ink)
                oval(312, 348 + bob, 360, 378 + bob, "#EF7B7B")
            elif mood in ("cry", "sad", "sulk", "angry", "deadline"):
                d.arc((298, 336 + bob, 374, 374 + bob), 190, 350, fill=ink, width=9)
            elif mood in ("blank", "confused", "shock"):
                oval(322, 326 + bob, 350, 354 + bob, ink)
            else:
                # Cute cat/bear 'w' smile
                d.arc((296, 314 + bob, 336, 350 + bob), 10, 170, fill=ink, width=8)
                d.arc((336, 314 + bob, 376, 350 + bob), 10, 170, fill=ink, width=8)

        # Mood props
        if mood == "hello":
            oval(502, 350 + wave, 580, 428 + wave, fur, white, 10)
            oval(506, 354 + wave, 576, 424 + wave, fur, ink, 7)
            _draw_sparkle(d, 102, 200 - wave, 26, accent)
        elif mood == "love":
            _draw_heart(d, 540, 175 + wave, 34, accent)
            _draw_heart(d, 110, 215 - wave, 24, accent)
        elif mood == "coffee":
            d.rounded_rectangle((504, 344 + bob, 586, 426 + bob), radius=18, fill="#FFF4E0", outline=ink, width=7)
            d.rectangle((514, 356 + bob, 576, 384 + bob), fill="#7A4B2A")
            d.line([(532, 326 - abs(wave)), (538, 286 - abs(wave))], fill="#B59B82", width=7)
            d.line([(562, 326 - abs(wave)), (568, 286 - abs(wave))], fill="#B59B82", width=7)
        elif mood in ("cheer", "party", "happy"):
            _draw_sparkle(d, 104, 176 + wave, 30, accent)
            _draw_sparkle(d, 566, 196 - wave, 30, accent)
        elif mood == "confused":
            _draw_outlined_text(d, (544, 180 + wave), "?", _load_font(FONT_BOLD, 106), accent, white, 10)
        elif mood in ("deadline", "angry"):
            d.polygon([(540, 144 + wave), (510, 210 + wave), (542, 210 + wave), (518, 268 + wave), (578, 192 + wave), (546, 192 + wave)], fill="#FF5C5C", outline=white, width=6)
        elif mood == "sleep":
            _draw_outlined_text(d, (530, 178 + wave), "Zzz", _load_font(FONT_BOLD, 66), "#6E63B5", white, 9)
        elif mood == "money":
            _draw_outlined_text(d, (540, 182 + wave), "$$", _load_font(FONT_BOLD, 74), "#2D9D5B", white, 10)
        elif mood == "food":
            oval(500, 346 + wave, 584, 426 + wave, "#FFD479", ink, 7)
            oval(516, 362 + wave, 568, 410 + wave, "#FF7A7A")

        # Bottom Vietnamese caption banner (crisp pill badge)
        pill_box = (44, 540, w - 44, 648)
        d.rounded_rectangle((pill_box[0] - 8, pill_box[1] - 8, pill_box[2] + 8, pill_box[3] + 8), radius=54, fill=white)
        d.rounded_rectangle(pill_box, radius=46, fill=accent, outline=ink, width=6)
        _draw_outlined_text(d, (w / 2, 594), caption, font, "#FFFFFF", ink, 8)

        frames.append(img.resize((size, size), Image.Resampling.LANCZOS))
    if as_webp:
        _save_anim_webp(frames, dst, duration_ms=95, quality=76)
    else:
        _save_gif(frames, dst, duration_ms=115)


VN_TYPO_ITEMS: list[tuple[str, str, str, str, str, str, str, str, list[str]]] = [
    ("okela", "OKELA!", "OKELA!", "#43B581", "#206647", "#FFFFFF", "#FFD166", "sparkle", ["okela", "ok", "đồng ý", "được rồi", "👍", "👌"]),
    ("dang_toi", "ĐANG TỚI!", "ĐANG TỚI!", "#4D96FF", "#1E4C9A", "#FFFFFF", "#FFD166", "sparkle", ["đang tới", "tới liền", "chờ xíu", "đang đi", "🏃"]),
    ("het_cuu", "HẾT CỨU", "HẾT CỨU", "#FF6B6B", "#9E2A2B", "#FFFFFF", "#FFE66D", "sweat", ["hết cứu", "toang rồi", "bó tay", "cạn lời", "💀"]),
    ("ua_gi_dzo", "ỦA GÌ DZỢ?", "ỦA GÌ\nDZỢ?", "#FF9F1C", "#A45A00", "#FFFFFF", "#FFF3B0", "sweat", ["ủa", "ủa gì vậy", "hỏi chấm", "không hiểu", "❓"]),
    ("chot_don", "CHỐT ĐƠN", "CHỐT ĐƠN", "#2EC4B6", "#116961", "#FFFFFF", "#FFD166", "sparkle", ["chốt đơn", "chốt", "ok", "duyệt", "👍"]),
    ("cam_on", "CẢM ƠN NHA", "CẢM ƠN\nNHA", "#FF758F", "#A42442", "#FFFFFF", "#FF4D6D", "heart", ["cảm ơn", "cám ơn", "tks", "thank you", "🙏"]),
    ("xin_loi", "XIN LỖI MÀ", "XIN LỖI\nMÀ", "#748FFC", "#364FC7", "#FFFFFF", "#B197FC", "sweat", ["xin lỗi", "sorry", "sr", "tủi thân", "🙇"]),
    ("mai_dinh", "MÃI ĐỈNH", "MÃI ĐỈNH", "#F77F00", "#9E4700", "#FFFFFF", "#FFD166", "sparkle", ["mãi đỉnh", "đỉnh", "quá đỉnh", "tuyệt vời", "🔥"]),
    ("hong_bien", "HÓNG BIẾN", "HÓNG BIẾN", "#A855F7", "#5B21B6", "#FFFFFF", "#FDE047", "sparkle", ["hóng biến", "hóng drama", "ăn dưa", "🍿", "🍉"]),
    ("xu_ca_na", "XU CÀ NA", "XU CÀ NA", "#64748B", "#334155", "#FFFFFF", "#93C5FD", "sweat", ["xu cà na", "xui xẻo", "buồn", "😭"]),
    ("toang_roi", "TOANG RỒI", "TOANG RỒI", "#EF4444", "#991B1B", "#FFFFFF", "#FDE047", "sweat", ["toang rồi", "xong đời", "hết cứu", "😱"]),
    ("di_ngu", "ĐI NGỦ THÔI", "ĐI NGỦ\nTHÔI", "#5C6BC0", "#283593", "#FFFFFF", "#FFE082", "sparkle", ["đi ngủ", "ngủ ngon", "buồn ngủ", "g9", "😴", "🌙"]),
    ("tra_sua", "TRÀ SỮA KO?", "TRÀ SỮA\nKO?", "#EC4899", "#9D174D", "#FFFFFF", "#FDE68A", "heart", ["trà sữa", "ts", "uống trà sữa", "🧋"]),
    ("deadline", "DEADLINE DÍ", "DEADLINE\nDÍ", "#DC2626", "#7F1D1D", "#FFFFFF", "#FACC15", "sweat", ["deadline", "dl", "chạy deadline", "ot", "đi làm", "💻"]),
    ("khong_chiu", "KHÔNG CHỊU", "KHÔNG\nCHỊU", "#F43F5E", "#9F1239", "#FFFFFF", "#FDA4AF", "sweat", ["không chịu", "dỗi", "từ chối", "không", "😤"]),
    ("bo_tay", "BÓ TAY", "BÓ TAY", "#0EA5E9", "#0369A1", "#FFFFFF", "#BAE6FD", "sweat", ["bó tay", "cạn lời", "bất lực", "🤦"]),
    ("yeu_lam", "YÊU LẮM Á", "YÊU LẮM\nÁ", "#FB7185", "#BE123C", "#FFFFFF", "#FFE4E6", "heart", ["yêu", "thương", "yêu lắm", "❤️", "🥰"]),
    ("bye_nhe", "BYE NHÉ!", "BYE NHÉ!", "#14B8A6", "#0F766E", "#FFFFFF", "#FEF08A", "sparkle", ["bye", "tạm biệt", "pp", "bb", "👋"]),
]

CHARACTER_PACKS: list[dict[str, Any]] = [
    {
        "id": "meo_mochi",
        "name": "Mèo Mochi",
        "species": "meo_mochi",
        "palette": ("#FFFDF8", "#F9EAEF", "#E87A90"),
        "items": [
            ("xin_chao", "Xin chào", "hello", "XIN CHÀO", ["mèo mochi", "xin chào", "chào", "hello", "👋"]),
            ("cam_on", "Cảm ơn", "love", "CẢM ƠN", ["mèo mochi", "cảm ơn", "tks", "🙏"]),
            ("xin_loi", "Xin lỗi", "sorry", "XIN LỖI", ["mèo mochi", "xin lỗi", "sorry", "🙇"]),
            ("cuoi_xiu", "Cười xỉu", "laugh", "CƯỜI XỈU", ["mèo mochi", "cười xỉu", "haha", "😂"]),
            ("khoc_huhu", "Khóc huhu", "cry", "KHÓC HUHU", ["mèo mochi", "khóc", "huhu", "buồn", "😭"]),
            ("doi_roi", "Dỗi rồi", "angry", "DỖI RỒI", ["mèo mochi", "dỗi", "giận", "😤"]),
            ("yeu_qua", "Yêu quá", "love", "YÊU QUÁ", ["mèo mochi", "yêu", "thả tim", "❤️"]),
            ("om_cai", "Ôm cái nào", "happy", "ÔM NÀO", ["mèo mochi", "ôm", "thương", "🤗"]),
            ("ok_luon", "Ok luôn", "cheer", "OK LUÔN", ["mèo mochi", "ok", "đồng ý", "👍"]),
            ("doi_bung", "Đói bụng", "food", "ĐÓI BỤNG", ["mèo mochi", "đói", "ăn cơm", "🍚"]),
            ("buon_ngu", "Buồn ngủ", "sleep", "BUỒN NGỦ", ["mèo mochi", "buồn ngủ", "ngủ ngon", "😴"]),
            ("deadline", "Deadline dí", "deadline", "DEADLINE", ["mèo mochi", "deadline", "ot", "đi làm", "💻"]),
            ("het_tien", "Hết tiền", "cry", "HẾT TIỀN", ["mèo mochi", "hết tiền", "viêm màng túi", "💸"]),
            ("ua_alo", "Ủa alo?", "confused", "ỦA ALO?", ["mèo mochi", "ủa", "không hiểu", "❓"]),
            ("met_qua", "Mệt quá", "sad", "MỆT QUÁ", ["mèo mochi", "mệt", "oải", "😩"]),
            ("co_len", "Cố lên!", "cheer", "CỐ LÊN!", ["mèo mochi", "cố lên", "tuyệt vời", "💪"]),
        ],
    },
    {
        "id": "vit_bong",
        "name": "Vịt Bông Vô Tri",
        "species": "vit_bong",
        "palette": ("#FFE270", "#FFF3B8", "#F08C00"),
        "items": [
            ("mat_do", "Mặt đơ", "blank", "MẶT ĐƠ", ["vịt bông", "vô tri", "mặt đơ", "😑"]),
            ("ua_gi_vay", "Ủa gì vậy", "confused", "ỦA GÌ VẬY", ["vịt bông", "ủa", "hỏi chấm", "❓"]),
            ("ke_di", "Kệ đi", "chill", "KỆ ĐI", ["vịt bông", "kệ", "mặc kệ", "bơ đi", "😑"]),
            ("can_loi", "Cạn lời", "blank", "CẠN LỜI", ["vịt bông", "cạn lời", "bó tay", "😐"]),
            ("het_cuu", "Hết cứu", "shock", "HẾT CỨU", ["vịt bông", "hết cứu", "toang rồi", "💀"]),
            ("ngao_ngo", "Ngáo ngơ", "confused", "NGÁO NGƠ", ["vịt bông", "ngáo", "vô tri", "🤡"]),
            ("hong_bien", "Hóng biến", "happy", "HÓNG BIẾN", ["vịt bông", "hóng biến", "ăn dưa", "🍿"]),
            ("bo_tay", "Bó tay", "sad", "BÓ TAY", ["vịt bông", "bó tay", "bất lực", "🤦"]),
            ("che_nha", "Chê nha", "sulk", "CHÊ NHA", ["vịt bông", "chê", "không thích", "từ chối", "👎"]),
            ("khong_hieu", "Không hiểu", "confused", "KO HIỂU", ["vịt bông", "không hiểu", "lú", "❓"]),
            ("toang_roi", "Toang rồi", "shock", "TOANG RỒI", ["vịt bông", "toang", "sốc", "😱"]),
            ("ca_phe", "Cà phê thôi", "coffee", "CÀ PHÊ ĐÊ", ["vịt bông", "cà phê", "cf", "☕"]),
            ("dang_ban", "Đang bận", "deadline", "ĐANG BẬN", ["vịt bông", "bận", "đi làm", "💻"]),
            ("ranh_qua", "Rảnh quá", "chill", "RẢNH QUÁ", ["vịt bông", "rảnh", "chill", "😌"]),
            ("hahaha", "Hahaha", "laugh", "HAHAHA", ["vịt bông", "haha", "cười", "😂"]),
            ("bye_bye", "Bye bye!", "hello", "BYE BYE!", ["vịt bông", "bye", "tạm biệt", "👋"]),
        ],
    },
    {
        "id": "gau_van_phong",
        "name": "Gấu Công Sở",
        "species": "gau_van_phong",
        "palette": ("#C68B59", "#F3DEC5", "#3A6EA5"),
        "items": [
            ("di_lam", "Đi làm thôi", "hello", "ĐI LÀM!", ["gấu công sở", "đi làm", "công sở", "💼"]),
            ("chay_dl", "Chạy DL", "deadline", "CHẠY DL", ["gấu công sở", "deadline", "dl", "chạy deadline", "💻"]),
            ("ot_roi", "OT rồi", "cry", "OT RỒI", ["gấu công sở", "ot", "đi làm", "mệt", "😭"]),
            ("cho_luong", "Chờ lương", "money", "CHỜ LƯƠNG", ["gấu công sở", "lương", "tiền", "💰"]),
            ("het_pin", "Hết pin", "sad", "HẾT PIN", ["gấu công sở", "hết pin", "mệt", "kiệt sức", "🔋"]),
            ("ca_phe", "Cà phê đê", "coffee", "CÀ PHÊ ĐÊ", ["gấu công sở", "cà phê", "cf", "☕"]),
            ("sep_goi", "Sếp gọi", "shock", "SẾP GỌI!", ["gấu công sở", "sếp", "công sở", "😱"]),
            ("hop_nua", "Họp nữa à", "blank", "HỌP NỮA À", ["gấu công sở", "họp", "chán", "😑"]),
            ("duyet_luon", "Duyệt luôn", "cheer", "DUYỆT!", ["gấu công sở", "duyệt", "ok", "đồng ý", "👍"]),
            ("chot_keo", "Chốt kèo", "happy", "CHỐT KÈO", ["gấu công sở", "chốt", "ok", "🤝"]),
            ("tan_lam", "Tan làm!", "party", "TAN LÀM!", ["gấu công sở", "tan làm", "về", "🎉"]),
            ("nghi_phep", "Nghỉ phép", "chill", "NGHỈ PHÉP", ["gấu công sở", "nghỉ lễ", "chill", "🏖️"]),
            ("gioi_qua", "Giỏi quá", "cheer", "GIỎI QUÁ", ["gấu công sở", "giỏi quá", "tuyệt vời", "👏"]),
            ("co_len", "Cố lên!", "cheer", "CỐ LÊN!", ["gấu công sở", "cố lên", "fighting", "💪"]),
            ("met_xiu", "Mệt xỉu", "sleep", "MỆT XỈU", ["gấu công sở", "mệt", "xỉu", "😩"]),
            ("cuoi_tuan", "Cuối tuần!", "party", "CUỐI TUẦN", ["gấu công sở", "cuối tuần", "đi chơi", "🎉"]),
        ],
    },
    {
        "id": "be_dau_do",
        "name": "Bé Đậu Yêu Thương",
        "species": "be_dau_do",
        "palette": ("#FFD6E0", "#FFF2F5", "#E85D75"),
        "items": [
            ("yeu_lam", "Yêu lắm", "love", "YÊU LẮM", ["bé đậu", "yêu", "yêu lắm", "❤️"]),
            ("nho_qua", "Nhớ quá", "sad", "NHỚ QUÁ", ["bé đậu", "nhớ", "nhớ quá", "🥺"]),
            ("thuong_nha", "Thương nha", "love", "THƯƠNG NHA", ["bé đậu", "thương", "yêu", "💕"]),
            ("om_chat", "Ôm chặt", "happy", "ÔM CHẶT", ["bé đậu", "ôm", "ôm chặt", "🤗"]),
            ("thom_ma", "Thơm má", "love", "THƠM MÁ", ["bé đậu", "hôn", "thơm má", "😘"]),
            ("dung_gian", "Đừng giận", "sorry", "ĐỪNG GIẬN", ["bé đậu", "đừng giận", "xin lỗi", "🙏"]),
            ("ngoan_xinh", "Ngoan xinh yêu", "love", "XINH YÊU", ["bé đậu", "ngoan xinh yêu", "dễ thương", "🥰"]),
            ("ngu_ngon", "Ngủ ngon", "sleep", "NGỦ NGON", ["bé đậu", "ngủ ngon", "g9", "😴", "🌙"]),
            ("chao_sang", "Chào buổi sáng", "hello", "CHÀO SÁNG", ["bé đậu", "chào buổi sáng", "chào", "☀️"]),
            ("an_com", "Ăn cơm chưa", "food", "ĂN CƠM CHƯA", ["bé đậu", "ăn cơm", "đói", "🍚"]),
            ("di_choi", "Đi chơi ko", "happy", "ĐI CHƠI KO", ["bé đậu", "đi chơi", "chill", "🎈"]),
            ("sinh_nhat", "Sinh nhật vui", "party", "SINH NHẬT", ["bé đậu", "sinh nhật", "hpbd", "cmsn", "🎂"]),
            ("nam_moi", "Năm mới vui", "party", "NĂM MỚI", ["bé đậu", "tết", "chúc mừng năm mới", "🧧"]),
            ("li_xi", "Lì xì đâu", "money", "LÌ XÌ ĐÂU", ["bé đậu", "lì xì", "tết", "🧧", "💰"]),
            ("cam_on", "Cảm ơn nhé", "happy", "CẢM ƠN", ["bé đậu", "cảm ơn", "tks", "🙏"]),
            ("tam_biet", "Tạm biệt!", "hello", "TẠM BIỆT", ["bé đậu", "tạm biệt", "bye", "👋"]),
        ],
    },
]


def build_all() -> None:
    shutil.rmtree(PACKS_OUT, ignore_errors=True)
    PACKS_OUT.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    DL_CACHE.mkdir(parents=True, exist_ok=True)

    fluent_anim_paths = json.loads((CACHE_DIR / "fluent_anim_paths.json").read_text(encoding="utf-8"))
    fa_by_name = {p.split("/")[1].lower(): p for p in fluent_anim_paths if "/" in p}

    fluent_3d_paths = json.loads((CACHE_DIR / "fluent_3d_paths.json").read_text(encoding="utf-8"))
    f3_by_name: dict[str, str] = {}
    for p in fluent_3d_paths:
        parts = p.split("/")
        if len(parts) >= 3:
            f3_by_name.setdefault(parts[1].lower(), p)

    bf_tar = tarfile.open(CACHE_DIR / "blobfox.tar.gz", "r:gz")

    catalog_packs: list[dict[str, Any]] = []
    preview_rows: list[tuple[str, list[Path]]] = []

    def add_pack_record(pack_id: str, pack_name: str, items: list[dict[str, Any]], sample_paths: list[Path]) -> None:
        catalog_packs.append({"id": pack_id, "name": pack_name, "stickers": items})
        preview_rows.append((pack_name, sample_paths[:4]))

    # 0. Build Hand-Drawn Illustrated Original Vietnamese Packs first (7 base + up to 10 extra)
    print("Building Hand-Drawn Illustrated Original Packs...")
    illustrated_built, extra_count = build_illustrated_packs(PACKS_OUT)
    original_names: list[str] = []
    for pack_rec, sample_paths in illustrated_built:
        add_pack_record(pack_rec["id"], pack_rec["name"], pack_rec["stickers"], sample_paths)
        original_names.append(pack_rec["name"])
    original_names.append("Thỏ Bông (Mặc định gốc)")

    compact_mode = extra_count >= 5
    noto_selected = [p for p in NOTO_PACKS if p["id"] == "noto_cam_xuc"] if compact_mode else NOTO_PACKS
    fa_selected = (
        [p for p in FLUENT_ANIM_PACKS if p["id"] in ("fluent_anim_feelings", "fluent_anim_hearts")]
        if compact_mode
        else FLUENT_ANIM_PACKS
    )
    f3_selected = [] if compact_mode else [p for p in FLUENT_3D_PACKS if p["id"] in ("fluent_3d_office", "fluent_3d_food")]

    # 1. Build Noto Animated packs (WebP)
    print(f"Building {len(noto_selected)} Noto Animated packs...")
    noto_names: list[str] = []
    for pack in noto_selected:
        pid = pack["id"]
        pdir = PACKS_OUT / pid
        pdir.mkdir(parents=True, exist_ok=True)
        items_out = []
        samples = []

        def process_noto(item: tuple[str, str, str, list[str]]) -> tuple[dict[str, Any], Path]:
            slug, label, cp, terms = item
            url = f"https://fonts.gstatic.com/s/e/notoemoji/latest/{cp}/512.webp"
            raw = download_bytes(url, f"noto_{cp}.webp", b"RIFF")
            dst = pdir / f"{slug}.gif"
            convert_animated_to_gif(raw, dst, size=144, max_frames=10, colors=95)
            return (
                {
                    "id": f"bi_{pid}_{slug}",
                    "name": label,
                    "file": f"packs/{pid}/{slug}.gif",
                    "mime": "image/gif",
                    "terms": terms,
                },
                dst,
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            results = list(ex.map(process_noto, pack["items"]))
        for rec, path in results:
            items_out.append(rec)
            samples.append(path)
        add_pack_record(pid, pack["name"], items_out, samples)
        noto_names.append(pack["name"])

    # 2. Build Fluent Animated packs (APNG -> animated WebP)
    print(f"Building {len(fa_selected)} Microsoft Fluent Animated packs...")
    fluent_names: list[str] = []
    for pack in fa_selected:
        pid = pack["id"]
        pdir = PACKS_OUT / pid
        pdir.mkdir(parents=True, exist_ok=True)
        items_out = []
        samples = []

        def process_fa(item: tuple[str, str, str, list[str]]) -> tuple[dict[str, Any], Path]:
            slug, label, ename, terms = item
            rel = fa_by_name[ename.lower()]
            url = "https://media.githubusercontent.com/media/microsoft/fluentui-emoji-animated/main/" + quote(rel)
            raw = download_bytes(url, f"fa_{pid}_{slug}.png", b"\x89PNG")
            dst = pdir / f"{slug}.gif"
            convert_animated_to_gif(raw, dst, size=144, max_frames=10, colors=95)
            return (
                {
                    "id": f"bi_{pid}_{slug}",
                    "name": label,
                    "file": f"packs/{pid}/{slug}.gif",
                    "mime": "image/gif",
                    "terms": terms,
                },
                dst,
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
            results = list(ex.map(process_fa, pack["items"]))
        for rec, path in results:
            items_out.append(rec)
            samples.append(path)
        add_pack_record(pid, pack["name"], items_out, samples)
        fluent_names.append(pack["name"])

    # 3. Build Fluent 3D static packs (omitted when 5+ extra illustrated packs are present)
    if f3_selected:
        print(f"Building {len(f3_selected)} Microsoft Fluent 3D packs...")
    for pack in f3_selected:
        pid = pack["id"]
        pdir = PACKS_OUT / pid
        pdir.mkdir(parents=True, exist_ok=True)
        items_out = []
        samples = []

        def process_f3(item: tuple[str, str, str, list[str]]) -> tuple[dict[str, Any], Path]:
            slug, label, ename, terms = item
            rel = f3_by_name[ename.lower()]
            url = "https://raw.githubusercontent.com/microsoft/fluentui-emoji/main/" + quote(rel)
            raw = download_bytes(url, f"f3_{pid}_{slug}.png", b"\x89PNG")
            dst = pdir / f"{slug}.webp"
            save_static_webp(raw, dst, size=224, quality=85)
            return (
                {
                    "id": f"bi_{pid}_{slug}",
                    "name": label,
                    "file": f"packs/{pid}/{slug}.webp",
                    "mime": "image/webp",
                    "terms": terms,
                },
                dst,
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
            results = list(ex.map(process_f3, pack["items"]))
        for rec, path in results:
            items_out.append(rec)
            samples.append(path)
        add_pack_record(pid, pack["name"], items_out, samples)
        fluent_names.append(pack["name"])

    # 4. Build Blobfox packs (Apache 2.0 — animated always kept; static omitted in compact mode)
    print("Building Blobfox packs...")
    blobfox_names: list[str] = []
    # 4a. Animated Blobfox
    pid = "blobfox_anim"
    pdir = PACKS_OUT / pid
    pdir.mkdir(parents=True, exist_ok=True)
    items_out = []
    samples = []
    for slug, label, member_name, terms in BLOBFOX_ANIM_ITEMS:
        raw = bf_tar.extractfile(member_name).read()
        dst = pdir / f"{slug}.gif"
        convert_animated_to_gif(raw, dst, size=144, max_frames=10, colors=95)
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
    add_pack_record(pid, "Blobfox Động", items_out, samples)
    blobfox_names.append("Blobfox Động")

    # 4b. Static Blobfox (only when extra_count < 5)
    if not compact_mode:
        pid = "blobfox_moods"
        pdir = PACKS_OUT / pid
        pdir.mkdir(parents=True, exist_ok=True)
        items_out = []
        samples = []
        for slug, label, member_name, terms in BLOBFOX_STATIC_ITEMS:
            raw = bf_tar.extractfile(member_name).read()
            dst = pdir / f"{slug}.webp"
            save_static_webp(raw, dst, size=224, quality=85)
            items_out.append(
                {
                    "id": f"bi_{pid}_{slug}",
                    "name": label,
                    "file": f"packs/{pid}/{slug}.webp",
                    "mime": "image/webp",
                    "terms": terms,
                }
            )
            samples.append(dst)
        add_pack_record(pid, "Blobfox Vui Nhộn", items_out, samples)
        blobfox_names.append("Blobfox Vui Nhộn")

    # Write catalog.json
    catalog_path = ASSETS_DIR / "catalog.json"
    catalog_path.write_text(
        json.dumps({"version": 1, "packs": catalog_packs}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # Write LICENSES.txt dynamically reflecting the bundled packs
    total_pack_count = len(catalog_packs) + 1
    oss_pack_count = len(noto_names) + len(fluent_names) + len(blobfox_names)
    orig_pack_count = len(original_names)
    licenses_text = f"""GIẤY PHÉP & GHI CÔNG BỘ STICKER MẶC ĐỊNH — STICKER KEYBOARD

Ứng dụng Sticker Keyboard đóng gói sẵn {total_pack_count} bộ sticker/GIF/WebP mặc định (gồm {oss_pack_count} bộ từ các dự án mã nguồn mở có giấy phép cho phép sử dụng thương mại và {orig_pack_count} bộ nhân vật minh họa gốc do Sticker Keyboard thiết kế).

1. Bộ Nhân Vật Minh Họa Gốc Việt Nam (Sticker Keyboard Original Artwork)
   - Các bộ: {", ".join(original_names)}
   - Bản quyền: Sticker Keyboard (Umefor Labs) — Tác phẩm gốc tạo riêng cho ứng dụng.

2. Microsoft Fluent UI Emoji & Fluent UI Emoji Animated
   - Các bộ: {", ".join(fluent_names)}
   - Nguồn: https://github.com/microsoft/fluentui-emoji
            https://github.com/microsoft/fluentui-emoji-animated
   - Bản quyền: Copyright (c) Microsoft Corporation.
   - Giấy phép: MIT License (https://opensource.org/licenses/MIT)
     Cho phép sử dụng, sao chép, chỉnh sửa, phân phối miễn phí kể cả mục đích thương mại, kèm thông báo bản quyền và giấy phép MIT này.

3. Google Noto Emoji Animation
   - Các bộ: {", ".join(noto_names)}
   - Nguồn: https://googlefonts.github.io/noto-emoji-animation/
   - Bản quyền: Google Fonts / Noto Emoji Contributors
   - Giấy phép: Creative Commons Attribution 4.0 International (CC BY 4.0)
     https://creativecommons.org/licenses/by/4.0/
     Đã chuyển đổi kích thước sang định dạng GIF động để tối ưu tương thích bàn phím.

4. Blobfox
   - Các bộ: {", ".join(blobfox_names)}
   - Nguồn: https://github.com/adri326/blobfox
   - Bản quyền: Copyright 2022 The Blobfox Team
   - Giấy phép: Apache License, Version 2.0 (https://www.apache.org/licenses/LICENSE-2.0)
"""
    (ASSETS_DIR / "LICENSES.txt").write_text(licenses_text, encoding="utf-8")

    # Render preview contact sheet (20 rows x 4 columns)
    tile = 140
    label_w = 240
    cols = 4
    rows = len(preview_rows)
    sheet = Image.new("RGB", (label_w + cols * tile + 20, rows * tile + 20), (235, 238, 240))
    sd = ImageDraw.Draw(sheet)
    pfont = _load_font(FONT_BOLD, 20)
    for r_idx, (pname, paths) in enumerate(preview_rows):
        y0 = 10 + r_idx * tile
        # Checkerboard subtle strip behind stickers
        for c_idx in range(cols):
            x0 = label_w + c_idx * tile
            bg_col = (246, 248, 249) if (r_idx + c_idx) % 2 == 0 else (228, 232, 236)
            sd.rectangle((x0 + 4, y0 + 4, x0 + tile - 4, y0 + tile - 4), fill=bg_col)
            if c_idx < len(paths):
                src_im = Image.open(paths[c_idx])
                nf = getattr(src_im, "n_frames", 1)
                if nf > 1:
                    src_im.seek(nf // 2)
                im = src_im.convert("RGBA")
                im.thumbnail((tile - 16, tile - 16), Image.Resampling.LANCZOS)
                px = x0 + (tile - im.width) // 2
                py = y0 + (tile - im.height) // 2
                sheet.paste(im, (px, py), mask=im.getchannel("A"))
        sd.text((16, y0 + tile // 2), f"{r_idx + 1}. {pname}", font=pfont, fill=(32, 46, 40), anchor="lm")

    sheet_path = CACHE_DIR / "preview_sheet.png"
    sheet.save(sheet_path, optimize=True)

    # Stats summary
    total_stickers = sum(len(p["stickers"]) for p in catalog_packs)
    total_bytes = sum(f.stat().st_size for f in ASSETS_DIR.rglob("*") if f.is_file())
    print(f"DONE: {len(catalog_packs)} packs, {total_stickers} new stickers, total assets size = {total_bytes / (1024 * 1024):.2f} MiB")
    print(f"Preview sheet: {sheet_path}")


if __name__ == "__main__":
    build_all()
