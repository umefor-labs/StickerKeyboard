"""Prepare TikTok, Douyin, RedNote, BiliBili, QQ & Capoo sticker/GIF packs for Sticker Keyboard.

Downloads from fast, public GitHub/CDN sources (no auth/CAPTCHA bypass), converts APNGs
to transparent GIF89a animations, renders TikTok's 46 secret emojis to transparent PNGs,
generates 100% Vietnamese chat tags + emoji in tags.json, and packages clean ZIP archives
for local personal import via ZipStickerImporter.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import base64
import html
import io
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from PIL import Image

from fetch_zalo_stickers import encode_animated_gif, validate_gif_stream, write_atomic

DEFAULT_OUT = Path(r"C:\Users\lightknight\Downloads\TikTok-Sticker-Packs")
DEFAULT_ZIP = Path(r"C:\Users\lightknight\Downloads\TikTok-Sticker-Packs.zip")
DEFAULT_TAGS_ZIP = Path(r"C:\Users\lightknight\Downloads\TikTok-Sticker-Tags.zip")
DEFAULT_CACHE = Path(os.environ.get("TEMP", tempfile.gettempdir())) / "sticker_keyboard_tiktok_cache"

AUG_RAW_BASE = "https://raw.githubusercontent.com/Augenstern-O/Stickers/main/"
HNLY_INFO_URL = "https://raw.githubusercontent.com/hnlyzxf/douyin-emoji/main/info.json"
TIKTOK_ZIP_URL = "https://codeload.github.com/boqingren/tiktok-emojis/zip/refs/heads/main"
CAPOO_GALLERY_JSON = "https://cst-cat.github.io/capoo-gallery/data/gallery.json"
CAPOO_GIF_BASE = "https://cst-cat.github.io/capoo-gallery/gifs/"

HEADERS = {"User-Agent": "StickerKeyboard/1.0"}
CJK_RE = re.compile(r"[\u3400-\u9fff\uf900-\ufaff]")
CLEAN_STEM_RE = re.compile(r"[^a-z0-9]+")

DOUYIN_CATEGORIES: dict[str, str] = {
    "cuoi": "TikTok Douyin - Cười & Vui",
    "khoc": "TikTok Douyin - Khóc & Tủi Thân",
    "quao": "TikTok Douyin - Quạo & Khịa",
    "yeu": "TikTok Douyin - Yêu & Thả Thính",
    "meme": "TikTok Douyin - Meme & Hóng Drama",
    "chao": "TikTok Douyin - Chào Hỏi & Tương Tác",
    "doi": "TikTok Douyin - Đời Sống & Ăn Uống",
    "le": "TikTok Douyin - Lễ Hội & Đặc Biệt",
}

# All 46 hidden TikTok comment emojis from boqingren/tiktok-emojis
TIKTOK_46_TAGS: dict[str, list[str]] = {
    "angel": ["thiên thần", "ngoan hiền", "ngây thơ", "thiện lành", "trong sáng", "angel", "[angel]", "😇", "👼"],
    "angry": ["tức giận", "quạo", "bực mình", "cáu", "giận dỗi", "angry", "[angry]", "😠", "😡"],
    "astonish": ["sửng sốt", "ngỡ ngàng", "bất ngờ", "hết hồn", "sốc", "astonish", "[astonish]", "😲", "😮"],
    "awkward": ["ngượng", "sượng trân", "khó xử", "đổ mồ hôi", "ngại ghê", "awkward", "[awkward]", "😅", "😬"],
    "blink": ["nháy mắt", "thả thính", "ra hiệu", "tinh nghịch", "chớp mắt", "blink", "[blink]", "😉"],
    "complacent": ["tự đắc", "đắc ý", "nhếch mép", "ngầu", "khinh khỉnh", "complacent", "[complacent]", "😏"],
    "cool": ["ngầu", "đeo kính", "chất chơi", "ngầu đét", "bad boy", "cool", "[cool]", "😎"],
    "cry": ["khóc lóc", "hu hu", "buồn quá", "rơi nước mắt", "khóc ròng", "cry", "[cry]", "😭", "😢"],
    "cute": ["dễ thương", "đáng yêu", "cute", "kawaii", "ngoan xinh yêu", "[cute]", "🥺", "🥰"],
    "disdain": ["khinh bỉ", "lườm", "liếc mắt", "chê", "coi thường", "disdain", "[disdain]", "😒", "🙄"],
    "drool": ["chảy nước dãi", "thèm", "mê mẩn", "mlem", "ngon quá", "drool", "[drool]", "🤤"],
    "embarassed": ["xấu hổ", "ngại ngùng", "đỏ mặt", "e thẹn", "quê", "embarassed", "[embarassed]", "😳", "🙈"],
    "evil": ["gian tà", "cười đểu", "ác quỷ", "mưu mô", "nguy hiểm", "evil", "[evil]", "😈"],
    "excited": ["háo hức", "phấn khích", "vui quá", "hưng phấn", "mắt sáng", "excited", "[excited]", "🤩", "😆"],
    "facewithrollingeyes": ["đảo mắt", "cạn lời", "bó tay", "ngán ngẩm", "khinh", "rolling eyes", "[facewithrollingeyes]", "🙄"],
    "flushed": ["bối rối", "ngại", "đỏ mặt", "ngập ngừng", "thẹn thùng", "flushed", "[flushed]", "😳", "☺️"],
    "funnyface": ["mặt hề", "tấu hài", "lè lưỡi", "trêu chọc", "lầy lội", "funnyface", "[funnyface]", "😜", "🤪"],
    "greedy": ["tham tiền", "mê tiền", "đô la", "lúa về", "giàu sang", "greedy", "[greedy]", "🤑", "💸"],
    "happy": ["hạnh phúc", "vui vẻ", "cười tươi", "tươi rói", "yêu đời", "happy", "[happy]", "😄", "😁"],
    "hehe": ["cười tủm tỉm", "hehe", "hì hì", "nhẹ nhàng", "ngượng cười", "[hehe]", "🤭", "😄"],
    "joyful": ["vui sướng", "cười sảng", "phởn", "tít mắt", "rạng rỡ", "joyful", "[joyful]", "😁", "🥳"],
    "laugh": ["cười lớn", "haha", "cười to", "buồn cười", "hahaha", "laugh", "[laugh]", "😆", "😂"],
    "laughwithtears": ["cười ra nước mắt", "cười xỉu", "cười ẻ", "hahaha", "xỉu ngang", "lmao", "[laughwithtears]", "😂", "🤣"],
    "loveface": ["mắt trái tim", "u mê", "si tình", "thích quá", "yêu lắm", "loveface", "[loveface]", "😍", "❤️"],
    "lovely": ["hôn gió", "thơm cái", "yêu thương", "chụt chụt", "dễ thương", "lovely", "[lovely]", "😘", "💕"],
    "nap": ["buồn ngủ", "ngủ gật", "mệt quá", "khò khò", "ngủ ngon", "nap", "[nap]", "😴", "💤"],
    "pride": ["kiêu hãnh", "tự hào", "khệnh", "chảnh", "nâng mũi", "pride", "[pride]", "😤", "😌"],
    "proud": ["tự hào", "oách xà lách", "cười khẩy", "vinh dự", "ngon lành", "proud", "[proud]", "😏", "😎"],
    "rage": ["nổi điên", "nộ khí", "chửi thề", "bùng cháy", "tức điên", "rage", "[rage]", "🤬", "💢"],
    "scream": ["hét lên", "hoảng loạn", "trời ơi", "toang rồi", "sợ quá", "scream", "[scream]", "😱", "😫"],
    "shock": ["sốc nặng", "giật mình", "choáng", "đứng hình", "sững sờ", "shock", "[shock]", "😱", "🤯"],
    "shout": ["hét lớn", "la ó", "gào thét", "bực bội", "hờn dỗi", "shout", "[shout]", "😡", "🗣️"],
    "slap": ["vả mặt", "tát cho phát", "đau điếng", "quê độ", "sưng má", "slap", "[slap]", "👋", "💥"],
    "smile": ["mỉm cười", "tươi cười", "thân thiện", "ok bạn", "vui vẻ", "smile", "[smile]", "🙂", "😊"],
    "smileface": ["cười hiền", "cười mỉm", "ngoan ngoãn", "lịch sự", "vui", "smileface", "[smileface]", "😊", "☺️"],
    "speechless": ["cạn lời", "á khẩu", "hết nói nổi", "đứng hình", "bó tay", "speechless", "[speechless]", "😶", "😐"],
    "stun": ["đơ người", "choáng váng", "ngơ ngác", "đứng máy", "loading", "stun", "[stun]", "😵", "😳"],
    "sulk": ["dỗi rồi", "hờn dỗi", "bĩu môi", "không thèm", "quạo nhẹ", "sulk", "[sulk]", "😤", "😒"],
    "suprised": ["ngạc nhiên", "ồ wao", "bất ngờ", "ủa gì vậy", "surprised", "suprised", "[suprised]", "😮", "😯"],
    "tears": ["rơm rớm", "cảm động", "mếu máo", "long lanh", "khóc thầm", "tears", "[tears]", "🥹", "😢"],
    "thinking": ["suy nghĩ", "ngẫm nghĩ", "thắc mắc", "nghi ngờ", "hmm", "thinking", "[thinking]", "🤔"],
    "weep": ["khóc nức nở", "tủi thân", "mếu", "thương quá", "sụt sùi", "weep", "[weep]", "😭", "😿"],
    "wicked": ["cười nham hiểm", "đểu cáng", "nhếch mép", "tinh quái", "lém lỉnh", "wicked", "[wicked]", "😏", "😈"],
    "wow": ["wao", "trời ơi", "bất ngờ", "siêu đỉnh", "kinh ngạc", "wow", "[wow]", "🤩", "😮"],
    "wronged": ["tủi thân", "oan ức", "làm nũng", "chọc ngón tay", "xin lỗi mà", "wronged", "[wronged]", "🥺", "👉👈"],
    "yummy": ["ngon tuyệt", "mlem", "thèm thuồng", "đói bụng", "chén thôi", "yummy", "[yummy]", "😋", "🤤"],
}

# Full semantic mapping: label -> (douyin_category, [Vietnamese chat tags + emoji])
# Covers 100% unique labels across Douyin, RedNote, BiliBili TV, and QQ sticker sets.
ZH_MAP: dict[str, tuple[str, list[str]]] = {
    # ASCII / Alphanumeric / Emoji labels
    "18禁": ("le", ["18+", "cấm trẻ em", "nsfw", "hư hỏng", "ngại quá", "🔞"]),
    "6": ("meme", ["đỉnh", "ghê vậy", "hay quá", "số 6", "pro", "666", "👍", "🔥"]),
    "666": ("meme", ["đỉnh cao", "quá đỉnh", "mãi đỉnh", "pro", "chất lừ", "666", "🔥", "🤙"]),
    "NO": ("chao", ["không", "từ chối", "no", "không nha", "sai rồi", "🙅", "❌"]),
    "OK": ("chao", ["ok", "đồng ý", "duyệt", "ổn áp", "chốt đơn", "oke", "👌", "✅"]),
    "OMG": ("meme", ["trời ơi", "ối giời ơi", "omg", "sốc quá", "hết hồn", "😱", "🤯"]),
    "V5": ("meme", ["oách", "uy lực", "đỉnh cao", "đại ca", "v5", "😎", "💪"]),
    "What": ("meme", ["cái gì", "ủa gì vậy", "gì cơ", "what", "ngơ ngác", "🤨", "❓"]),
    "YES": ("chao", ["có", "đồng ý", "yes", "chốt", "chuẩn rồi", "👍", "🙆"]),
    "YYDS": ("meme", ["mãi đỉnh", "huyền thoại", "yyds", "đỉnh của chóp", "tuyệt đối", "👑", "🔥"]),
    "doge": ("meme", ["doge", "cà khịa", "cười nhếch mép", "ngáo", "hóng biến", "troll", "😏", "🐶"]),
    "emm": ("meme", ["ừm", "hmmm", "khó nói", "cạn lời", "ngập ngừng", "emm", "😐", "🤔"]),
    "emo": ("khoc", ["emo", "suy", "buồn bã", "tâm trạng", "trầm cảm nhẹ", "😔", "🌧️"]),
    "nonono": ("quao", ["không đâu", "đừng hòng", "lắc đầu", "từ chối", "no no", "🙅"]),
    "tui": ("quao", ["xì", "khinh", "bĩu môi", "ghét", "lêu lêu", "😤", "💦"]),
    "wink": ("yeu", ["nháy mắt", "thả thính", "chớp mắt", "tinh nghịch", "wink", "😉"]),
    "🎌": ("le", ["lễ hội", "cổ vũ", "cờ hoa", "chúc mừng", "tiệc tùng", "🎌", "🎉"]),

    # Expressions & Emotions (A -> Z by Hanzi)
    "一头乱麻": ("quao", ["rối não", "loạn hết cả lên", "đau đầu", "rối bời", "quá tải", "😵‍💫"]),
    "一起嗨": ("cuoi", ["quẩy lên", "vui lên nào", "nhảy múa", "ăn chơi", "chill", "🥳", "💃"]),
    "七娃": ("le", ["hồ lô", "nhân vật", "bảy anh em", "hoạt hình", "ngầu", "✨"]),
    "三娃": ("le", ["hồ lô", "mạnh mẽ", "nhân vật", "hoạt hình", "cứng cáp", "💪"]),
    "上岸": ("le", ["đậu rồi", "qua môn", "thành công", "về bờ", "cập bến", "🎓", "🎉"]),
    "上链接": ("doi", ["lên link", "mua ngay", "chốt đơn", "săn sale", "tiktok shop", "🛒", "💸"]),
    "下雪": ("le", ["tuyết rơi", "mùa đông", "lạnh quá", "giáng sinh", "lãng mạn", "❄️", "☃️"]),
    "不信谣言": ("meme", ["không tin", "tỉnh táo", "bịp à", "fake news", "xạo ke", "🤨", "🙅"]),
    "不对不对": ("quao", ["sai rồi", "không đúng", "lắc đầu", "sai bét", "nhầm rồi", "❌", "🙅"]),
    "不是吧": ("meme", ["không thể nào", "thật luôn hả", "ủa trời", "ảo vậy", "cạn lời", "😳", "😱"]),
    "中!": ("cuoi", ["trúng rồi", "chuẩn", "ok luôn", "đỉnh", "ngon lành", "🎯", "👍"]),
    "举手": ("chao", ["giơ tay", "em đây", "có mặt", "xin phát biểu", "đồng ý", "🙋"]),
    "举杯邀月": ("le", ["nâng ly", "trung thu", "uống rượu", "chill", "ngắm trăng", "🥂", "🌕"]),
    "举牌牌": ("chao", ["giơ bảng", "cổ vũ", "chấm điểm", "ủng hộ", "fan cứng", "🪧", "✨"]),
    "举重": ("doi", ["tập tạ", "mạnh mẽ", "cố lên", "gym", "gồng", "🏋️", "💪"]),
    "么么哒": ("yeu", ["chụt chụt", "hôn cái", "thơm má", "yêu lắm", "moah", "😘", "💋"]),
    "乌鲁鲁": ("le", ["nhân vật", "ululu", "game", "đặc nhiệm", "ngầu", "🎮"]),
    "乒乓球": ("doi", ["bóng bàn", "thể thao", "chơi bóng", "năng động", "🏓"]),
    "九转大肠": ("meme", ["khó nuốt", "căng thẳng", "cười sượng", "ẩm thực meme", "mặn mòi", "😅", "🍲"]),
    "买买买": ("doi", ["mua mua mua", "chốt đơn", "shopping", "săn sale", "tiêu tiền", "🛍️", "💳"]),
    "买爆": ("doi", ["chốt đơn", "mua hết", "quá xịn", "cháy hàng", "săn sale", "🛍️", "🔥"]),
    "二哈": ("meme", ["husky", "ngáo ngơ", "ngáo đá", "chó ngáo", "tấu hài", "🐺", "🤪"]),
    "二娃": ("le", ["hồ lô", "mắt tinh", "nhân vật", "soi kỹ", "hoạt hình", "👀"]),
    "互粉": ("chao", ["theo dõi chéo", "follow nha", "kết bạn", "tương tác", "tăng follow", "🤝", "❤️"]),
    "五娃": ("le", ["hồ lô", "phun nước", "nhân vật", "hoạt hình", "✨"]),
    "亲": ("yeu", ["hôn", "thơm", "yêu thương", "chụt", "tình cảm", "😘"]),
    "亲一个": ("yeu", ["hôn một cái", "thơm nào", "chụt chụt", "yêu quá", "😘", "💋"]),
    "亲亲": ("yeu", ["hôn hôn", "chụt chụt", "thơm má", "nũng nịu", "yêu", "😘", "💕"]),
    "仔细分析": ("meme", ["phân tích kỹ", "soi xét", "suy luận", "thám tử", "đeo kính", "🧐", "🔍"]),
    "他急了": ("meme", ["nó cay rồi", "cay cú", "nóng vội", "khịa", "haha", "😏", "🔥"]),
    "仙女散花": ("le", ["tung hoa", "tiên nữ", "chúc mừng", "rực rỡ", "lấp lánh", "🌸", "✨"]),
    "企鹅流泪": ("khoc", ["chim cánh cụt khóc", "rơi nước mắt", "tủi thân", "buồn quá", "🐧", "😭"]),
    "企鹅爱心": ("yeu", ["chim cánh cụt thả tim", "yêu thương", "tặng tim", "dễ thương", "🐧", "❤️"]),
    "企鹅笑哭": ("cuoi", ["chim cánh cụt cười xỉu", "mắc cười", "haha", "cười bể bụng", "🐧", "😂"]),
    "休假了": ("doi", ["nghỉ phép", "đi chơi", "xả hơi", "nghỉ lễ", "tự do rồi", "🏖️", "✈️"]),
    "优雅": ("cuoi", ["thanh lịch", "quý tộc", "tao nhã", "sang chảnh", "uống trà", "☕", "🧐"]),
    "你不大行": ("quao", ["hơi yếu nha", "không ổn rồi", "gà quá", "chê nha", "👎", "😏"]),
    "你懂的": ("meme", ["bạn hiểu mà", "nháy mắt", "bí mật", "tự hiểu nha", "ẩn ý", "😏", "😉"]),
    "你真棒棒": ("chao", ["bạn giỏi quá", "tuyệt vời", "đỉnh quá", "vỗ tay", "giơ ngón cái", "👍", "👏"]),
    "便便": ("meme", ["cục phân", "cứt", "thối quá", "tào lao", "bựa", "💩"]),
    "做鬼脸": ("cuoi", ["làm mặt quỷ", "trêu chọc", "lè lưỡi", "lầy lội", "😜", "🤪"]),
    "停机": ("khoc", ["hết pin", "đứng máy", "sập nguồn", "tạm dừng", "quá tải", "🪫", "😵"]),
    "偷偷爱": ("yeu", ["yêu thầm", "thích trộm", "ngại ngùng", "trái tim", "🥰", "💓"]),
    "偷感": ("meme", ["lén lút", "nhìn trộm", "rình mò", "ngượng", "thầm kín", "👀", "🫣"]),
    "偷笑": ("cuoi", ["cười trộm", "cười tủm", "hí hí", "khúc khích", "hóng hớt", "🤭", "😏"]),
    "傲慢": ("quao", ["kiêu ngạo", "chảnh", "khinh người", "lên mặt", "coi thường", "😒", "😤"]),
    "元宝": ("le", ["thỏi vàng", "phát tài", "giàu sang", "tiền tài", "tài lộc", "🪙", "🧧"]),
    "光头强": ("le", ["anh trọc", "hoạt hình", "tấu hài", "boonie bears", "🪵"]),
    "兔来": ("le", ["năm mèo", "thỏ tới", "tài lộc", "chúc tết", "dễ thương", "🐰", "🧧"]),
    "关注我": ("chao", ["follow mình nha", "theo dõi", "kết nối", "fan cứng", "🔔", "❤️"]),
    "再见": ("chao", ["tạm biệt", "bye bye", "bai bai", "gặp lại sau", "vẫy tay", "👋"]),
    "冒汗": ("meme", ["toát mồ hôi", "lo lắng", "căng thẳng", "sượng", "ngại", "😅", "😰"]),
    "冒泡": ("chao", ["ngoi lên", "chào mọi người", "lâu quá không gặp", "điểm danh", "🫧", "👋"]),
    "军大衣": ("doi", ["áo bông", "lạnh quá", "mùa đông", "rét mướt", "ấm áp", "🧥", "❄️"]),
    "冰淇淋": ("doi", ["kem", "mát lạnh", "đồ ngọt", "ăn vặt", "ngon", "🍦"]),
    "冰糖葫芦": ("doi", ["kẹo hồ lô", "ăn vặt", "ngọt ngào", "tráng miệng", "🍡"]),
    "冲": ("cuoi", ["xung phong", "chiến thôi", "tiến lên", "chạy ngay", "máu lửa", "🔥", "💨"]),
    "冷汗": ("quao", ["mồ hôi lạnh", "toang rồi", "rén", "ngại quá", "sợ", "😰", "😓"]),
    "冷漠": ("quao", ["lạnh nhạt", "vô cảm", "mặt đơ", "kệ xác", "bơ đi", "😐", "😑"]),
    "凋谢": ("khoc", ["hoa tàn", "buồn bã", "hết hy vọng", "tổn thương", "suy", "🥀"]),
    "减一": ("meme", ["trừ 1", "-1", "bớt đi", "mất điểm", "giảm", "➖"]),
    "凝视": ("meme", ["nhìn chằm chằm", "soi kỹ", "cảnh giác", "im lặng", "👀", "😐"]),
    "出去玩": ("cuoi", ["đi chơi", "quẩy thôi", "du lịch", "xả stress", "vui vẻ", "🎒", "🥳"]),
    "击掌": ("chao", ["đập tay", "high five", "ăn ý", "đồng đội", "tuyệt", "🙌", "👏"]),
    "刀": ("quao", ["cầm dao", "dọa chém", "cảnh cáo", "tới số", "cay rồi", "🔪", "😡"]),
    "别发癫了": ("quao", ["đừng điên nữa", "tỉnh lại đi", "khùng hả", "bớt làm trò", "bó tay", "🙄", "🤦"]),
    "别说了": ("quao", ["đừng nói nữa", "im đi", "ngưng ngay", "ngại chết", "cạn lời", "🤐", "🙉"]),
    "别说话": ("quao", ["im lặng", "đừng nói", "suỵt", "bịt miệng", "🤫", "🤐"]),
    "别走": ("khoc", ["đừng đi mà", "ở lại đi", "níu kéo", "buồn lắm", "nhớ", "🥺", "😭"]),
    "加一": ("chao", ["cộng 1", "+1", "tôi cũng vậy", "đồng tình", "chuẩn luôn", "➕", "🙋"]),
    "加功德": ("meme", ["tăng công đức", "tích đức", "gõ mõ", "thành tâm", "công đức +1", "🪵", "🙏"]),
    "加好友": ("chao", ["kết bạn nha", "add friend", "làm quen", "nhắn tin", "🤝", "➕"]),
    "加油": ("chao", ["cố lên", "fighting", "chiến thắng", "ủng hộ", "quyết tâm", "💪", "🔥"]),
    "加鸡腿": ("cuoi", ["thêm đùi gà", "thưởng lớn", "xuất sắc", "quá khen", "đỉnh", "🍗", "👏"]),
    "助威": ("cuoi", ["cổ vũ", "cố lên", "hò reo", "ủng hộ", "nhiệt tình", "📣", "🙌"]),
    "勤洗手": ("doi", ["rửa tay", "sạch sẽ", "vệ sinh", "an toàn", "🧼", "💧"]),
    "勾引": ("yeu", ["quyến rũ", "thả thính", "mời gọi", "nháy mắt", "tán tỉnh", "😏", "😘"]),
    "千金淑猫": ("le", ["tiểu thư mèo", "quý tộc", "dễ thương", "mèo sang chảnh", "🐱", "🎀"]),
    "卖萌": ("yeu", ["làm nũng", "giả nai", "dễ thương", "cute phô mai que", "🥺", "🎀"]),
    "厉害了": ("cuoi", ["giỏi quá trời", "đỉnh thực sự", "pro quá", "nể phục", "bái phục", "👏", "🔥"]),
    "去污粉": ("meme", ["tẩy não", "rửa mắt", "trong sáng lại đi", "quá đen tối", "🫧", "🧼"]),
    "又是早八": ("khoc", ["lại học sáng sớm", "ngủ không đủ", "oải quá", "đi làm sớm", "buồn ngủ", "😴", "😭"]),
    "双手合十": ("chao", ["chắp tay", "cảm ơn", "xin lỗi", "cầu nguyện", "làm ơn", "🙏"]),
    "发": ("le", ["phát tài", "giàu to", "may mắn", "mạt chược", "lộc lá", "🀄", "🧧"]),
    "发呆": ("meme", ["ngẩn ngơ", "đờ đẫn", "ngồi thẩn thờ", "treo máy", "ơ", "😶", "💭"]),
    "发射爱心": ("yeu", ["bắn tim", "thả tim", "yêu nhiều lắm", "tặng tim", "🫶", "💕"]),
    "发怒": ("quao", ["nổi giận", "bực bội", "quạo rồi", "bốc hỏa", "tức", "😡", "💢"]),
    "发抖": ("khoc", ["run rẩy", "sợ hãi", "lạnh run", "hoảng sợ", "rén ngang", "🥶", "😨"]),
    "变形": ("meme", ["biến hình", "méo mặt", "hoảng hốt", "ảo ma", "😵‍💫"]),
    "变猪猪": ("meme", ["hóa heo", "heo con", "lười như heo", "ăn ngủ", "🐷", "🐽"]),
    "可怜": ("khoc", ["tội nghiệp", "thương quá", "long lanh", "năn nỉ", "tủi thân", "🥺", "😢"]),
    "可爱": ("yeu", ["dễ thương", "cute", "xinh xắn", "đáng yêu quá", "🥰", "✨"]),
    "右亲亲": ("yeu", ["hôn sang phải", "thơm cặp", "tình cảm", "chụt", "😘"]),
    "右哼哼": ("quao", ["hừ phải", "dỗi nhẹ", "quay mặt", "khinh", "😤"]),
    "右拜年": ("le", ["chúc tết phải", "cung hỉ", "lì xì", "năm mới", "🧧", "🎊"]),
    "右边": ("meme", ["bên phải", "chỉ sang phải", "nhìn bên cạnh", "👉"]),
    "叹气": ("khoc", ["thở dài", "chán nản", "bất lực", "ngán ngẩm", "buồn", "😮‍💨", "😔"]),
    "吃月饼": ("le", ["ăn bánh trung thu", "trung thu", "rằm tháng tám", "ngon", "🥮", "🌕"]),
    "吃瓜": ("meme", ["hóng drama", "ăn dưa", "hóng biến", "ngồi xem kịch", "tám chuyện", "🍉", "👀"]),
    "吃瓜群众": ("meme", ["quần chúng hóng biến", "ăn dưa", "hóng drama", "đông vui", "🍉", "🫣"]),
    "吃粽子": ("le", ["ăn bánh ú", "đoan ngọ", "tết đoan ngọ", "ngon", "🥟", "🌿"]),
    "吃糖": ("doi", ["ăn kẹo", "ngọt ngào", "đồ ngọt", "vui vẻ", "🍬", "🍭"]),
    "吃饺子": ("le", ["ăn sủi cảo", "ăn bánh", "ấm cúng", "tết đến rồi", "🥟"]),
    "吉吉国王": ("meme", ["vua khỉ", "tấu hài", "bá đạo", "trẩu", "hề hước", "🐒", "👑"]),
    "同你玩": ("cuoi", ["chơi cùng bạn", "vui vẻ", "tụ tập", "giải trí", "🎉", "🤗"]),
    "吐": ("quao", ["buồn nôn", "óe", "ghê quá", "ngán tận cổ", "muốn ói", "🤮", "🤢"]),
    "吐彩虹": ("cuoi", ["nôn cầu vồng", "quá cute", "phấn khích", "lộng lẫy", "🌈", "🤩"]),
    "吐舌": ("cuoi", ["lè lưỡi", "trêu ngươi", "tinh nghịch", "ble", "😛", "😝"]),
    "吐舌头": ("cuoi", ["lè lưỡi", "lầy lội", "ghẹo gan", "troll", "😜", "😛"]),
    "吐舌小狗": ("cuoi", ["cún lè lưỡi", "chó con", "đáng yêu", "vui vẻ", "🐶", "😛"]),
    "吐血": ("khoc", ["hộc máu", "phun máu", "quá sốc", "tức muốn xỉu", "toang", "🩸", "😵"]),
    "吓": ("khoc", ["hết hồn", "giật mình", "hoảng hốt", "sợ quá", "ối trời", "😱", "😨"]),
    "吧唧": ("yeu", ["chụt cái", "hôn chụt", "dễ thương", "nhai ngon", "😘", "😋"]),
    "含泪剁手": ("khoc", ["khóc mà vẫn mua", "chốt đơn trong nước mắt", "viêm màng túi", "hết tiền", "😭", "💸"]),
    "听歌": ("doi", ["nghe nhạc", "chill", "đeo tai nghe", "thư giãn", "bài hát hay", "🎧", "🎵"]),
    "呃": ("meme", ["ờm", "á à", "ngại quá", "đơ người", "khó nói", "😬", "😐"]),
    "呆": ("meme", ["ngây người", "đơ mặt", "ngáo", "trống rỗng", "ngơ ngác", "😶", "😳"]),
    "呆住": ("meme", ["đứng hình", "sững sờ", "hóa đá", "đơ mất tiêu", "😲", "🗿"]),
    "呜呜呜": ("khoc", ["hu hu hu", "khóc lớn", "tủi thân", "buồn quá", "đau lòng", "😭", "😿"]),
    "呲牙": ("cuoi", ["cười toe toét", "nhe răng", "hớn hở", "vui ghê", "haha", "😁"]),
    "呵呵哒": ("quao", ["cười khẩy", "nhạt nhẽo", "kệ đi", "miễn cưỡng", "xì", "🙂", "😒"]),
    "和你聊天": ("chao", ["nhắn tin với bạn", "tám chuyện", "hóng hớt", "trò chuyện", "💬", "😊"]),
    "咒骂": ("quao", ["chửi thề", "tức điên", "nộ khí", "gắt quá", "cáu tiết", "🤬", "💢"]),
    "咖啡": ("doi", ["uống cà phê", "tỉnh táo", "cày deadline", "chill", "coffee", "☕"]),
    "咦": ("meme", ["ủa", "lạ nhỉ", "hả", "nghi ngờ", "thắc mắc", "🤨", "🤔"]),
    "哇": ("cuoi", ["wao", "trời ơi", "đẹp quá", "ngạc nhiên", "thích quá", "🤩", "😮"]),
    "哈欠": ("doi", ["ngáp", "buồn ngủ quá", "mệt mỏi", "ngủ thôi", "oải", "🥱", "😴"]),
    "哦": ("meme", ["ờ", "vậy hả", "biết rồi", "hờ hững", "nhạt", "😐", "🙂"]),
    "哦呦": ("meme", ["ối dồi ôi", "ghê nha", "wao", "chà chà", "😮", "😏"]),
    "哭哭": ("khoc", ["khóc nhè", "buồn", "hu hu", "nước mắt", "dỗi", "😭", "😢"]),
    "哭惹": ("khoc", ["khóc rồi nè", "buồn ghê", "tủi thân", "dỗi", "😭", "🥺"]),
    "唐老鸭": ("le", ["vịt donald", "disney", "hoạt hình", "dễ thương", "🦆"]),
    "啤酒": ("doi", ["uống bia", "nhậu thôi", "dô", "chén anh chén em", "zô", "🍺", "🍻"]),
    "啪啪打脸": ("meme", ["vả mặt", "bẽ mặt", "quê chưa", "tự vả", "chát chúa", "👏", "👋"]),
    "喜羊羊": ("le", ["cừu vui vẻ", "hoạt hình", "thông minh", "dễ thương", "🐑"]),
    "喝奶茶": ("doi", ["uống trà sữa", "trà sữa full topping", "ngon", "chill", "mập", "🧋"]),
    "喝彩": ("cuoi", ["hoan hô", "vỗ tay", "tuyệt vời", "chúc mừng", "👏", "🎉"]),
    "喵喵": ("yeu", ["meo meo", "mèo con", "cute", "dễ thương", "nũng nịu", "🐱", "🥰"]),
    "喷血": ("yeu", ["xịt máu mũi", "quá mê", "đẹp xỉu", "nóng bỏng", "choáng", "🩸", "😍"]),
    "嗨": ("chao", ["hi", "hello", "xin chào", "chào bạn", "lâu rồi không gặp", "👋"]),
    "嗨起来": ("cuoi", ["quẩy lên", "vui hết nấc", "sôi động", "party", "🥳", "🪩"]),
    "嘘": ("chao", ["suỵt", "im lặng", "giữ bí mật", "nói nhỏ thôi", "🤫"]),
    "嘻嘻": ("cuoi", ["hì hì", "cười khúc khích", "vui", "tinh nghịch", "tủm tỉm", "😁", "🤭"]),
    "嘿哈": ("cuoi", ["hây ha", "tung chưởng", "nhiệt huyết", "võ thuật", "vui", "🥋", "😆"]),
    "四娃": ("le", ["hồ lô", "phun lửa", "nhân vật", "hoạt hình", "🔥"]),
    "囧": ("meme", ["ngượng ngùng", "bó tay", "xu cà na", "khó đỡ", "hết nói", "😓", "😅"]),
    "困": ("doi", ["buồn ngủ", "mắt díp lại", "mệt", "muốn ngủ", "gục", "😴", "😪"]),
    "圣诞帽": ("le", ["mũ noel", "giáng sinh", "christmas", "lễ hội", "mùa đông", "🎅", "🎄"]),
    "圣诞树": ("le", ["cây thông noel", "giáng sinh", "quà tặng", "noel", "🎄", "🎁"]),
    "在线吃瓜": ("meme", ["hóng biến trực tuyến", "ăn dưa", "ngồi hóng", "drama", "🍉", "👀"]),
    "坏笑": ("meme", ["cười gian", "cười đểu", "tinh ranh", "nham hiểm", "hahaha", "😏", "😈"]),
    "坚强": ("khoc", ["mạnh mẽ lên", "cười trong nước mắt", "ổn mà", "không sao đâu", "cố gắng", "🥲", "💪"]),
    "坚毅": ("quao", ["kiên định", "nghiêm túc", "quyết tâm", "ánh mắt sắc lẹm", "ngầu", "😤", "💪"]),
    "垃圾": ("quao", ["đồ rác rưởi", "phế", "chê", "dở tệ", "vứt đi", "🗑️", "😒"]),
    "夏奇羊": ("le", ["ca sĩ gazelle", "zootopia", "lấp lánh", "ngôi sao", "✨", "🎵"]),
    "大哭": ("khoc", ["khóc lớn", "òa khóc", "hu hu hu", "thảm thương", "đau khổ", "😭"]),
    "大圣吃桃": ("le", ["tôn ngộ không", "ăn đào", "tề thiên", "ngon", "🍑", "🐒"]),
    "大圣小庙": ("le", ["miếu nhỏ", "ngộ không", "chùa", "tâm linh", "⛩️", "🐒"]),
    "大娃": ("le", ["hồ lô cả", "đại ca", "khổng lồ", "mạnh mẽ", "💪"]),
    "大展宏兔": ("le", ["chúc tết thỏ", "thành công", "phát đạt", "năm mới", "🐰", "🧧"]),
    "大怨种": ("khoc", ["số nhọ", "oán hận", "kẻ chịu trận", "xu cà na", "bị lừa", "🤡", "😭"]),
    "大笑": ("cuoi", ["cười lớn", "cười sảng khoái", "haha", "hahaha", "vui quá", "😄", "😆"]),
    "大金牙": ("cuoi", ["cười khoe răng", "giàu sang", "lấp lánh", "hớn hở", "😁", "✨"]),
    "太头疼": ("quao", ["đau đầu quá", "nhức đầu", "stress", "bó tay", "mệt mỏi", "🤯", "🤦"]),
    "太头秃": ("khoc", ["rụng hết tóc", "hói đầu", "deadline", "stress quá", "áp lực", "👴", "😭"]),
    "太好笑": ("cuoi", ["mắc cười quá", "cười xỉu", "hài vãi", "bể bụng", "😂", "🤣"]),
    "太气了": ("quao", ["tức muốn chết", "quạo cực độ", "cay cú", "nóng máu", "😡", "🤬"]),
    "太沧桑": ("khoc", ["tiều tụy", "bạc đầu", "trải đời", "mệt mỏi quá", "hết sức", "🚬", "😔"]),
    "太白金星": ("le", ["thái bạch kim tinh", "tiên ông", "hiền lành", "tây du ký", "🧙‍♂️"]),
    "太赞了": ("cuoi", ["tuyệt vời", "xuất sắc", "quá đỉnh", "like mạnh", "chuẩn", "👍", "🌟"]),
    "太阳": ("chao", ["mặt trời", "chói chang", "ngày mới", "năng lượng", "ấm áp", "☀️"]),
    "失望": ("khoc", ["thất vọng", "hụt hẫng", "chán nản", "buồn", "mất niềm tin", "😞", "😔"]),
    "失眠": ("khoc", ["mất ngủ", "trằn trọc", "thức đêm", "mắt thâm", "không ngủ được", "🐼", "🌙"]),
    "头秃": ("khoc", ["trọc đầu", "rụng tóc", "chạy deadline", "học hành căng", "stress", "🤦", "😭"]),
    "夺金": ("le", ["huy chương vàng", "vô địch", "top 1", "chiến thắng", "đỉnh", "🥇", "🏆"]),
    "奇奇蒂蒂": ("le", ["chip và dale", "sóc chuột", "dễ thương", "disney", "🐿️"]),
    "奋斗": ("chao", ["phấn đấu", "cố gắng", "nỗ lực", "cày cuốc", "quyết tâm", "💪", "🔥"]),
    "奖牌": ("le", ["huy chương", "khen thưởng", "chiến thắng", "tuyệt vời", "🏅", "🏆"]),
    "奥特笑哭": ("cuoi", ["siêu nhân cười xỉu", "ultraman haha", "tấu hài", "bá đạo", "😂"]),
    "奶茶": ("doi", ["trà sữa", "ngọt ngào", "nghiện trà sữa", "uống thôi", "🧋"]),
    "奸笑": ("meme", ["cười nham hiểm", "cười gian", "âm mưu", "hihi", "😏", "😈"]),
    "好兄弟": ("chao", ["anh em tốt", "chiến hữu", "bro", "thân thiết", "khoác vai", "🤝", "🫂"]),
    "好开心": ("cuoi", ["vui quá trời", "hạnh phúc", "sướng rơn", "tươi rói", "😄", "🥳"]),
    "好想吃": ("doi", ["thèm quá", "muốn ăn", "đói bụng", "chảy dãi", "ngon quá", "🤤", "😋"]),
    "好想要": ("yeu", ["muốn quá đi", "thèm lắm", "cho em đi", "lấp lánh", "🥺", "✨"]),
    "好的": ("chao", ["ok nha", "được rồi", "rõ rồi", "chốt", "vâng ạ", "👌", "👍"]),
    "好运来": ("le", ["may mắn tới", "cầu may", "thuận buồm xuôi gió", "tài lộc", "🍀", "🧧"]),
    "如花": ("meme", ["ngoáy mũi", "lầy lội", "xấu lạ", "tấu hài", "châu tinh trì", "🤪", "💅"]),
    "妲己": ("le", ["đát kỷ", "hồ ly", "quyến rũ", "liên quân", "vương giả", "🦊", "💋"]),
    "姐是女王": ("cuoi", ["chị là nữ hoàng", "sang chảnh", "quyền lực", "tự tin", "keo lì", "👑", "💅"]),
    "委屈": ("khoc", ["tủi thân", "ấm ức", "mếu máo", "oan quá", "nũng nịu", "🥺", "😢"]),
    "威龙": ("le", ["nhân vật game", "uy long", "ngầu", "đặc nhiệm", "🎮", "🔥"]),
    "嫌弃": ("quao", ["chê bai", "ghét bỏ", "khó chịu", "tránh ra", "mặt khinh", "😒", "🤢"]),
    "学习": ("doi", ["học bài", "chăm chỉ", "ôn thi", "đọc sách", "cày kiến thức", "📚", "✍️"]),
    "安排": ("chao", ["chốt kèo", "sắp xếp luôn", "lên lịch", "ok xử lý", "👌", "📅"]),
    "安琪拉": ("le", ["angela", "pháp sư", "dễ thương", "game", "✨", "🧙‍♀️"]),
    "完啦": ("khoc", ["toang rồi", "xong đời", "chết chắc", "hết cứu", "tiêu rồi", "😱", "💀"]),
    "宕机": ("meme", ["đứng máy", "loading", "não lag", "sập nguồn", "đơ", "😵‍💫", "💻"]),
    "害羞": ("yeu", ["ngại ngùng", "đỏ mặt", "e thẹn", "mắc cỡ", "xấu hổ", "😳", "☺️"]),
    "对的对的": ("chao", ["đúng rồi đó", "chuẩn luôn", "gật đầu", "phải phải", "👍", "😌"]),
    "尊嘟假嘟": ("meme", ["thật hay đùa", "thiệt hông vậy", "thế à", "ngây thơ", "hỏi chấm", "🥺", "❓"]),
    "小丑": ("meme", ["chú hề", "làm trò hề", "tự thấy mình hề", "tẽn tò", "clown", "🤡"]),
    "小乔": ("le", ["tiểu kiều", "dễ thương", "quạt", "game", "🌸"]),
    "小哭包": ("khoc", ["mít ướt", "hay khóc", "hu hu", "tủi thân", "khóc nhè", "😭", "🥺"]),
    "小心心": ("yeu", ["trái tim nhỏ", "thả tim", "yêu thương", "tặng tim", "🩷", "🫶"]),
    "小纠结": ("khoc", ["lăn tăn", "phân vân", "khó chọn", "đắn đo", "lưỡng lự", "😣", "🤔"]),
    "小红花": ("chao", ["hoa bé ngoan", "thưởng hoa", "giỏi lắm", "khen ngợi", "🌺", "👏"]),
    "小鬼": ("le", ["ma nhỏ", "halloween", "tinh nghịch", "dễ thương", "👻"]),
    "小黄鸭": ("doi", ["vịt vàng", "dễ thương", "ngây ngô", "vịt con", "🐥", "🦆"]),
    "尬住": ("meme", ["sượng trân", "cứng họng", "đứng hình", "ngại chín mặt", "quê", "😬", "🗿"]),
    "尬笑": ("meme", ["cười gượng", "cười trừ", "sượng quá", "haha giả trân", "😅", "😬"]),
    "尴尬": ("meme", ["ngượng ngùng", "khó xử", "đổ mồ hôi", "quê quá", "sượng", "😅"]),
    "尼克": ("le", ["cáo nick", "zootopia", "cười đểu", "tinh ranh", "🦊", "😏"]),
    "展开说说": ("meme", ["kể chi tiết đi", "hóng biến", "nói rõ xem nào", "chăm chú nghe", "🍉", "👂"]),
    "崇拜": ("yeu", ["ngưỡng mộ", "mắt lấp lánh", "idol", "bái phục", "fan cứng", "🤩", "✨"]),
    "左亲亲": ("yeu", ["hôn sang trái", "thơm cặp", "chụt", "tình cảm", "😘"]),
    "左哼哼": ("quao", ["hừ trái", "dỗi nhẹ", "quay mặt", "khinh", "😤"]),
    "左拜年": ("le", ["chúc tết trái", "lì xì", "cung hỉ", "năm mới", "🧧", "🎊"]),
    "左边": ("meme", ["bên trái", "chỉ sang trái", "nhìn bên cạnh", "👈"]),
    "巧克力": ("doi", ["sô cô la", "ngọt ngào", "valentine", "tặng quà", "🍫"]),
    "差劲": ("quao", ["tệ quá", "kém", "ngón cái xuống", "chê", "thất vọng", "👎"]),
    "布鲁托": ("le", ["chó pluto", "disney", "vui vẻ", "cún cưng", "🐶"]),
    "干杯": ("cuoi", ["cạn ly", "dô", "chúc mừng", "tụ tập", "cheers", "🍻", "🥂"]),
    "干饭": ("doi", ["ăn cơm", "măm măm", "đến giờ ăn rồi", "đói lắm rồi", "🍚", "🥢"]),
    "年兽兔": ("le", ["thỏ niên thú", "tết", "lễ hội", "múa lân", "🐰", "🧧"]),
    "年年": ("le", ["năm mới", "niên niên hữu dư", "chúc tết", "may mắn", "🧧", "🐟"]),
    "幸运草": ("le", ["cỏ bốn lá", "may mắn", "tốt lành", "thuận lợi", "🍀"]),
    "幽灵": ("le", ["con ma", "halloween", "hù", "dễ thương", "👻"]),
    "庆祝": ("cuoi", ["ăn mừng", "chúc mừng", "tung pháo", "vui quá", "party", "🎉", "🥳"]),
    "开学啦1": ("doi", ["tự giác đi học", "khai giảng", "tới trường", "học sinh", "🎒", "📚"]),
    "开学啦2": ("khoc", ["khai giảng rồi", "không muốn đi học", "cứu với", "oải", "🎒", "😭"]),
    "开学啦3-1": ("doi", ["tới trường", "đi học thôi", "cổng trường", "học sinh", "🏫"]),
    "开学啦3-2": ("doi", ["ngồi bàn học", "chăm học", "ghi chép", "trên lớp", "📖"]),
    "开学啦3-3": ("doi", ["làm bài tập", "ôn thi", "học hành", "cày bài", "✍️"]),
    "开学啦3-4": ("doi", ["tan học", "ra chơi", "về nhà", "vui vẻ", "🎒"]),
    "开学啦3-5": ("doi", ["bài kiểm tra", "điểm số", "căng thẳng", "cố lên", "📝"]),
    "开学啦3-6": ("doi", ["tốt nghiệp", "vui mừng", "hoàn thành", "xong kỳ", "🎓"]),
    "开心": ("cuoi", ["vui vẻ", "cười tươi", "hạnh phúc", "hớn hở", "yêu đời", "😄", "😊"]),
    "开心兔": ("cuoi", ["thỏ vui vẻ", "nhảy nhót", "tươi tắn", "đáng yêu", "🐰", "😄"]),
    "弱": ("quao", ["yếu ớt", "kém", "gà", "ngón cái xuống", "không ổn", "👎"]),
    "强": ("chao", ["mạnh", "đỉnh", "quá giỏi", "tuyệt", "like", "👍"]),
    "强壮": ("cuoi", ["cơ bắp", "khỏe mạnh", "siêu nhân", "gồng", "ngầu", "💪"]),
    "弼马温": ("le", ["bật mã ôn", "tôn ngộ không", "khỉ", "tây du ký", "🐒"]),
    "彩虹": ("cuoi", ["cầu vồng", "tươi sáng", "hy vọng", "rực rỡ", "🌈"]),
    "得意": ("cuoi", ["đắc ý", "tự hào", "oách", "ngon lành", "cười khẩy", "😏", "😎"]),
    "微笑": ("cuoi", ["mỉm cười", "tươi cười", "thân thiện", "cười trừ", "ok", "😊", "🙂"]),
    "微笑袋鼠": ("meme", ["chuột túi cười", "cười gượng", "lịch sự", "ổn mà", "🦘", "🙂"]),
    "心动": ("yeu", ["rung động", "đập thình thịch", "say nắng", "thích rồi", "💓", "😍"]),
    "心心眼": ("yeu", ["mắt trái tim", "mê mẩn", "yêu quá", "u mê", "đẹp xỉu", "😍", "❤️"]),
    "心碎": ("khoc", ["tan nát cõi lòng", "đau lòng", "tổn thương", "buồn", "thất tình", "💔", "😭"]),
    "必胜": ("chao", ["tất thắng", "quyết thắng", "đậu chắc", "chiến thắng", "🏆", "💪"]),
    "忙": ("doi", ["bận rộn", "chạy deadline", "túi bụi", "không rảnh", "làm việc", "💼", "😵‍💫"]),
    "快乐": ("cuoi", ["vui vẻ", "khoái chí", "hạnh phúc", "cười vui", "😄", "🥳"]),
    "快哭了": ("khoc", ["sắp khóc rồi", "mếu máo", "rơm rớm", "tủi thân", "buồn", "🥹", "😢"]),
    "怄火": ("quao", ["ấm ức", "bực dọc", "tức tối", "cay", "khó chịu", "😠", "💢"]),
    "怒不敢言": ("quao", ["tức mà không dám nói", "nhịn nhục", "câm nín", "cáu lắm rồi", "😤", "🤐"]),
    "思考": ("meme", ["suy nghĩ", "ngẫm", "đắn đo", "tính toán", "hmm", "🤔"]),
    "恐惧": ("khoc", ["sợ hãi", "kinh hoàng", "hốt hoảng", "run rẩy", "rén", "😨", "😱"]),
    "恭喜发财": ("le", ["chúc mừng phát tài", "tài lộc", "lì xì", "giàu sang", "tết", "🧧", "🪙"]),
    "悠闲": ("doi", ["thư giãn", "nhàn nhã", "chill", "nghỉ ngơi", "uống trà", "😎", "☕"]),
    "情书": ("yeu", ["thư tình", "tỏ tình", "yêu thương", "lãng mạn", "💌", "💕"]),
    "惊吓": ("khoc", ["giật mình", "hoảng hốt", "hết hồn", "sợ quá", "😱"]),
    "惊喜": ("cuoi", ["bất ngờ vui", "ngạc nhiên", "hạnh phúc", "quà bất ngờ", "🤩", "🎁"]),
    "惊恐": ("khoc", ["kinh hãi", "sợ chết khiếp", "hoảng loạn", "toang", "😱", "😨"]),
    "惊讶": ("meme", ["ngạc nhiên", "bất ngờ", "sửng sốt", "ủa", "wao", "😮", "😲"]),
    "愉快": ("cuoi", ["vui vẻ", "thoải mái", "tâm trạng tốt", "nhẹ nhàng", "😊", "🎶"]),
    "愤怒": ("quao", ["tức giận", "phẫn nộ", "quạo", "bùng nổ", "cáu", "😡", "🤬"]),
    "憨笑": ("cuoi", ["cười khờ", "cười ngây ngô", "vui", "ngại ngùng", "hihi", "😅", "😄"]),
    "懒羊羊": ("le", ["cừu lười", "lười biếng", "ngủ nướng", "ăn vặt", "dễ thương", "🐑", "💤"]),
    "懵": ("meme", ["ngơ ngác", "lú lẫn", "không hiểu gì", "đơ", "loading", "😵‍💫", "🤨"]),
    "我吗": ("meme", ["tui hả", "em hả", "chỉ vào mình", "thật không", "ủa tui á", "🥺", "👉👈"]),
    "我听听": ("meme", ["để nghe thử", "hóng hớt", "kể nghe xem", "vểnh tai", "👂", "👀"]),
    "我太难了": ("khoc", ["tôi khổ quá mà", "áp lực quá", "xu cà na", "bất lực", "chán đời", "😭", "😮‍💨"]),
    "我想开了": ("meme", ["nghĩ thông rồi", "buông bỏ", "bình thản", "kệ đời", "giác ngộ", "😌", "🪷"]),
    "我想静静": ("khoc", ["cho tôi yên tĩnh", "mệt rồi", "cần không gian riêng", "trầm tư", "😔", "🌧️"]),
    "我方了": ("meme", ["vuông mặt", "hoang mang", "rén rồi", "bối rối", "lo lắng", "😰", "🟦"]),
    "我最美": ("cuoi", ["tôi đẹp nhất", "tự tin", "soi gương", "xinh đẹp", "keo lì", "💅", "👑"]),
    "我爱你": ("yeu", ["anh yêu em", "em yêu anh", "yêu bạn", "i love you", "thả tim", "❤️", "😘"]),
    "我看行": ("chao", ["thấy ổn đó", "duyệt luôn", "ok nha", "đồng tình", "👌", "👍"]),
    "我酸了": ("quao", ["ghen tị rồi", "ăn chanh", "chua lè", "gato", "thèm", "🍋", "😒"]),
    "戒指": ("yeu", ["nhẫn", "cầu hôn", "kết hôn", "đính hôn", "cưới nhau đi", "💍", "💕"]),
    "戳一戳": ("chao", ["chọt chọt", "kêu gọi", "làm phiền nhẹ", "chú ý tui đi", "👉", "😜"]),
    "戳手手": ("yeu", ["xoa tay", "hồi hộp", "ngại ngùng", "năn nỉ", "mong chờ", "🥺", "👉👈"]),
    "戴口罩": ("doi", ["đeo khẩu trang", "bảo vệ sức khỏe", "giữ an toàn", "bệnh rồi", "😷"]),
    "手套": ("doi", ["găng tay", "ấm áp", "mùa đông", "lạnh", "🧤"]),
    "手枪": ("meme", ["bắn nè", "pằng pằng", "đừng hòng", "cầm súng tay", "👉", "💥"]),
    "扎心": ("khoc", ["nhói lòng", "trúng tim đen", "đau quá", "chạm nỗi đau", "xát muối", "💔", "😭"]),
    "打call": ("cuoi", ["cổ vũ", "ủng hộ hết mình", "idol", "hò reo", "fan cứng", "📣", "🌟"]),
    "打招呼": ("chao", ["chào hỏi", "hi bạn", "vẫy tay", "xin chào", "hello", "👋"]),
    "打脸": ("meme", ["vả mặt", "bẽ bàng", "tự vả", "quê quá", "đau", "👋", "💥"]),
    "托腮": ("yeu", ["chống cằm", "ngắm nhìn", "suy tư", "đáng yêu", "chờ đợi", "☺️", "🤔"]),
    "扯脸": ("cuoi", ["kéo má", "nũng nịu", "nghịch ngợm", "béo má", "tấu hài", "😝", "🤏"]),
    "扶墙": ("khoc", ["tựa tường", "đứng không vững", "choáng váng", "mệt rũ", "yếu ớt", "😵", "🫠"]),
    "扶额": ("meme", ["bóp trán", "bó tay", "cạn lời", "đau đầu", "ngán ngẩm", "🤦"]),
    "抓狂": ("quao", ["phát điên", "nổi khùng", "tức điên", "gào thét", "bứt tóc", "🤯", "😡"]),
    "投降": ("chao", ["đầu hàng", "giơ tay chịu thua", "tha cho tui", "ok thua", "🏳️", "🙌"]),
    "抛媚眼": ("yeu", ["liếc mắt đưa tình", "nháy mắt", "thả thính", "quyến rũ", "😉", "😘"]),
    "抠鼻": ("meme", ["ngoáy mũi", "bơ đi", "kệ xác", "thản nhiên", "lầy", "😏", "🤷"]),
    "抱抱你": ("yeu", ["ôm bạn cái", "ôm ấp", "an ủi", "thương thương", "vỗ về", "🫂", "🤗"]),
    "抱拳": ("chao", ["đa tạ", "cảm ơn", "xin lỗi", "bái phục", "hiệp khách", "🙏", "🙇"]),
    "抱紧自己": ("khoc", ["tự ôm mình", "cô đơn", "sợ hãi", "lạnh lẽo", "an ủi bản thân", "🫂", "🥺"]),
    "抽泣": ("khoc", ["thút thít", "khóc nấc", "sụt sùi", "tủi thân", "buồn", "😢", "😭"]),
    "拆红包": ("le", ["mở lì xì", "nhận tiền", "tết", "lúa về", "vui quá", "🧧", "💰"]),
    "拒绝": ("quao", ["từ chối", "không nha", "say no", "xua tay", "đừng", "🙅", "❌"]),
    "拔草": ("doi", ["chốt đơn", "mua được rồi", "thỏa mãn", "săn đồ", "🌱", "🛍️"]),
    "招财兔": ("le", ["thỏ chiêu tài", "tài lộc", "may mắn", "tiền vô", "🐰", "🪙"]),
    "拜托": ("chao", ["làm ơn đi", "năn nỉ đó", "nhờ vả", "giúp với", "xin đó", "🙏", "🥺"]),
    "拜拜": ("chao", ["bye bye", "tạm biệt", "về đây", "gặp sau nha", "👋"]),
    "拜谢": ("chao", ["cảm tạ", "cảm ơn nhiều", "lạy tạ", "biết ơn", "🙏", "🙇"]),
    "拥抱": ("yeu", ["ôm", "ôm chặt", "ấm áp", "yêu thương", "vòng tay", "🫂", "🤗"]),
    "拳头": ("quao", ["nắm đấm", "đấm phát bây giờ", "cảnh cáo", "cố lên", "✊", "👊"]),
    "指": ("meme", ["chỉ trỏ", "này nhé", "tại bạn đó", "đây nè", "👉", "👆"]),
    "挠头": ("meme", ["gãi đầu", "ngại ghê", "khó hiểu", "lúng túng", "bối rối", "😅", "🤔"]),
    "挥手": ("chao", ["vẫy tay", "xin chào", "tạm biệt", "hi", "bye", "👋"]),
    "捂嘴笑": ("cuoi", ["che miệng cười", "cười tủm", "e thẹn", "hí hí", "🤭"]),
    "捂脸": ("meme", ["che mặt", "xấu hổ quá", "bó tay", "ngại chết", "cạn lời", "🤦", "🙈"]),
    "捡到宝了": ("cuoi", ["vớ được vàng", "quá hời", "may mắn quá", "khoái chí", "💎", "🤩"]),
    "捧花": ("yeu", ["tặng hoa", "bó hoa", "chúc mừng", "lãng mạn", "yêu", "💐"]),
    "握手": ("chao", ["bắt tay", "hợp tác", "chốt kèo", "hòa bình", "hân hạnh", "🤝"]),
    "握爪": ("chao", ["bắt tay nè", "đồng ý", "thân thiết", "dễ thương", "🐾", "🤝"]),
    "摇花手": ("meme", ["múa quạt", "lắc tay", "giang hồ mạng", "tấu hài", "tiktok trend", "🕺", "✋"]),
    "摇起来": ("cuoi", ["lắc lư", "quẩy lên", "nhún nhảy", "vui nhộn", "🎵", "💃"]),
    "摊手": ("meme", ["nhún vai", "bó tay", "biết sao giờ", "chịu thôi", "🤷"]),
    "摸头": ("yeu", ["xoa đầu", "ngoan lắm", "thương thương", "an ủi", "chiều chuộng", "🫂", "🥰"]),
    "摸锦鲤": ("le", ["sờ cá chép", "cầu may", "xin vía", "thuận lợi", "thi đậu", "🐟", "🍀"]),
    "摸鱼": ("doi", ["làm việc riêng", "trốn việc", "thảnh thơi", "chill ở công ty", "lười", "🐟", "😎"]),
    "撇嘴": ("quao", ["bĩu môi", "dỗi", "chê", "không vui", "tức", "😒", "😕"]),
    "撒花": ("cuoi", ["tung hoa", "chúc mừng", "ăn mừng", "hoan hô", "tuyệt vời", "🌸", "🎉"]),
    "擦汗": ("meme", ["lau mồ hôi", "hú hồn", "căng quá", "ngại ghê", "😅", "😓"]),
    "收到": ("chao", ["đã nhận", "rõ rồi", "ok sếp", "tuân lệnh", "🫡", "👌"]),
    "放烟花": ("le", ["bắn pháo hoa", "chúc mừng năm mới", "lễ hội", "rực rỡ", "🎆", "🎇"]),
    "散味儿": ("meme", ["quạt bớt mùi", "thối quá", "tránh xa ra", "xua đuổi", "💨", "🤢"]),
    "敬礼": ("chao", ["nghiêm chào", "tuân lệnh", "cảm ơn", "tôn trọng", "🫡"]),
    "敲打": ("quao", ["gõ đầu", "đánh cho cái", "cảnh cáo", "hư quá", "🔨", "😤"]),
    "敲敲": ("meme", ["gõ gõ", "gõ mõ", "cốc cốc", "tỉnh lại đi", "🔨", "🪵"]),
    "敲木鱼": ("meme", ["gõ mõ", "tích công đức", "bình tĩnh lại", "tĩnh tâm", "công đức +1", "🪵", "🙏"]),
    "斜刘海": ("meme", ["tóc mái xéo", "ngầu", "chất chơi", "hồi trẻ trâu", "😎"]),
    "斜眼": ("quao", ["liếc xéo", "lườm", "nghi ngờ", "khinh bỉ", "nhìn đểu", "😒", "🙄"]),
    "斜眼笑": ("meme", ["cười nhếch mép", "khịa nhẹ", "hài hước", "troll", "😏"]),
    "新年快乐": ("le", ["chúc mừng năm mới", "happy new year", "tết vui vẻ", "an khang", "🧨", "🎉"]),
    "无奈": ("khoc", ["bất lực", "chịu thua", "ngán ngẩm", "thở dài", "cạn lời", "😮‍💨", "🤷"]),
    "无眼笑": ("cuoi", ["cười tít mắt", "hí hí", "vui vẻ", "dễ thương", "😁", "😊"]),
    "无语": ("quao", ["cạn lời", "hết nói nổi", "chán chả buồn nói", "im lặng", "😑", "😶"]),
    "无语凝视": ("meme", ["nhìn bất lực", "cạn lời", "đơ mặt", "nhìn chằm chằm", "😑", "👀"]),
    "星星眼": ("yeu", ["mắt lấp lánh", "hâm mộ", "háo hức", "đẹp quá", "ngưỡng mộ", "🤩", "✨"]),
    "是心动啊": ("yeu", ["rung động mất rồi", "say nắng", "thích quá", "tình yêu", "💓", "🥰"]),
    "晕": ("khoc", ["chóng mặt", "say sẩm", "choáng váng", "quay cuồng", "xỉu", "😵", "😵‍💫"]),
    "晚安": ("chao", ["chúc ngủ ngon", "good night", "ngủ ngon nha", "khò khò", "🌙", "😴"]),
    "暖羊羊": ("le", ["cừu ấm áp", "dễ thương", "lớp trưởng", "hiền lành", "🐑"]),
    "暗中观察": ("meme", ["âm thầm quan sát", "rình mò", "hóng hớt", "soi xét", "lén nhìn", "👀", "🫣"]),
    "暴暴龙": ("le", ["khủng long", "dễ thương", "hung dữ giả bộ", "tinh nghịch", "🦖"]),
    "月亮": ("chao", ["mặt trăng", "buổi tối", "đêm khuya", "trung thu", "🌙", "🌕"]),
    "月饼": ("le", ["bánh trung thu", "trung thu", "ngon", "tặng quà", "🥮"]),
    "期待": ("cuoi", ["mong chờ", "háo hức", "đợi tin", "mắt sáng rỡ", "🤩", "👀"]),
    "朱迪": ("le", ["thỏ judy", "zootopia", "cảnh sát", "dễ thương", "năng động", "🐰", "👮‍♀️"]),
    "杀马特": ("meme", ["tóc bờm ngựa", "trẩu tre", "huyền thoại 9x", "tấu hài", "chất chơi", "🧑‍🎤"]),
    "来聊天": ("chao", ["nói chuyện đi", "tám chút nào", "nhắn tin", "buồn quá", "💬", "😊"]),
    "柴犬": ("doi", ["chó shiba", "dễ thương", "cún cưng", "meme chó vàng", "🐕", "🐶"]),
    "栓Q": ("meme", ["cảm ơn nhiều", "cạn lời kiểu hài", "thank you", "xu cà na", "bó tay", "😅", "🙏"]),
    "栓Q猫": ("meme", ["mèo cạn lời", "mèo bất lực", "cảm ơn luôn", "tếu", "🐱", "😅"]),
    "梦幻火箭": ("le", ["tên lửa", "bay cao", "tuyệt vời", "game", "🚀", "✨"]),
    "棒": ("chao", ["tuyệt vời", "giỏi lắm", "đỉnh", "like", "ok", "👍"]),
    "棒棒糖": ("doi", ["kẹo mút", "ngọt ngào", "trẻ con", "dễ thương", "🍭"]),
    "比个心": ("yeu", ["bắn tim", "thả tim", "tặng tim", "yêu thương", "🫶", "❤️"]),
    "比心": ("yeu", ["thả tim", "bắn tim", "yêu", "tặng trái tim", "🫶", "💕"]),
    "比爱心": ("yeu", ["làm hình trái tim", "thả tim", "yêu lắm", "🫶", "❤️"]),
    "比耶": ("cuoi", ["giơ tay chữ V", "yeah", "chụp ảnh", "vui vẻ", "chiến thắng", "✌️"]),
    "毕业啦": ("le", ["tốt nghiệp rồi", "ra trường", "cử nhân", "chúc mừng", "🎓", "🎉"]),
    "毛手套": ("doi", ["bao tay len", "ấm áp", "mùa đông", "lạnh", "🧤"]),
    "毛毛": ("le", ["nhân vật", "lông xù", "dễ thương", "✨"]),
    "毛雪人": ("le", ["người tuyết len", "mùa đông", "giáng sinh", "ấm áp", "☃️"]),
    "气呼呼": ("quao", ["phồng má giận", "quạo rồi nha", "hờn dỗi", "bực mình", "😤", "💢"]),
    "气球": ("le", ["bóng bay", "tiệc tùng", "sinh nhật", "chúc mừng", "🎈"]),
    "求好运": ("le", ["cầu may mắn", "xin vía", "thuận lợi", "thi tốt", "🍀", "🙏"]),
    "求抱抱": ("yeu", ["xin ôm cái", "ôm đi mà", "làm nũng", "tủi thân", "🫂", "🥺"]),
    "求放过": ("khoc", ["tha cho em đi", "lạy luôn", "xin tha", "đầu hàng", "tội quá", "🙏", "😭"]),
    "求机位": ("meme", ["xin góc quay", "hóng biến", "cho xin chỗ đứng", "xem ké", "📸", "👀"]),
    "求求了": ("chao", ["làm ơn đi mà", "van xin", "năn nỉ", "giúp với", "🙏", "🥺"]),
    "汗": ("meme", ["đổ mồ hôi", "ngại quá", "sượng trân", "hú hồn", "😅", "💧"]),
    "汗颜": ("meme", ["bó tay", "quê độ", "ngại ngùng", "đổ mồ hôi", "😅"]),
    "汤圆": ("le", ["chè trôi nước", "bánh trôi", "ngọt ngào", "sum vầy", "🍡"]),
    "汪汪": ("yeu", ["gâu gâu", "chó con", "cún dễ thương", "sủa", "🐶"]),
    "沙丘之主": ("le", ["chúa tể sa mạc", "game", "ngầu", "bá đạo", "🏜️", "👑"]),
    "没眼看": ("quao", ["không dám nhìn", "che mắt", "xấu hổ giùm", "chán chả muốn xem", "🙈", "🤦"]),
    "沧桑": ("khoc", ["tiều tụy", "già nua", "trải đời", "mệt mỏi", "oải", "🚬", "😔"]),
    "沸羊羊": ("le", ["cừu sôi nổi", "năng động", "cơ bắp", "hoạt hình", "🐑", "💪"]),
    "波波流泪": ("khoc", ["khóc ròng", "nước mắt tuôn rơi", "buồn quá", "thương", "😭"]),
    "泣不成声": ("khoc", ["khóc không thành tiếng", "nức nở", "tuyệt vọng", "đau lòng", "😭", "💔"]),
    "泪奔": ("khoc", ["vừa chạy vừa khóc", "rơi lệ", "cảm động quá", "buồn muốn xỉu", "😭", "🏃"]),
    "泪崩": ("khoc", ["vỡ òa", "nước mắt rơi", "cảm động", "sụp đổ", "khóc lớn", "😭"]),
    "派对": ("cuoi", ["tiệc tùng", "party", "quẩy", "sinh nhật", "ăn mừng", "🥳", "🎉"]),
    "流汗": ("meme", ["chảy mồ hôi", "lo lắng", "căng thẳng", "sượng", "ngại", "😅", "😰"]),
    "流泪": ("khoc", ["rơi nước mắt", "buồn bã", "khóc thầm", "cảm động", "😢", "😭"]),
    "澜": ("le", ["tướng lan", "ngầu", "sát thủ", "game", "🌊", "⚔️"]),
    "激情": ("cuoi", ["nhiệt huyết", "máu lửa", "hết mình", "sôi nổi", "🔥", "⚡"]),
    "激情开麦": ("meme", ["bật mic gáy", "hét vô mic", "rap", "hát hò", "nói nhiều", "🎤", "🔥"]),
    "火锅": ("doi", ["ăn lẩu", "lẩu cay", "hội tụ", "đói bụng", "ngon", "🍲", "🔥"]),
    "灯笼": ("le", ["đèn lồng", "trung thu", "tết", "rực rỡ", "lễ hội", "🏮"]),
    "灰太狼": ("le", ["sói xám", "sẽ quay lại", "tấu hài", "hoạt hình", "🐺"]),
    "灵机一动": ("cuoi", ["nảy ra ý hay", "bóng đèn sáng", "thông minh", "ý tưởng", "💡", "☝️"]),
    "炸弹": ("quao", ["quả bom", "nổ tung", "nguy hiểm", "phá hủy", "cay", "💣", "💥"]),
    "点头哈腰": ("chao", ["cúi đầu khom lưng", "nịnh nọt", "vâng dạ", "lễ phép", "hài", "🙇", "😅"]),
    "点火": ("quao", ["châm lửa", "đổ thêm dầu", "gây sự", "khịa", "hóng cháy nhà", "🔥", "😈"]),
    "点赞": ("chao", ["thả like", "tuyệt vời", "đỉnh", "ủng hộ", "ngón cái", "👍", "✨"]),
    "烟花": ("le", ["pháo hoa", "ăn mừng", "năm mới", "lễ hội", "rực rỡ", "🎆", "🎉"]),
    "热化了": ("doi", ["tan chảy vì nóng", "nóng quá trời", "mệt rũ", "mùa hè", "🥵", "🫠"]),
    "熊二": ("le", ["gấu em", "ham ăn", "ngây ngô", "hoạt hình", "🐻"]),
    "熊大": ("le", ["gấu anh", "thông minh", "bảo vệ rừng", "hoạt hình", "🐻"]),
    "爆筋": ("quao", ["nổi gân xanh", "tức điên", "quạo cực mạnh", "nhịn hết nổi", "💢", "😡"]),
    "爱了爱了": ("yeu", ["yêu quá trời", "mê chữ ê kéo dài", "quá thích", "chuẩn gu", "😍", "❤️"]),
    "爱心": ("yeu", ["trái tim", "yêu thương", "thả tim", "tình cảm", "❤️", "💖"]),
    "爱心手": ("yeu", ["tay bắn tim", "thả tim", "tặng tim", "yêu", "🫶", "💕"]),
    "爱心飞吻": ("yeu", ["hôn gió kèm tim", "thơm cái", "chụt", "yêu lắm", "😘", "❤️"]),
    "爱情": ("yeu", ["tình yêu", "lãng mạn", "đôi lứa", "hạnh phúc", "❤️", "💑"]),
    "爱慕": ("yeu", ["ngưỡng mộ", "say mê", "yêu thầm", "mắt trái tim", "😍", "🥰"]),
    "爱钱": ("doi", ["mê tiền", "ham giàu", "đô la", "lúa về", "kinh doanh", "🤑", "💵"]),
    "爷爷": ("le", ["ông nội", "hồ lô", "hiền hậu", "người lớn", "👴"]),
    "牛啊": ("cuoi", ["đỉnh thế", "giỏi ghê", "trâu bò", "pro quá", "ngưỡng mộ", "🐮", "👍"]),
    "牛气冲天": ("le", ["oách xà lách", "phát đạt", "bứt phá", "đỉnh cao", "🐮", "🚀"]),
    "牧羊人": ("le", ["người chăn cừu", "nhân vật", "game", "ngầu", "🎮"]),
    "狂笑": ("cuoi", ["cười điên đảo", "cười ngửa người", "haha", "sảng khoái", "🤣", "😆"]),
    "狗头": ("meme", ["đầu chó doge", "cà khịa", "bảo kê", "nói đùa thôi", "troll", "🐶", "😏"]),
    "狗头坏笑": ("meme", ["chó cười đểu", "cà khịa", "tính kế", "nham hiểm", "🐶", "😏"]),
    "狗狗可怜": ("khoc", ["cún tội nghiệp", "mắt cún con", "năn nỉ", "thương quá", "🐶", "🥺"]),
    "狗狗生气": ("quao", ["cún quạo", "chó giận rồi", "gầm gừ", "cáu", "🐶", "😠"]),
    "狗狗疑问": ("meme", ["cún thắc mắc", "nghiêng đầu", "ủa gì vậy", "hỏi chấm", "🐶", "❓"]),
    "狗狗笑哭": ("cuoi", ["cún cười ra nước mắt", "cười xỉu", "mắc cười quá", "🐶", "😂"]),
    "狼狗": ("meme", ["chó sói", "chó ngầu", "hung dữ", "gâu", "🐺", "🐶"]),
    "猪头": ("meme", ["đầu heo", "ngốc nghếch", "đồ ngốc", "ăn ngủ", "🐷"]),
    "猴王耍棍": ("le", ["tôn ngộ không múa gậy", "đỉnh cao", "oách", "🐒", "✨"]),
    "玉兔": ("le", ["thỏ ngọc", "trung thu", "dễ thương", "trăng rằm", "🐇", "🌕"]),
    "玩火": ("meme", ["đùa với lửa", "chơi dại", "nguy hiểm đó nha", "nghịch lửa", "🔥", "😈"]),
    "玫瑰": ("yeu", ["hoa hồng", "tặng hoa", "lãng mạn", "tình yêu", "cảm ơn", "🌹"]),
    "球鞋": ("doi", ["giày thể thao", "sneaker", "chạy bộ", "chất chơi", "👟"]),
    "瑶": ("le", ["dao muội", "nai con", "hỗ trợ", "dễ thương", "game", "🦌", "✨"]),
    "生气": ("quao", ["tức giận", "bực mình", "quạo rồi", "dỗi", "cáu", "😠", "😡"]),
    "生病": ("khoc", ["ốm rồi", "bệnh", "sốt", "mệt mỏi", "cần chăm sóc", "🤒", "😷"]),
    "电量耗尽": ("khoc", ["hết pin", "cạn năng lượng", "kiệt sức", "oải quá", "mệt rũ", "🪫", "😴"]),
    "略": ("cuoi", ["lêu lêu", "lè lưỡi", "trêu chọc", "lầy", "😛"]),
    "略略略": ("cuoi", ["lêu lêu lêu", "trêu tức", "không thèm", "tinh nghịch", "😜", "😝"]),
    "疑惑": ("meme", ["nghi ngờ", "thắc mắc", "khó hiểu", "ủa", "hmm", "🤨", "❓"]),
    "疑问": ("meme", ["hỏi chấm", "thắc mắc", "gì vậy", "tại sao", "🤔", "❓"]),
    "登场": ("cuoi", ["xuất hiện", "ra mắt", "lên sân khấu", "ngầu", "✨", "🌟"]),
    "白眼": ("quao", ["trợn trắng mắt", "lườm", "ngán ngẩm", "khinh bỉ", "cạn lời", "🙄"]),
    "皱眉": ("quao", ["nhíu mày", "lo lắng", "khó chịu", "không vui", "nghiêm túc", "😠", "😟"]),
    "盖瑞": ("le", ["gary", "bạn bè", "nhân vật", "vui vẻ", "✨"]),
    "看戏": ("meme", ["xem kịch", "hóng drama", "ăn bỏng ngô", "ngồi hóng", "🍿", "👀"]),
    "看赴山海": ("le", ["cày phim", "hóng phim", "mê phim", "giải trí", "🎬", "🍿"]),
    "真棒": ("chao", ["giỏi quá", "tuyệt vời", "xuất sắc", "thật tốt", "👏", "👍"]),
    "眨眼睛": ("yeu", ["nháy mắt", "thả thính", "chớp mắt", "dễ thương", "😉"]),
    "眼含热泪": ("khoc", ["ngấn lệ", "cảm động", "rơm rớm nước mắt", "xúc động", "🥹", "😢"]),
    "睁眼": ("meme", ["mở to mắt", "nhìn rõ", "tỉnh ngủ", "ngỡ ngàng", "👀", "😳"]),
    "睡": ("doi", ["ngủ", "buồn ngủ", "nhắm mắt", "khò khò", "nghỉ ngơi", "😴", "💤"]),
    "睡觉": ("doi", ["đi ngủ", "ngủ ngon", "khò khò", "mệt rồi", "chăn ấm", "😴", "🛌"]),
    "知识增加": ("meme", ["tiếp thu kiến thức", "não mở mang", "hay quá", "học hỏi", "mới biết luôn", "🧠", "💡"]),
    "石化": ("meme", ["hóa đá", "đứng hình", "sững sờ", "không tin nổi", "cạn lời", "🗿", "😱"]),
    "码住": ("meme", ["lưu lại", "ghim ngay", "đánh dấu", "note lại", "quan trọng", "📌", "🔖"]),
    "硬撑": ("khoc", ["gồng gánh", "cố chịu đựng", "cười gượng", "ổn mà", "không ổn lắm", "🥲", "💪"]),
    "碰拳": ("chao", ["cụng nắm đấm", "đồng đội", "ăn ý", "ok bro", "👊", "🤜🤛"]),
    "示爱": ("yeu", ["tỏ tình", "bắn tim", "thể hiện tình cảm", "yêu", "💕", "😍"]),
    "礼物": ("le", ["quà tặng", "hộp quà", "sinh nhật", "chúc mừng", "bất ngờ", "🎁"]),
    "礼貌微笑": ("meme", ["cười xã giao", "cười lịch sự", "cười sượng", "ok ạ", "🙂"]),
    "祈祷": ("chao", ["cầu nguyện", "cầu may", "mong mọi chuyện ổn", "nam mô", "🙏"]),
    "祝贺": ("le", ["chúc mừng", "hoan hô", "tuyệt vời", "nâng ly", "🎉", "🥂"]),
    "福": ("le", ["chữ phúc", "may mắn", "hạnh phúc", "tết", "phúc lộc", "🧧", "✨"]),
    "秋愿达成": ("le", ["ước nguyện thành hiện thực", "mùa thu", "may mắn", "vui vẻ", "🍁", "✨"]),
    "秋秋之约": ("le", ["lời hẹn mùa thu", "gặp gỡ", "dễ thương", "chờ đợi", "🍂", "🤝"]),
    "秋秋泛舟-1": ("le", ["chèo thuyền", "nghịch nước", "du ngoạn", "mùa thu", "🛶", "🌊"]),
    "秋秋泛舟-2": ("le", ["chèo thuyền ngắm cảnh", "thư giãn", "mùa thu", "chill", "🛶", "🍁"]),
    "秋秋泛舟-3": ("le", ["ngồi thuyền", "vui vẻ", "lãng mạn", "gió mát", "🛶", "✨"]),
    "秋秋泛舟-4": ("le", ["trên sông", "thưởng ngoạn", "mùa thu", "yên bình", "🛶", "🍂"]),
    "秋秋泛舟-5": ("le", ["chèo thuyền cùng nhau", "vui nhộn", "tụ tập", "🛶", "🎉"]),
    "秋秋泛舟-6": ("le", ["cập bến", "hoàn thành chuyến đi", "vui vẻ", "🛶", "✨"]),
    "秋秋赏月-1": ("le", ["ngắm trăng", "trung thu", "dễ thương", "đêm rằm", "🌕", "🐇"]),
    "秋秋赏月-2": ("le", ["thưởng trăng", "ăn bánh", "trung thu", "sum vầy", "🌕", "🥮"]),
    "种草": ("doi", ["thích mê", "muốn mua", "bị dụ mua", "ghiền rồi", "xịn quá", "🌱", "🛍️"]),
    "笑哭": ("cuoi", ["cười ra nước mắt", "cười xỉu", "mắc cười", "haha", "😂", "🤣"]),
    "笑哭了": ("cuoi", ["cười chảy nước mắt", "cười đau bụng", "xỉu ngang", "😂", "🤣"]),
    "笑掉牙": ("cuoi", ["cười rụng răng", "buồn cười quá trời", "hài chết", "😆", "😂"]),
    "篮球": ("doi", ["bóng rổ", "chơi thể thao", "ném rổ", "năng động", "🏀"]),
    "米奇": ("le", ["chuột mickey", "disney", "dễ thương", "vui vẻ", "🐭"]),
    "米妮": ("le", ["chuột minnie", "disney", "nơ hồng", "đáng yêu", "🎀", "🐭"]),
    "粉发": ("meme", ["tóc hồng", "xinh xắn", "nổi bật", "ngầu", "🌸"]),
    "粉色爱心": ("yeu", ["trái tim hồng", "yêu thương", "ngọt ngào", "dễ thương", "🩷", "💖"]),
    "粽子": ("le", ["bánh ú", "bánh chưng", "đoan ngọ", "ngon", "🥟"]),
    "精选": ("meme", ["chất lượng cao", "hàng tuyển", "xuất sắc", "xịn", "⭐", "✨"]),
    "糖果": ("doi", ["kẹo ngọt", "đồ ngọt", "dễ thương", "quà", "🍬"]),
    "糖葫芦": ("doi", ["kẹo hồ lô", "ăn vặt", "ngọt chua", "ngon", "🍡"]),
    "糗大了": ("meme", ["quê xệ", "muối mặt", "bẽ mặt", "xấu hổ quá", "chui xuống lỗ", "😳", "🤦"]),
    "红包": ("le", ["bao lì xì", "tài lộc", "tết", "tiền thưởng", "xin lì xì", "🧧"]),
    "红包多多": ("le", ["lì xì ngập tràn", "giàu to", "tài lộc đầy nhà", "🧧", "💰"]),
    "红包拿来": ("le", ["đưa lì xì đây", "chúc tết đòi quà", "lì xì nào", "🧧", "🤲"]),
    "红太狼": ("le", ["chị sói đỏ", "quát chồng", "chảo rán", "quyền lực", "🐺", "🍳"]),
    "红头巾": ("meme", ["khăn trùm đỏ", "hài hước", "ngầu", "độc lạ", "🧣"]),
    "红旗": ("le", ["cờ đỏ", "chiến thắng", "vẻ vang", "cổ vũ", "🚩"]),
    "红熊茄茄": ("le", ["gấu đỏ", "cà chua", "dễ thương", "nhân vật", "🐻", "🍅"]),
    "红牌大师": ("quao", ["thẻ đỏ", "rời sân", "phạm lỗi", "loại ngay", "cấm", "🟥"]),
    "红狼": ("le", ["sói đỏ", "đặc nhiệm", "ngầu", "game", "🐺", "🔥"]),
    "纸飞机": ("chao", ["máy bay giấy", "gửi tin nhắn", "bay đi", "ước mơ", "✈️"]),
    "细糠": ("meme", ["đồ ngon", "hàng xịn", "nghệ thuật", "quá chất", "ngon miệng", "😋", "✨"]),
    "给你一拳": ("quao", ["cho một đấm bây giờ", "đấm phát", "tức á", "đùa chút", "👊", "💥"]),
    "给力": ("cuoi", ["quá chất", "quá mạnh", "ngon lành", "đỉnh", "hết sảy", "💪", "🔥"]),
    "给跪了": ("meme", ["quỳ lạy", "bái phục", "chịu thua luôn", "đỉnh quá", "🙇", "🧎"]),
    "绝": ("meme", ["tuyệt đỉnh", "hết nước chấm", "chất", "quá đỉnh", "👍", "🔥"]),
    "绝了": ("meme", ["đỉnh quá trời", "hết nước chấm", "không thể tin nổi", "cạn lời", "🤯", "🔥"]),
    "续标识": ("chao", ["giữ chuỗi", "duy trì tương tác", "đừng để mất chuỗi", "🔥", "🔗"]),
    "续火花": ("chao", ["nuôi chuỗi lửa", "giữ lửa tiktok", "nhắn tin giữ chuỗi", "🔥", "💬"]),
    "绿发": ("meme", ["tóc xanh lá", "nổi bật", "chất", "cá tính", "💚"]),
    "绿帽子": ("meme", ["cắm sừng", "mũ xanh", "xu cà na", "đau lòng", "tội nghiệp", "🧢", "💚"]),
    "罗三炮": ("le", ["la tam pháo", "thú cưng", "hoạt hình", "dễ thương", "🐾"]),
    "羊驼": ("meme", ["lạc đà alpaca", "ngơ ngác", "dễ thương", "phun nước", "🦙"]),
    "美羊羊": ("le", ["cừu xinh đẹp", "dễ thương", "nữ tính", "hoạt hình", "🐑", "🎀"]),
    "羞羞哒": ("yeu", ["ngại quá đi", "xấu hổ", "đỏ mặt", "nũng nịu", "😳", "🙈"]),
    "翻白眼": ("quao", ["liếc trắng mắt", "cạn lời", "chán nản", "khinh", "🙄"]),
    "考运爆棚": ("le", ["thi cử thuận lợi", "trúng tủ", "điểm cao", "qua môn", "🎓", "🍀"]),
    "耶": ("cuoi", ["yeah", "vui quá", "chiến thắng", "làm được rồi", "✌️", "🥳"]),
    "胖三斤": ("khoc", ["tăng cân rồi", "béo lên 3 ký", "ăn nhiều quá", "tròn trịa", "🍰", "😭"]),
    "胜利": ("cuoi", ["chiến thắng", "thắng rồi", "đỉnh cao", "vô địch", "✌️", "🏆"]),
    "能送我吗": ("meme", ["tặng mình được không", "xin nha", "mắt long lanh", "cho đi", "🥺", "🙏"]),
    "脑阔疼": ("quao", ["nhức cái đầu", "đau đầu quá", "bó tay", "rối não", "🤯", "🤦"]),
    "脸疼": ("meme", ["rát mặt", "quê độ", "vả mặt đau quá", "bẽ mặt", "😳", "👋"]),
    "脸红": ("yeu", ["đỏ mặt", "ngại ngùng", "bối rối", "thẹn thùng", "😳", "☺️"]),
    "自信学霸": ("cuoi", ["học bá tự tin", "giỏi toàn diện", "thi là đậu", "đeo kính", "🤓", "📚"]),
    "自拍": ("doi", ["chụp selfie", "tự sướng", "lên hình", "xinh đẹp", "🤳", "📸"]),
    "臭美": ("cuoi", ["làm dáng", "tự luyến", "khoe sắc", "soi gương", "xinh ghê", "💅", "😎"]),
    "舔屏": ("yeu", ["liếm màn hình", "mê mẩn", "đẹp quá trời", "u mê", "🤤", "😍"]),
    "色": ("yeu", ["mê gái", "mê trai", "mắt trái tim", "dê xồm", "ngon lành", "😍", "🤤"]),
    "色色": ("yeu", ["mắt tim", "mê mẩn", "ngại ghê", "lộ liễu", "😍", "😏"]),
    "芒狗": ("meme", ["chó xoài", "dễ thương", "hài hước", "mango dog", "🐶", "🥭"]),
    "花朵脸": ("yeu", ["mặt hoa", "xinh tươi", "dễ thương", "nở hoa", "🌸", "😊"]),
    "苦涩": ("khoc", ["đắng cay", "ngậm ngùi", "cười gượng", "khổ tâm", "tủi thân", "🥲", "😔"]),
    "苹果": ("doi", ["quả táo", "bình an", "trái cây", "ăn ngon", "🍎"]),
    "茶": ("doi", ["uống trà", "trà chiều", "hóng biến", "bình tĩnh", "chill", "🍵"]),
    "菜刀": ("quao", ["dao phay", "cảnh cáo", "chặt chém", "tới công chuyện", "🔪"]),
    "菜汪": ("meme", ["chó gà mờ", "gà quá", "chó rau cải", "dễ thương", "🐶", "🥬"]),
    "菜狗": ("meme", ["chó cải thảo", "gà mờ", "tấu hài", "chơi gà quá", "🐶", "🥬"]),
    "萌萌哒": ("yeu", ["siêu dễ thương", "cute phô mai que", "xinh xắn", "ngọt ngào", "🥰", "🎀"]),
    "蓝头巾": ("meme", ["khăn xanh", "nhân vật", "ngầu", "tấu hài", "🧢"]),
    "蕉绿": ("khoc", ["lo âu", "chuối xanh", "stress", "hồi hộp", "bồn chồn", "🍌", "😰"]),
    "虎头": ("le", ["hổ con", "mạnh mẽ", "năm dần", "dễ thương", "🐯"]),
    "虎虎生威": ("le", ["oai phong", "mạnh mẽ", "đỉnh cao", "chúc tết", "🐯", "🔥"]),
    "蛋糕": ("le", ["bánh kem", "chúc mừng sinh nhật", "happy birthday", "tiệc", "🎂"]),
    "蜂医": ("le", ["bác sĩ ong", "game", "hồi máu", "hỗ trợ", "🐝", "🩺"]),
    "蜜蜂小狗": ("yeu", ["cún ong mật", "dễ thương", "ong vàng", "cute", "🐶", "🐝"]),
    "表面呲牙": ("meme", ["ngoài mặt cười toe", "bên trong khóc ròng", "giả vờ vui", "cười gượng", "😁", "🥲"]),
    "表面微笑": ("meme", ["cười giả trân", "lịch sự thôi", "bên trong quạo", "xã giao", "🙂"]),
    "衰": ("khoc", ["xui xẻo", "xu cà na", "thất bại", "hết cứu", "chán đời", "😩", "😞"]),
    "被发现了": ("meme", ["bị phát hiện rồi", "giật mình", "toang", "trốn thôi", "😳", "🫣"]),
    "被窝看球": ("doi", ["nằm chăn xem bóng đá", "ấm áp", "cổ vũ", "xem đá banh", "⚽", "🛏️"]),
    "裂开": ("khoc", ["nứt đôi", "sốc quá", "tan vỡ", "chấn động", "hết hồn", "🤯", "💔"]),
    "装酷": ("cuoi", ["làm bộ ngầu", "đeo kính râm", "tỏ vẻ lạnh lùng", "chất", "😎"]),
    "西瓜": ("doi", ["dưa hấu", "mùa hè", "ăn dưa hóng biến", "mát lạnh", "🍉"]),
    "观月C位": ("le", ["vị trí đẹp ngắm trăng", "trung thu", "nổi bật", "🌕", "✨"]),
    "让我细品": ("meme", ["để ngẫm kỹ xem", "nhấp trà suy ngẫm", "thú vị đó", "nghiền ngẫm", "🍵", "🧐"]),
    "许愿": ("chao", ["ước nguyện", "cầu mong", "thành hiện thực", "chắp tay", "🌠", "🙏"]),
    "调皮": ("cuoi", ["tinh nghịch", "nháy mắt lè lưỡi", "trêu chọc", "lầy lội", "😜"]),
    "谢谢": ("chao", ["cảm ơn", "thank you", "đa tạ", "cảm ơn nhiều nha", "🙏", "😊"]),
    "象": ("doi", ["con voi", "dễ thương", "to lớn", "🐘"]),
    "豹富": ("le", ["bạo phú", "giàu to", "tiền vô như nước", "phát tài", "🐆", "💰"]),
    "贴贴": ("yeu", ["dụi đầu", "thân mật", "ôm ấp", "yêu thương", "cạ má", "🥰", "🫂"]),
    "贴贴红包": ("le", ["tặng lì xì", "dụi đầu xin lì xì", "năm mới vui vẻ", "🧧", "🥰"]),
    "赞": ("chao", ["thích", "like", "hay lắm", "tuyệt", "ngon", "👍"]),
    "走一个": ("cuoi", ["làm một ly", "cạn chén", "triển luôn", "chiến", "🍻", "🚀"]),
    "超人": ("cuoi", ["siêu nhân", "anh hùng", "cứu thế", "bay lên", "🦸", "💪"]),
    "超喜欢": ("yeu", ["cực kỳ thích", "yêu lắm luôn", "mê mệt", "trái tim", "😍", "💖"]),
    "超级ok": ("chao", ["siêu ok", "quá chuẩn", "đồng ý 100%", "tuyệt vời", "👌", "✨"]),
    "超级爱": ("yeu", ["siêu yêu", "yêu hết mức", "thả tim", "mê lắm", "❤️", "🥰"]),
    "超级赞": ("chao", ["siêu đỉnh", "quá tuyệt vời", "10 điểm", "xuất sắc", "👍", "🔥"]),
    "超级转圈": ("cuoi", ["xoay vòng vòng", "vui hết nấc", "phấn khích", "quẩy", "🥳", "💫"]),
    "超级鼓掌": ("cuoi", ["vỗ tay rầm rộ", "hoan hô nhiệt liệt", "tuyệt vời", "👏", "🎉"]),
    "足球": ("doi", ["bóng đá", "đá banh", "vào rồi", "thể thao", "⚽"]),
    "路过": ("chao", ["đi ngang qua", "lượn lờ", "tình cờ ghé xem", "hóng nhẹ", "🚶", "👀"]),
    "跳跳": ("cuoi", ["nhảy nhót", "tung tăng", "vui vẻ", "háo hức", "🥳", "🐰"]),
    "跺脚": ("quao", ["giậm chân", "tức tối", "hờn dỗi", "nũng nịu", "😤", "💢"]),
    "踩": ("quao", ["giẫm", "dẫm đạp", "chê", "dislike", "tức", "👎", "😠"]),
    "蹲后续": ("meme", ["hóng phần tiếp theo", "lót dép hóng", "chờ biến", "xem tiếp", "🍉", "🪑"]),
    "躺平": ("doi", ["nằm ườn", "mặc kệ đời", "buông xuôi", "lười biếng", "nghỉ ngơi", "🛌", "😮‍💨"]),
    "转圈": ("cuoi", ["xoay tròn", "chóng mặt", "vui vẻ", "nhảy múa", "💫", "🥳"]),
    "辣眼睛": ("quao", ["nhức mắt quá", "chói mắt", "không dám nhìn", "kinh dị", "🙈", "👀"]),
    "过年牛": ("le", ["trâu đón tết", "năm mới vui vẻ", "phát tài", "🐮", "🧧"]),
    "过年鼠": ("le", ["chuột đón tết", "năm mới an khang", "lì xì", "🐭", "🧧"]),
    "还得是你": ("meme", ["đúng là chỉ có bạn", "trùm cuối", "quá nể", "đỉnh", "👍", "🫡"]),
    "还得是我": ("cuoi", ["đúng là chỉ có tui", "tự hào", "quá đỉnh", "oách", "😎", "👑"]),
    "进球啦": ("cuoi", ["vào rồi", "goal", "ghi bàn", "ăn mừng", "bóng đá", "⚽", "🎉"]),
    "追剧": ("doi", ["cày phim", "xem phim", "nghiện phim", "bỏng ngô", "📺", "🍿"]),
    "送你花花": ("yeu", ["tặng bạn bông hoa", "dễ thương", "cảm ơn", "yêu", "🌸", "💐"]),
    "送心": ("yeu", ["gửi trái tim", "tặng tim", "yêu thương", "❤️", "💌"]),
    "送玫瑰": ("yeu", ["tặng hoa hồng", "lãng mạn", "tỏ tình", "cảm ơn", "🌹"]),
    "送花": ("yeu", ["tặng hoa", "cảm ơn", "chúc mừng", "tươi tắn", "💐", "🌸"]),
    "送花花": ("yeu", ["tặng hoa hoa", "ngoan xinh yêu", "thương", "🌸", "🥰"]),
    "递花": ("yeu", ["đưa hoa", "làm hòa nha", "tặng bạn", "dễ thương", "🌷", "🌹"]),
    "逞强落泪": ("khoc", ["cố tỏ ra ổn nhưng nước mắt rơi", "gượng cười", "tủi thân", "🥲", "😭"]),
    "鄙视": ("quao", ["khinh bỉ", "coi thường", "liếc mắt", "chê", "😒", "🙄"]),
    "酸Q": ("meme", ["cảm ơn nhiều", "sượng", "bất lực", "thank you", "cạn lời", "😅", "🙏"]),
    "金榜题名": ("le", ["đỗ đạt", "bảng vàng", "thi đậu", "thành công", "🎓", "🏆"]),
    "金牌": ("le", ["huy chương vàng", "top 1", "nhà vô địch", "xuất sắc", "🥇"]),
    "锦鲤": ("le", ["cá chép may mắn", "xin vía", "phát tài", "cầu gì được nấy", "🐟", "🍀"]),
    "闪亮登场": ("cuoi", ["xuất hiện rực rỡ", "lên sóng", "chói lòa", "ngôi sao", "✨", "🌟"]),
    "闭嘴": ("quao", ["im mồm", "nói ít thôi", "khóa miệng", "suỵt", "🤐", "😶"]),
    "问号脸": ("meme", ["mặt dấu hỏi chấm", "ủa là sao", "không hiểu", "ngơ ngác", "❓", "🤨"]),
    "阴晴圆缺": ("le", ["trăng tròn trăng khuyết", "trung thu", "tâm trạng thất thường", "🌓", "🌕"]),
    "阴险": ("meme", ["nham hiểm", "cười gian", "mưu mô", "nguy hiểm", "😈", "😏"]),
    "难过": ("khoc", ["buồn bã", "tủi thân", "chán nản", "đau lòng", "😢", "😔"]),
    "雪人": ("le", ["người tuyết", "mùa đông", "giáng sinh", "dễ thương", "☃️", "❄️"]),
    "雪国幻梦": ("le", ["xứ sở tuyết", "giấc mơ tuyết", "lấp lánh", "mùa đông", "❄️", "✨"]),
    "雪球": ("le", ["ném tuyết", "quả cầu tuyết", "vui chơi", "mùa đông", "❄️"]),
    "雪花": ("le", ["bông tuyết", "lạnh lẽo", "mùa đông", "giáng sinh", "❄️"]),
    "震惊": ("meme", ["sốc nặng", "chấn động", "kinh ngạc", "hết hồn", "😱", "🤯"]),
    "露娜": ("le", ["luna", "game", "ánh trăng", "ngầu", "🌙", "⚔️"]),
    "面无表情": ("meme", ["mặt đơ", "vô cảm", "cạn lời", "không cảm xúc", "😐", "😑"]),
    "鞠躬": ("chao", ["cúi chào", "xin lỗi", "cảm ơn chân thành", "lịch sự", "🙇"]),
    "鞭炮": ("le", ["pháo tết", "đón giao thừa", "rộn ràng", "năm mới", "🧨", "🎉"]),
    "飞吻": ("yeu", ["hôn gió", "thơm cái", "chụt chụt", "yêu thương", "😘", "💋"]),
    "饥饿": ("doi", ["đói bụng", "cồn cào", "muốn ăn", "sắp xỉu vì đói", "🤤", "🍽️"]),
    "马上到": ("chao", ["tới liền đây", "đợi chút sắp tới rồi", "đang chạy", "🏃", "💨"]),
    "马到成功": ("le", ["mã đáo thành công", "thuận lợi", "thành đạt", "chúc mừng", "🐎", "🏆"]),
    "马卡龙": ("doi", ["bánh macaron", "ngọt ngào", "dễ thương", "đồ ngọt", "🧁"]),
    "马可波罗": ("le", ["marco polo", "xạ thủ", "game", "ngầu", "🔫", "🎮"]),
    "马市长": ("le", ["thị trưởng ngựa", "zootopia", "ngầu", "chức vụ", "🐴"]),
    "骇爪": ("le", ["nhân vật game", "hack", "ngầu", "đặc nhiệm", "🎮", "⚡"]),
    "骷髅": ("meme", ["đầu lâu", "hết hồn", "chết khiếp", "khô héo", "xỉu", "💀", "☠️"]),
    "高飞": ("le", ["chó goofy", "disney", "ngố tàu", "hài hước", "🐶"]),
    "魔鬼笑": ("meme", ["cười ác quỷ", "cười khoái trá", "hahaha", "nguy hiểm", "😈"]),
    "鲁班七号": ("le", ["lỗ ban số 7", "nhân vật game", "nhỏ con", "hài hước", "🤖", "🎮"]),
    "黄发": ("meme", ["tóc vàng", "chất chơi", "nổi bật", "ngầu", "💛"]),
    "黄瓜": ("doi", ["dưa chuột", "dưa leo", "thanh mát", "ăn vặt", "🥒"]),
    "黄金薯": ("le", ["khoai lang vàng", "rednote", "sang chảnh", "lấp lánh", "✨"]),
    "黑脸": ("quao", ["sầm mặt", "đen mặt", "quạo rồi", "không vui", "ngại", "🌚", "😠"]),
    "黑薯问号": ("meme", ["hỏi chấm", "ủa alo", "không hiểu nổi", "bất lực", "🤨", "❓"]),
    "黛丝": ("le", ["vịt daisy", "disney", "dễ thương", "nơ hồng", "🦆", "🎀"]),
    "鼓掌": ("cuoi", ["vỗ tay", "hoan hô", "chúc mừng", "tuyệt vời", "👏"]),
    "鼾睡": ("doi", ["ngủ ngáy", "ngủ say", "khò khò", "mệt rồi", "😴", "💤"]),

    # Extra animated TV / QQ / RedNote expressions (ensure 100% covered)
    "黑人问号": ("meme", ["chấm hỏi", "ủa alo", "không hiểu luôn", "cạn lời", "hỏi chấm", "🤨", "❓"]),
    "大佬": ("meme", ["đại ca", "pro", "trùm", "ngầu đét", "xin bái phục", "😎", "👑"]),
    "调侃": ("meme", ["cà khịa", "trêu chọc", "đùa giỡn", "nhếch mép", "troll", "😏", "😜"]),
    "流鼻血": ("yeu", ["chảy máu mũi", "quá mê", "xỉu vì đẹp", "mê mẩn", "🩸", "😍"]),
    "呕吐": ("quao", ["nôn ói", "ghê quá", "óe", "ngán tận cổ", "🤮", "🤢"]),
    "目瞪口呆": ("meme", ["trợn tròn mắt", "há hốc mồm", "sốc nặng", "đứng hình", "😲", "😱"]),
    "睡着": ("doi", ["ngủ mất rồi", "ngủ gật", "khò khò", "chúc ngủ ngon", "😴", "💤"]),
    "腼腆": ("yeu", ["e thẹn", "ngại ngùng", "đỏ mặt", "hiền lành", "☺️", "😳"]),
    "鬼脸": ("cuoi", ["mặt quỷ", "trêu ngươi", "lè lưỡi", "tấu hài", "😜", "🤪"]),
    "发财": ("le", ["phát tài", "giàu to", "tiền vô như nước", "lộc lá", "💰", "🤑"]),
    "超级ok": ("chao", ["siêu ok", "quá chuẩn", "đồng ý 100%", "👌", "✅"]),
    "超级转圈": ("cuoi", ["xoay vòng vòng", "vui hết nấc", "phấn khích", "🥳", "💫"]),
    "超级鼓掌": ("cuoi", ["vỗ tay nhiệt liệt", "hoan hô", "tuyệt vời", "👏", "🎉"]),
    "超级爱": ("yeu", ["siêu yêu", "yêu hết mình", "thả tim", "❤️", "😍"]),
    "超级赞": ("chao", ["siêu đỉnh", "quá tuyệt vời", "xuất sắc", "👍", "🔥"]),
    "馋": ("doi", ["thèm ăn", "chảy dãi", "ngon quá", "mlem", "đói bụng", "🤤", "😋"]),
}

# Prefix / pattern extensions for qq/bilibili/douyin compound labels not directly listed in ZH_MAP
CAPOO_CN_MAP: dict[str, list[str]] = {
    "开心": ["vui vẻ", "cười tươi", "hớn hở", "😄"],
    "兴奋": ["phấn khích", "háo hức", "hưng phấn", "🤩"],
    "甜蜜": ["ngọt ngào", "lãng mạn", "hạnh phúc", "🥰"],
    "幸福": ["hạnh phúc", "yêu thương", "ấm áp", "💖"],
    "喜欢": ["thích quá", "yêu thích", "u mê", "😍"],
    "爱你": ["yêu bạn", "yêu lắm", "thả tim", "❤️"],
    "拥抱": ["ôm chặt", "ôm ấp", "thương thương", "🫂"],
    "抱抱": ["ôm cái nào", "xin ôm", "vỗ về", "🤗"],
    "亲亲": ["hôn hôn", "chụt chụt", "thơm má", "😘"],
    "亲吻": ["hôn môi", "thơm cái", "tình cảm", "💋"],
    "撒娇": ["làm nũng", "nũng nịu", "đáng yêu", "🥺"],
    "害羞": ["ngại ngùng", "đỏ mặt", "e thẹn", "😳"],
    "得意": ["đắc ý", "tự hào", "oách", "😏"],
    "感动": ["cảm động", "xúc động", "thương quá", "🥹"],
    "庆祝": ["ăn mừng", "chúc mừng", "quẩy lên", "🎉"],
    "欢呼": ["hoan hô", "vui mừng", "tuyệt vời", "🙌"],
    "加油": ["cố lên", "fighting", "quyết tâm", "💪"],
    "比心": ["thả tim", "bắn tim", "yêu", "🫶"],
    "愤怒": ["tức giận", "quạo", "phẫn nộ", "😡"],
    "生气": ["giận rồi", "bực mình", "cáu", "😠"],
    "暴躁": ["nổi nóng", "cục súc", "bùng cháy", "🤬"],
    "暴怒": ["nổi điên", "tức điên", "nộ khí", "💢"],
    "崩溃": ["sụp đổ", "toang rồi", "bất lực", "😭"],
    "绝望": ["tuyệt vọng", "chán đời", "hết cứu", "😩"],
    "难过": ["buồn bã", "đau lòng", "tủi thân", "😢"],
    "哭泣": ["khóc lóc", "rơi nước mắt", "hu hu", "😭"],
    "大哭": ["khóc lớn", "òa khóc", "tức tưởi", "😭"],
    "委屈": ["tủi thân", "ấm ức", "mếu máo", "🥺"],
    "心碎": ["tan vỡ", "đau lòng", "thất tình", "💔"],
    "捂脸": ["che mặt", "ngại quá", "khóc thầm", "🤦"],
    "工作": ["làm việc", "cày việc", "đi làm", "💼"],
    "加班": ["tăng ca", "cày deadline", "overtime", "😓"],
    "疲惫": ["mệt mỏi", "kiệt sức", "oải quá", "😮‍💨"],
    "摸鱼": ["trốn việc", "lười biếng", "thảnh thơi", "🐟"],
    "摆烂": ["buông xuôi", "nằm ườn", "mặc kệ đời", "🛌"],
    "困倦": ["buồn ngủ", "mệt lả", "mắt díp lại", "😴"],
    "睡觉": ["đi ngủ", "ngủ ngon", "khò khò", "💤"],
    "打哈欠": ["ngáp dài", "buồn ngủ quá", "oải", "🥱"],
    "喝茶": ["uống trà", "bình tĩnh", "xem biến", "🍵"],
    "喝咖啡": ["uống cà phê", "tỉnh táo", "cày việc", "☕"],
    "困惑": ["khó hiểu", "lú lẫn", "bối rối", "🤔"],
    "无奈": ["bất lực", "chịu thua", "ngán ngẩm", "😅"],
    "打字": ["gõ phím", "nhắn tin", "làm việc", "⌨️"],
    "笔记本电脑": ["laptop", "máy tính", "deadline", "💻"],
    "电脑": ["máy tính", "màn hình", "làm việc", "🖥️"],
    "烦躁": ["bực bội", "cáu gắt", "stress", "😤"],
    "贪吃": ["ham ăn", "đói bụng", "măm măm", "😋"],
    "炫耀": ["khoe khoang", "giàu sang", "tiền nhiều", "🤑"],
    "纸币": ["tiền bay", "viêm màng túi", "hết tiền", "💸"],
    "冒烟": ["bốc khói", "tức xì khói", "quạo", "😤"],
    "气晕": ["tức xỉu", "ngất xỉu", "cay quá", "😵"],
    "伤心": ["buồn lòng", "đau xót", "thất vọng", "💔"],
    "淋雨": ["dầm mưa", "cô đơn", "thảm thương", "🌧️"],
    "恐怖": ("sợ hãi", ["sợ hãi", "hoảng hốt", "😱"])[1],
}

CLEAN_CAPOO_FOLDERS: frozenset[str] = frozenset({
    "013-CAPOO-SP-capoo_sp_animated",
    "023-Capoo-IMG2D-Animated_Capoo",
    "033-Capoo-2-IMG2D-AnimatedCapoo",
    "035-capoo-stricker-sticker_b0473b50_by_moe_sticker_bot",
    "037-Capoo-3-IMG2D-YourCapoo",
    "039-HyperCapoo-HyperCapoo",
    "043-HappyCapoo-HappyCapoo",
    "045-Capoo-4-IMG2D-More_Capoo",
    "072-BugCat-Capoo-10-p_aTrzSZkSezo5kNxSm4qf_by_SigStick26Bot",
    "077-BugCat-Capoo-8-p_SDoBUyA1DsPZn8arY4uv_by_SigStick23Bot",
    "078-BugCat-Capoo-12-p_RiNQwLTQIrpagNxVUzUR_by_SigStick15Bot",
    "083-CrazyCapoo-CrazyCapoo",
    "084-BugCat-Capoo-5-p_YLdPfhObvNSB1qlMQHTL_by_SigStickBot",
    "089-咖波-動態-Emoji-1-Capoo_Stickers-CapooEmojiAnimated1",
    "091-Capoowork-Animated-2-fStikBot-capooworkanimated2_by_fStikBot",
    "093-咖波-動態1-Capoo_Stickers-Capoo_Dynamic1",
    "094-FatTutuCapoo-fStikBot-FatTutuCapoo_by_fStikBot",
    "095-Classic-Capoo-Animated-3-fStikBot-classiccapooanimated3_by_fStikBot",
    "097-BugCat-Capoo-4-p_t8IWG5JkMOi3j8mgfyEc_by_SigStick3Bot",
    "098-Capoo-Office-Therapy-Bugcat-fStikBot-capooofficetherapybugcat_by_fStikBot",
    "160-咖波愛返工力量-capoo_working_by_moe_sticker_bot",
    "286-Alarmcapoo-fStikBot-Alarmcapoo_by_fStikBot",
    "288-Capoo-Chicken-Orange-Juice-fStikBot-capoochickenorangejuice_by_fStikBot",
    "294-HardWorkCapoo-fStikBot-HardWorkCapoo_by_fStikBot",
    "325-BugCat-Capoo-9-p_Q9sVaAkcvo452P4Z7Crb_by_SigStick3Bot",
    "335-Classic-Capoo-Animated-4-fStikBot-classiccapooanimated4_by_fStikBot",
    "354-Classic-Capoo-Animated-fStikBot-classiccapooanimated_by_fStikBot",
})


def fetch_bytes(url: str, timeout: int = 12, retries: int = 3) -> bytes:
    last_err: Exception | None = None
    for att in range(retries):
        try:
            req = urllib.request.Request(url, headers=HEADERS)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            last_err = err
            if att + 1 < retries:
                time.sleep(0.35 * (att + 1))
    assert last_err is not None
    raise last_err


def find_browser() -> str:
    for candidate in (
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        shutil.which("msedge") or "",
        shutil.which("chrome") or "",
    ):
        if candidate and os.path.isfile(candidate):
            return candidate
    raise FileNotFoundError("Microsoft Edge or Google Chrome not found for SVG rendering.")


def ascii_slug(text: str, fallback: str = "sticker") -> str:
    nfd = unicodedata.normalize("NFD", text)
    ascii_only = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    ascii_only = ascii_only.replace("đ", "d").replace("Đ", "D").lower()
    slug = CLEAN_STEM_RE.sub("_", ascii_only).strip("_")
    return (slug[:32] or fallback).strip("_")


def clean_tags(tags: list[str]) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for raw in tags:
        t = unicodedata.normalize("NFC", raw).strip()
        if not t or CJK_RE.search(t):
            continue
        k = t.lower()
        if k not in seen:
            seen.add(k)
            out.append(t)
    return out[:14]


def resolve_zh_entry(label: str) -> tuple[str, list[str]] | None:
    """Resolve Chinese/English label from Augenstern OwO.json into (category, Vietnamese tags)."""
    key = label.strip()
    if key in ZH_MAP:
        cat, tags = ZH_MAP[key]
        return cat, clean_tags(tags)
    if key.startswith("tv_"):
        sub = key[3:]
        if sub in ZH_MAP:
            cat, tags = ZH_MAP[sub]
            return cat, clean_tags(list(tags) + ["bilibili", "tv nhỏ", "tivi"])
    return None


def resolve_capoo_tags(item: dict) -> list[str]:
    """Translate structured Capoo vault metadata into clean Vietnamese tags + emoji."""
    tags: list[str] = []
    blob = " ".join([
        item.get("emotion", ""),
        item.get("action", ""),
        item.get("description", ""),
        " ".join(item.get("tags", [])),
    ])
    for zh, vi_list in CAPOO_CN_MAP.items():
        if zh in blob:
            tags.extend(vi_list)
    tags.extend(["capoo", "mèo sâu", "bọ mèo", "gif động", "dễ thương"])
    return clean_tags(tags)


def render_tiktok_46_svgs(svg_paths: list[Path], out_dir: Path, browser: str) -> list[tuple[str, str]]:
    """Render 46 SVG secret emojis into crisp transparent 256x256 PNGs using headless Edge/Chrome."""
    out_dir.mkdir(parents=True, exist_ok=True)
    items = [
        {"stem": p.stem, "src": "data:image/svg+xml;base64," + base64.b64encode(p.read_bytes()).decode("ascii")}
        for p in sorted(svg_paths, key=lambda p: p.stem.lower())
    ]
    html_doc = (
        "<!doctype html><html><body><pre id=\"out\"></pre><script>\n"
        f"const items = {json.dumps(items)};\n"
        "(async () => {\n"
        "  const res = {};\n"
        "  const c = document.createElement('canvas'); c.width = 256; c.height = 256;\n"
        "  const ctx = c.getContext('2d');\n"
        "  for (const it of items) {\n"
        "    const img = new Image();\n"
        "    img.src = it.src;\n"
        "    await new Promise((ok, bad) => { img.onload = ok; img.onerror = bad; });\n"
        "    ctx.clearRect(0, 0, 256, 256);\n"
        "    const s = Math.min(240 / Math.max(1, img.width), 240 / Math.max(1, img.height));\n"
        "    const w = img.width * s, h = img.height * s;\n"
        "    ctx.drawImage(img, (256 - w) / 2, (256 - h) / 2, w, h);\n"
        "    res[it.stem] = c.toDataURL('image/png');\n"
        "  }\n"
        "  document.getElementById('out').textContent = JSON.stringify(res);\n"
        "  document.title = 'DONE';\n"
        "})();\n"
        "</script></body></html>"
    )
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as tf:
        tf.write(html_doc)
        html_path = Path(tf.name)
    try:
        proc = subprocess.run(
            [browser, "--headless=new", "--disable-gpu", "--no-sandbox", "--virtual-time-budget=8000", "--dump-dom", html_path.as_uri()],
            capture_output=True, text=True, timeout=45, check=True,
        )
        m = re.search(r'<pre id="out">(.*?)</pre>', proc.stdout, re.S)
        if not m or not m.group(1).strip():
            raise RuntimeError("Headless SVG render returned empty payload.")
        decoded = json.loads(html.unescape(m.group(1)))
    finally:
        html_path.unlink(missing_ok=True)

    written: list[tuple[str, str]] = []
    for idx, svg_p in enumerate(sorted(svg_paths, key=lambda p: p.stem.lower()), 1):
        stem = svg_p.stem
        b64_png = decoded[stem].split(",", 1)[1]
        fname = f"{idx:02d}_{ascii_slug(stem)}.png"
        write_atomic(out_dir / fname, base64.b64decode(b64_png))
        written.append((fname, stem))
    return written


def convert_apng_to_gif(src: Path, dst: Path, max_dim: int = 220) -> None:
    """Convert animated APNG to transparent GIF89a with ffmpeg + Pillow LZW fallback."""
    vf = (
        f"scale='min({max_dim},iw)':'min({max_dim},ih)':force_original_aspect_ratio=decrease:flags=lanczos,"
        "split[s0][s1];"
        "[s0]palettegen=max_colors=128:reserve_transparent=1:stats_mode=diff[p];"
        "[s1][p]paletteuse=dither=bayer:bayer_scale=3:diff_mode=rectangle:alpha_threshold=128"
    )
    tmp = dst.with_suffix(".gif.tmp")
    proc = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf", vf, "-loop", "0", str(tmp)],
        capture_output=True, timeout=30,
    )
    if proc.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 0:
        try:
            with Image.open(tmp) as gim:
                if gim.format == "GIF" and getattr(gim, "n_frames", 1) >= 2:
                    raw = tmp.read_bytes()
                    if validate_gif_stream(raw):
                        tmp.replace(dst)
                        return
        except Exception:
            pass
    tmp.unlink(missing_ok=True)

    # Fallback: manual per-frame RGBA extraction + spec-compliant GIF89a encoder
    frames: list[Image.Image] = []
    durations: list[int] = []
    with Image.open(src) as im:
        nf = getattr(im, "n_frames", 1)
        for fi in range(nf):
            im.seek(fi)
            fr = im.convert("RGBA")
            if max(fr.size) > max_dim:
                fr.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
            frames.append(fr)
            durations.append(int(im.info.get("duration") or 50))
    avg_cs = max(3, round((sum(durations) / max(1, len(durations))) / 10))
    gif_bytes = encode_animated_gif(frames, delay_cs=avg_cs)
    write_atomic(dst, gif_bytes)


def save_static_png(src: Path, dst: Path, max_dim: int = 320) -> None:
    """Normalize static PNG/WebP sticker into crisp RGBA PNG <= max_dim."""
    with Image.open(src) as im:
        rgba = im.convert("RGBA")
    if max(rgba.size) > max_dim:
        rgba.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    rgba.save(buf, format="PNG", optimize=True)
    write_atomic(dst, buf.getvalue())


def copy_clean_gif(src: Path, dst: Path, max_dim: int = 240) -> None:
    """Copy or downscale a large animated GIF cleanly while preserving GIF89a validity."""
    raw = src.read_bytes()
    with Image.open(io.BytesIO(raw)) as im:
        w, h = im.size
        if max(w, h) <= max_dim and src.stat().st_size <= 1_500_000 and validate_gif_stream(raw):
            write_atomic(dst, raw)
            return
    vf = (
        f"scale='min({max_dim},iw)':'min({max_dim},ih)':force_original_aspect_ratio=decrease:flags=lanczos,"
        "split[s0][s1];"
        "[s0]palettegen=max_colors=128:reserve_transparent=1:stats_mode=diff[p];"
        "[s1][p]paletteuse=dither=bayer:bayer_scale=3:diff_mode=rectangle:alpha_threshold=128"
    )
    tmp = dst.with_suffix(".gif.tmp")
    proc = subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-vf", vf, "-loop", "0", str(tmp)],
        capture_output=True, timeout=30,
    )
    if proc.returncode == 0 and tmp.is_file() and tmp.stat().st_size > 0:
        with Image.open(tmp) as gim:
            if getattr(gim, "n_frames", 1) >= 2:
                tmp.replace(dst)
                return
    tmp.unlink(missing_ok=True)
    write_atomic(dst, raw)


def ensure_sources(cache_dir: Path) -> tuple[Path, Path, Path, Path]:
    """Download/verify cached GitHub & Capoo assets quickly with bounded timeouts."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    tt_dir = cache_dir / "tiktok-emojis"
    if not (tt_dir / "materials").is_dir():
        zbytes = fetch_bytes(TIKTOK_ZIP_URL, timeout=15)
        with zipfile.ZipFile(io.BytesIO(zbytes)) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                rel = info.filename.split("/", 1)[1] if "/" in info.filename else info.filename
                if rel.startswith("materials/") and rel.endswith(".svg"):
                    out = tt_dir / rel
                    out.parent.mkdir(parents=True, exist_ok=True)
                    with zf.open(info) as s, open(out, "wb") as d:
                        d.write(s.read())

    aug_dir = cache_dir / "Augenstern-O-Stickers"
    aug_dir.mkdir(parents=True, exist_ok=True)
    owo_path = aug_dir / "OwO.json"
    if not owo_path.is_file():
        write_atomic(owo_path, fetch_bytes(AUG_RAW_BASE + "OwO.json"))
    owo = json.loads(owo_path.read_text(encoding="utf-8"))

    wanted_keys = [
        "抖音", "小红书", "哔哩哔哩-TV小电视",
        "QQ-QQ黄脸", "QQ-小黄脸表情", "QQ-汪汪", "QQ-喜花妮", "QQ-企鹅", "QQ-噗噗星人",
    ]
    missing: list[str] = []
    seen_rel: set[str] = set()
    for k in wanted_keys:
        for item in owo[k]["container"]:
            m = re.search(r"Augenstern-O/Stickers/([^\"']+)", item["icon"])
            if m:
                rel = m.group(1)
                if rel not in seen_rel:
                    seen_rel.add(rel)
                    local = aug_dir / Path(rel)
                    if not (local.is_file() and local.stat().st_size > 0):
                        missing.append(rel)
    if missing:
        print(f"Downloading {len(missing)} Augenstern sticker files...", flush=True)
        def dl_one(rel: str) -> None:
            local = aug_dir / Path(rel)
            url = AUG_RAW_BASE + urllib.parse.quote(rel)
            write_atomic(local, fetch_bytes(url, timeout=12))
        with ThreadPoolExecutor(max_workers=16) as pool:
            list(pool.map(dl_one, missing))

    hnly_path = cache_dir / "hnlyzxf_douyin_info.json"
    if not hnly_path.is_file():
        write_atomic(hnly_path, fetch_bytes(HNLY_INFO_URL))

    cap_manifest = cache_dir / "capoo_verified_75.json"
    if not cap_manifest.is_file():
        gal_path = cache_dir / "capoo_gallery.json"
        if not gal_path.is_file():
            write_atomic(gal_path, fetch_bytes(CAPOO_GALLERY_JSON, timeout=15))
        gal = json.loads(gal_path.read_text(encoding="utf-8"))
        bad_words = ("便便", "屎", "尿", "屁", "马桶", "内裤", "裸")
        cands = [
            x for x in gal
            if x.get("folder") in CLEAN_CAPOO_FOLDERS
            and not any(w in (x.get("emotion", "") + x.get("action", "") + x.get("description", "")) for w in bad_words)
        ]
        buckets_cfg = [
            ("TikTok Capoo Vui & Yêu (GIF)", ("开心", "兴奋", "甜蜜", "喜欢", "爱你", "亲", "抱", "比心", "鼓掌", "得意", "感动", "庆祝", "加油", "撒娇", "晚安")),
            ("TikTok Capoo Quạo & Khóc (GIF)", ("愤怒", "生气", "暴躁", "崩溃", "难过", "哭", "委屈", "无奈", "震惊", "惊恐", "吐血", "绝望", "心碎")),
            ("TikTok Capoo Đời Sống (GIF)", ("工作", "加班", "电脑", "吃", "睡", "累", "困", "摸鱼", "打字", "喝茶", "奶茶", "咖啡", "追剧", "睡觉", "运动", "游戏")),
        ]
        pool_items = []
        seen_gif: set[str] = set()
        for bname, kws in buckets_cfg:
            scored = []
            for x in cands:
                blob = x.get("emotion", "") + " " + x.get("action", "") + " " + " ".join(x.get("tags", []))
                sc = sum(1 for w in kws if w in blob)
                if sc > 0:
                    scored.append((sc, x))
            scored.sort(key=lambda t: -t[0])
            picked_sets: dict[str, int] = {}
            added = 0
            for _, x in scored:
                key = x.get("gif", "")
                s = x.get("folder", "")
                if key in seen_gif or picked_sets.get(s, 0) >= 6:
                    continue
                picked_sets[s] = picked_sets.get(s, 0) + 1
                seen_gif.add(key)
                pool_items.append((bname, x))
                added += 1
                if added >= 75:
                    break

        cap_pool_dir = cache_dir / "Capoo_Pool"
        cap_pool_dir.mkdir(parents=True, exist_ok=True)
        def dl_cap(it: tuple[str, dict]) -> tuple[str, dict, str | None, int]:
            bname, x = it
            out = cap_pool_dir / f"{x['folder']}__{x['gif']}".replace("/", "_")
            if not (out.is_file() and out.stat().st_size > 100):
                try:
                    raw = fetch_bytes(CAPOO_GIF_BASE + urllib.parse.quote(x["folder"]) + "/" + urllib.parse.quote(x["gif"]), timeout=10)
                    write_atomic(out, raw)
                except Exception:
                    return bname, x, None, 0
            try:
                with Image.open(out) as im:
                    nf = getattr(im, "n_frames", 1)
                    if im.format != "GIF" or nf < 2:
                        return bname, x, None, 0
                    im.seek(0)
                    rgba = im.convert("RGBA")
                    w, h = rgba.size
                    corners = [rgba.getpixel((0, 0)), rgba.getpixel((w - 1, 0)), rgba.getpixel((0, h - 1)), rgba.getpixel((w - 1, h - 1))]
                    if any(px[3] > 200 and max(px[:3]) < 160 for px in corners):
                        return bname, x, None, 0
                return bname, x, str(out), nf
            except Exception:
                pass
            return bname, x, None, 0

        final_capoo: dict[str, list[dict]] = {b[0]: [] for b in buckets_cfg}
        with ThreadPoolExecutor(max_workers=12) as pool:
            for bname, x, pstr, nf in pool.map(dl_cap, pool_items):
                if pstr and len(final_capoo[bname]) < 25:
                    rec = dict(x)
                    rec["cached_path"] = pstr
                    rec["n_frames"] = nf
                    final_capoo[bname].append(rec)
        write_atomic(cap_manifest, json.dumps(final_capoo, ensure_ascii=False, indent=2).encode("utf-8"))

    return tt_dir, aug_dir, hnly_path, cap_manifest


def audit_dictionary(owo: dict, cap_data: dict) -> list[str]:
    """Verify every unique label resolves cleanly with valid category and >= 4 non-CJK Vietnamese tags."""
    wanted = [
        "抖音", "小红书", "哔哩哔哩-TV小电视",
        "QQ-QQ黄脸", "QQ-小黄脸表情", "QQ-汪汪", "QQ-喜花妮", "QQ-企鹅", "QQ-噗噗星人",
    ]
    unmapped: list[str] = []
    for k in wanted:
        for it in owo[k]["container"]:
            lbl = it["text"].strip()
            res = resolve_zh_entry(lbl)
            if res is None or res[0] not in DOUYIN_CATEGORIES or len(res[1]) < 4:
                if lbl not in unmapped:
                    unmapped.append(lbl)
    for bname, lst in cap_data.items():
        for it in lst:
            if len(resolve_capoo_tags(it)) < 4:
                unmapped.append(f"capoo:{bname}:{it.get('gif')}")
    return unmapped


def build_zips(out_dir: Path, full_zip: Path, tags_zip: Path) -> tuple[tuple[int, int], tuple[int, int]]:
    full_zip.parent.mkdir(parents=True, exist_ok=True)
    tags_zip.parent.mkdir(parents=True, exist_ok=True)
    tmp_full = full_zip.with_suffix(".zip.tmp")
    tmp_tags = tags_zip.with_suffix(".zip.tmp")
    full_count = 0
    tags_count = 0
    pack_dirs = sorted((p for p in out_dir.iterdir() if p.is_dir()), key=lambda p: p.name.lower())

    with zipfile.ZipFile(tmp_full, "w", compression=zipfile.ZIP_STORED) as zfull, \
            zipfile.ZipFile(tmp_tags, "w", compression=zipfile.ZIP_DEFLATED) as ztags:
        for pdir in pack_dirs:
            tf = pdir / "tags.json"
            if tf.is_file():
                zfull.write(tf, arcname=f"{pdir.name}/tags.json", compress_type=zipfile.ZIP_DEFLATED)
                ztags.write(tf, arcname=f"{pdir.name}/tags.json")
                full_count += 1
                tags_count += 1
            for fp in sorted(pdir.iterdir(), key=lambda p: p.name.lower()):
                if fp.is_file() and fp.suffix.lower() in (".png", ".gif", ".webp"):
                    zfull.write(fp, arcname=f"{pdir.name}/{fp.name}")
                    full_count += 1

    tmp_full.replace(full_zip)
    tmp_tags.replace(tags_zip)
    return (full_count, full_zip.stat().st_size), (tags_count, tags_zip.stat().st_size)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build TikTok/Douyin/RedNote/QQ/Capoo sticker & GIF packs.")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--zip", type=Path, default=DEFAULT_ZIP)
    parser.add_argument("--tags-zip", type=Path, default=DEFAULT_TAGS_ZIP)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--check-dict-only", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    t0 = time.time()
    tt_dir, aug_dir, hnly_path, cap_manifest = ensure_sources(args.cache_dir)
    owo = json.loads((aug_dir / "OwO.json").read_text(encoding="utf-8"))
    cap_data = json.loads(cap_manifest.read_text(encoding="utf-8"))

    unmapped = audit_dictionary(owo, cap_data)
    if unmapped:
        print(f"ERROR: {len(unmapped)} unmapped labels: {unmapped[:30]}")
        return 2
    print(f"Dictionary verified cleanly: 0 unmapped labels! (46 TikTok + {len(ZH_MAP)} map + 75 Capoo)")
    if args.check_dict_only:
        return 0

    out_dir: Path = args.out
    if args.force and out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Plan all packs and conversion tasks cleanly
    # item: (pack_name, index, src_path, tags, mode, max_dim, en_hint)
    tasks: list[tuple[str, int, Path, list[str], str, int]] = []
    hnly = json.loads(hnly_path.read_text(encoding="utf-8"))
    hnly_en = {
        x["uri"]: (x.get("display_name_lang") or {}).get("en", "").strip("[] ")
        for x in hnly.get("stickers", [])
    }

    # Helper to resolve src & animated status from OwO entry
    def owo_items(owo_key: str) -> list[tuple[Path, str]]:
        res = []
        for it in owo[owo_key]["container"]:
            m = re.search(r"Augenstern-O/Stickers/([^\"']+)", it["icon"])
            if m:
                res.append((aug_dir / Path(m.group(1)), it["text"].strip()))
        return res

    # 1. Douyin 437 -> 8 Vietnamese thematic packs
    douyin_groups: dict[str, list[tuple[Path, str, list[str]]]] = {v: [] for v in DOUYIN_CATEGORIES.values()}
    for src, lbl in owo_items("抖音"):
        cat_code, tags = resolve_zh_entry(lbl)  # verified non-None above
        en = hnly_en.get(src.name, "")
        merged = clean_tags(tags + ([en.lower()] if en and not CJK_RE.search(en) else []))
        douyin_groups[DOUYIN_CATEGORIES[cat_code]].append((src, lbl, merged))
    for p_name, entries in douyin_groups.items():
        for idx, (src, lbl, tags) in enumerate(entries, 1):
            tasks.append((p_name, idx, src, tags, "static_png", 256))

    # 2. RedNote 61 -> Animated GIFs
    for idx, (src, lbl) in enumerate(owo_items("小红书"), 1):
        _, tags = resolve_zh_entry(lbl)
        tasks.append(("TikTok RedNote Động (GIF)", idx, src, clean_tags(tags + ["rednote", "tiểu hồng thư"]), "auto", 220))

    # 3. BiliBili TV -> 44 GIFs + 6 PNGs
    for idx, (src, lbl) in enumerate(owo_items("哔哩哔哩-TV小电视"), 1):
        _, tags = resolve_zh_entry(lbl)
        tasks.append(("TikTok BiliBili TV Động (GIF)", idx, src, tags, "auto", 220))

    # 4. QQ-QQ黄脸 (104) split evenly into 1A (52) & 1B (52)
    qq1 = owo_items("QQ-QQ黄脸")
    mid1 = len(qq1) // 2
    for pack_sub, chunk in [("TikTok QQ Biểu Cảm Động 1A (GIF)", qq1[:mid1]), ("TikTok QQ Biểu Cảm Động 1B (GIF)", qq1[mid1:])]:
        for idx, (src, lbl) in enumerate(chunk, 1):
            _, tags = resolve_zh_entry(lbl)
            tasks.append((pack_sub, idx, src, tags, "auto", 180))

    # 5. QQ-小黄脸表情 (145) split cleanly into 2A (72) & 2B (73)
    qq2 = owo_items("QQ-小黄脸表情")
    mid2 = len(qq2) // 2
    for pack_sub, chunk in [("TikTok QQ Biểu Cảm Động 2A (GIF)", qq2[:mid2]), ("TikTok QQ Biểu Cảm Động 2B (GIF)", qq2[mid2:])]:
        for idx, (src, lbl) in enumerate(chunk, 1):
            _, tags = resolve_zh_entry(lbl)
            tasks.append((pack_sub, idx, src, tags, "auto", 180))

    # 6. QQ Thú Cưng Động (40 GIF)
    pet_items = owo_items("QQ-汪汪") + owo_items("QQ-喜花妮") + owo_items("QQ-企鹅") + owo_items("QQ-噗噗星人")
    for idx, (src, lbl) in enumerate(pet_items, 1):
        _, tags = resolve_zh_entry(lbl)
        tasks.append(("TikTok Thú Cưng Động (GIF)", idx, src, tags, "auto", 180))

    # 7. Capoo 3 packs x 25 GIFs
    for bname, lst in cap_data.items():
        for idx, rec in enumerate(lst, 1):
            tasks.append((bname, idx, Path(rec["cached_path"]), resolve_capoo_tags(rec), "gif_copy", 220))

    # Remove stale packs from out_dir that aren't in the active set
    active_packs = {"TikTok Emoji Ẩn (46)"} | {t[0] for t in tasks}
    for existing in list(out_dir.iterdir()):
        if existing.is_dir() and existing.name not in active_packs:
            shutil.rmtree(existing)

    # Render TikTok 46 Secret Emojis
    print("Rendering 46 TikTok Secret Emojis via headless browser...", flush=True)
    browser = find_browser()
    tt_out_dir = out_dir / "TikTok Emoji Ẩn (46)"
    tt_svgs = sorted((tt_dir / "materials").glob("*.svg"), key=lambda p: p.stem.lower())
    tt_written = render_tiktok_46_svgs(tt_svgs, tt_out_dir, browser)
    tt_tags_doc: dict[str, object] = {"_mode": "replace"}
    for fname, stem in tt_written:
        tt_tags_doc[fname] = clean_tags(TIKTOK_46_TAGS[stem])
    write_atomic(tt_out_dir / "tags.json", json.dumps(tt_tags_doc, ensure_ascii=False, indent=2).encode("utf-8"))

    # Execute conversion workers
    print(f"Processing {len(tasks)} TikTok/Douyin/RedNote/QQ/Capoo stickers & GIFs with {args.workers} workers...", flush=True)
    tags_by_pack: dict[str, dict[str, object]] = {p: {"_mode": "replace"} for p in active_packs if p != "TikTok Emoji Ẩn (46)"}
    lock = threading.Lock()
    done = 0
    gif_cnt = 0
    png_cnt = 46

    def process_one(task: tuple[str, int, Path, list[str], str, int]) -> tuple[str, int, str, str, list[str]]:
        p_name, idx, src, tags, mode, max_dim = task
        p_dir = out_dir / p_name
        first_vi = next((t for t in tags if any(ch.isalnum() for ch in t)), f"s{idx:02d}")
        slug = ascii_slug(first_vi, ascii_slug(src.stem, f"s{idx:02d}"))
        stem = f"{idx:03d}_{slug}"
        if mode == "gif_copy":
            fname = f"{stem}.gif"
            dst = p_dir / fname
            if args.force or not dst.is_file() or dst.stat().st_size == 0:
                copy_clean_gif(src, dst, max_dim=max_dim)
            return p_name, idx, fname, "gif", tags

        if mode == "static_png":
            fname = f"{stem}.png"
            dst = p_dir / fname
            if args.force or not dst.is_file() or dst.stat().st_size == 0:
                save_static_png(src, dst, max_dim=max_dim)
            return p_name, idx, fname, "png", tags

        # auto: check actual image format & n_frames
        with Image.open(src) as im:
            nf = getattr(im, "n_frames", 1)
            fmt = im.format
        if nf >= 2:
            fname = f"{stem}.gif"
            dst = p_dir / fname
            if args.force or not dst.is_file() or dst.stat().st_size == 0:
                if fmt == "GIF":
                    copy_clean_gif(src, dst, max_dim=max_dim)
                else:
                    convert_apng_to_gif(src, dst, max_dim=max_dim)
            return p_name, idx, fname, "gif", tags

        fname = f"{stem}.png"
        dst = p_dir / fname
        if args.force or not dst.is_file() or dst.stat().st_size == 0:
            save_static_png(src, dst, max_dim=max_dim)
        return p_name, idx, fname, "png", tags

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(process_one, t) for t in tasks]
        for fut in as_completed(futs):
            p_name, idx, fname, kind, tags = fut.result()
            with lock:
                done += 1
                if kind == "gif":
                    gif_cnt += 1
                else:
                    png_cnt += 1
                tags_by_pack[p_name][fname] = tags
                if done % 150 == 0 or done == len(tasks):
                    print(f"Progress: {done}/{len(tasks)} ({gif_cnt} GIFs, {png_cnt} PNGs) in {time.time()-t0:.1f}s", flush=True)

    # Sort keys & clean up stale files in each pack dir before writing tags.json & ZIPs
    for p_name, tag_map in tags_by_pack.items():
        p_dir = out_dir / p_name
        expected = {k for k in tag_map if k != "_mode"}
        for fp in list(p_dir.iterdir()):
            if fp.is_file() and fp.suffix.lower() in (".png", ".gif", ".webp") and fp.name not in expected:
                fp.unlink()
        ordered: dict[str, object] = {"_mode": "replace"}
        for k in sorted(expected):
            ordered[k] = tag_map[k]
        write_atomic(p_dir / "tags.json", json.dumps(ordered, ensure_ascii=False, indent=2).encode("utf-8"))

    (full_cnt, full_bytes), (tags_cnt, tags_bytes) = build_zips(out_dir, args.zip, args.tags_zip)
    print(f"Built {args.zip}: {full_cnt} entries ({gif_cnt} GIF + {png_cnt} PNG + {tags_cnt} tags.json), {full_bytes/1048576:.2f} MiB")
    print(f"Built {args.tags_zip}: {tags_cnt} tags.json files, {tags_bytes/1024:.1f} KiB in {time.time()-t0:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
