"""Full-coverage, high-precision multimodal per-sticker tagger (SigLIP 2 + Targeted RapidOCR + Pack Fallback).

Pipeline:
  1. Compute (or load cached) L2-normalized SigLIP 2 image embeddings for all stickers.
  2. Identify text-bearing stickers (known Vietnamese text packs + SigLIP 2 text detector)
     and run RapidOCR (cached) to extract exact captions and mapped chat intents.
  3. Score 35 pure-English visual classes (Set A) + 20 uniform caption classes (Set B)
     directly on cached embeddings (< 1s once cached).
  4. Apply calibrated 3-tier assignment + clean character/pack-theme fallback so 100% of
     stickers receive meaningful, non-contradictory tags without polluting core intents.

Outputs per-pack ``tags.json``, fast differential patch ``Zalo-Sticker-Tags.zip``,
and complete ``Zalo-Sticker-Packs.zip``.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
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
import torch
from transformers import AutoModel, AutoProcessor

DEFAULT_MODEL = "google/siglip2-base-patch32-256"
DEFAULT_PACKS_DIR = Path(r"C:\Users\lightknight\Downloads\Zalo-Sticker-Packs")
DEFAULT_TAGS_ZIP = Path(r"C:\Users\lightknight\Downloads\Zalo-Sticker-Tags.zip")
DEFAULT_FULL_ZIP = Path(r"C:\Users\lightknight\Downloads\Zalo-Sticker-Packs.zip")
STICKER_EXTS = {".png", ".gif", ".webp"}

# Known Vietnamese / English text-heavy packs always included in OCR pass.
DEFAULT_OCR_PACKS = {
    "anh em zookiz",
    "anh tre say hi",
    "anh tỷ phú zagoo",
    "bà già kêu ca",
    "bư đón tết",
    "bư mặt ngáo",
    "cá văn phòng 1",
    "cá văn phòng 2",
    "chuyện chung cư cũ",
    "chung cư cũ",
    "chung cư cũ mùa dịch",
    "cò lõ đi làm ổnt mà",
    "cột sống zookiz",
    "daily text",
    "đậu đỏ tung tăng 1",
    "giận rồi nha",
    "happy birthday 2",
    "hi, bye & good night",
    "hư ngoan có đủ",
    "không cảm xúc",
    "life at vng",
    "mimi & neko couple",
    "ngày không vui",
    "nhạt",
    "nhây",
    "quỳnh aka",
    "quỳnh aka 2",
    "quỳnh aka bất bại",
    "quỳnh aka nghỉ lễ",
    "quỳnh aka và em",
    "quynh aka - stay at home",
    "thiệp zookiz",
    "thỏ cáu kỉnh",
    "thỏ cáu kỉnh 2",
    "thỏ hài nhạt",
    "usagyuuun hay ra dẻ",
    "việt nam vô địch",
    "vui ghê",
    "vui tết cùng lạt",
    "workaholic usagyuuun",
    "wow! bất ngờ quá",
    "yêu quá đi",
    "zapy công sở",
    "zapy dô tri",
    "zapy giáng sinh",
    "zapy mừng sinh nhật zalo",
    "zapy thanh âm tiếng việt",
    "zookiz cục súc",
    "zookiz đang yêu",
    "zookiz đi làm",
    "zookiz du xuân",
    "zookiz lớp zu, kiss",
    "zookiz quẩy xuyên hè",
    "zookiz zô tri",
}

INTENT_TAGS: dict[str, list[str]] = {
    "HELLO": ["xin chào", "chào", "hi", "hello", "👋"],
    "BYE": ["bye", "tạm biệt", "bai", "👋"],
    "THANKS": ["cảm ơn", "cám ơn", "thanks", "thank you", "🙏"],
    "SORRY": ["xin lỗi", "sorry", "năn nỉ", "🙇"],
    "OK": ["ok", "đồng ý", "được rồi", "duyệt", "chuẩn", "👍", "👌"],
    "NO": ["không", "no", "chê", "từ chối", "🙅"],
    "LAUGH": ["haha", "hihi", "cười", "vui quá", "😂", "🤣"],
    "HAPPY": ["vui", "hạnh phúc", "tươi", "vui vẻ", "😊", "😄"],
    "LOVE": ["yêu", "thương", "nhớ", "hôn", "love", "❤️", "😍", "😘"],
    "HUG": ["ôm", "thương", "vỗ về", "dỗ", "🤗", "🥰"],
    "SAD": ["buồn", "khóc", "tủi thân", "cô đơn", "😢", "😭", "🥺"],
    "ANGRY": ["giận", "cáu", "bực", "tức", "dỗi", "😡", "😤"],
    "SLEEP": ["ngủ ngon", "buồn ngủ", "đi ngủ", "good night", "😴", "🌙"],
    "FOOD": ["ăn cơm", "đói", "ngon", "mlem", "😋", "🍚"],
    "DRINK": ["cà phê", "trà sữa", "uống nước", "nhậu", "☕", "🧋", "🍻"],
    "WORK_OFFICE": ["đi làm", "công sở", "deadline", "bận", "ot", "💻"],
    "TIRED_LAZY": ["mệt", "lười", "oải", "chán", "đuối", "😫", "😩"],
    "CHEER": ["chúc mừng", "cố lên", "giỏi quá", "tuyệt vời", "🎉", "💪", "👏"],
    "BIRTHDAY": ["sinh nhật", "chúc mừng sinh nhật", "hpbd", "🎂", "🎉"],
    "SURPRISE": ["ủa", "ơ kìa", "trời ơi", "bất ngờ", "wow", "😱", "😮"],
    "MONEY": ["hết tiền", "phá sản", "lương", "tiền", "giàu", "💸", "💰"],
    "SHY": ["ngại", "xấu hổ", "ngượng", "😳", "🙈"],
    "THINKING": ["suy nghĩ", "hỏi chấm", "thắc mắc", "🤔", "❓"],
    "SCARED": ["sợ quá", "run", "hoảng", "😨"],
    "TET": ["tết", "chúc mừng năm mới", "lì xì", "🧧"],
    "XMAS": ["giáng sinh", "noel", "christmas", "🎄", "🎅"],
    "COOL": ["ngầu", "chất", "đỉnh", "😎", "🔥"],
    "TEASE": ["trêu", "lêu lêu", "cà khịa", "nháy mắt", "😜", "😏"],
    "FIGHT": ["đánh", "tát", "đấm", "quánh", "👊", "💢"],
    "DANCE_PARTY": ["quẩy", "nhảy", "hát", "nghe nhạc", "💃", "🎵"],
    "PHONE_GAME": ["nhắn tin", "chơi game", "điện thoại", "online", "📱", "🎮"],
    "TRAVEL_OUT": ["đi chơi", "du lịch", "chạy", "đi thôi", "✈️", "🛵"],
    "FLOWER_GIFT": ["tặng hoa", "quà", "tặng quà", "💐", "🎁"],
    "SICK_WEATHER": ["ốm", "bệnh", "nóng", "lạnh", "🤒", "🥵", "🥶"],
    "CUTE_POSE": ["dễ thương", "cute", "xinh", "ngoan", "✨", "🥰"],
    "WAIT": ["chờ", "đợi", "chờ chút", "⏳"],
}

# Set A: 35 pure-English visually grounded prompts (identical prefix, ZERO Vietnamese tokens).
VISUAL_PROMPTS: dict[str, list[str]] = {
    "LOVE": [
        "cute cartoon sticker with floating red hearts kissing romantically in love",
        "cute cartoon sticker holding a big red heart with heart eyes",
    ],
    "HUG": [
        "cute cartoon sticker two characters hugging tightly cuddling affectionately",
        "cute cartoon sticker patting head comforting warm embrace",
    ],
    "SAD": [
        "cute cartoon sticker crying loudly with big tears falling sadly",
        "cute cartoon sticker depressed weeping sobbing gloomy",
    ],
    "ANGRY": [
        "cute cartoon sticker angry furious frowning red face puffing steam",
        "cute cartoon sticker stomping mad yelling rage irritated",
    ],
    "LAUGH": [
        "cute cartoon sticker laughing loudly wide open mouth rolling on floor tears of joy",
        "cute cartoon sticker giggling laughing hysterically funny",
    ],
    "HAPPY": [
        "cute cartoon sticker smiling brightly cheerful joyful happy face",
        "cute cartoon sticker beaming happy hopping excitedly sparkles",
    ],
    "HELLO": [
        "cute cartoon sticker waving hand hello friendly greeting peeking out",
        "cute cartoon sticker raising hand welcoming greeting cheerfully",
    ],
    "BYE": [
        "cute cartoon sticker waving goodbye walking away leaving with bag",
        "cute cartoon sticker turning back walking off farewell",
    ],
    "THANKS": [
        "cute cartoon sticker bowing deeply with folded palms praying gratefully",
        "cute cartoon sticker hands together bowing respectfully thank you",
    ],
    "SORRY": [
        "cute cartoon sticker kneeling on ground begging forgiveness apologetic",
        "cute cartoon sticker sweating nervous bowing head apologizing",
    ],
    "OK": [
        "cute cartoon sticker giving big thumbs up approval sign",
        "cute cartoon sticker making okay hand gesture nodding yes",
    ],
    "NO": [
        "cute cartoon sticker crossing arms in big X refusing saying no",
        "cute cartoon sticker waving hand away rejecting turning down",
    ],
    "SLEEP": [
        "cute cartoon sticker sleeping in bed with blanket pillow moon zzz",
        "cute cartoon sticker yawning sleepy drowsy half closed eyes nightcap",
    ],
    "FOOD": [
        "cute cartoon sticker holding rice bowl chopsticks eating noodles food",
        "cute cartoon sticker munching burger pizza snacks yummy hungry drooling",
    ],
    "DRINK": [
        "cute cartoon sticker holding coffee cup mug or bubble tea boba straw",
        "cute cartoon sticker holding beer glass clinking drinks cheering",
    ],
    "WORK_OFFICE": [
        "cute cartoon sticker typing on laptop computer at office desk",
        "cute cartoon sticker holding papers clipboard busy working at desk",
    ],
    "TIRED_LAZY": [
        "cute cartoon sticker exhausted slumped melted flat lying lazily on floor",
        "cute cartoon sticker dizzy drained out of energy tired",
    ],
    "CHEER": [
        "cute cartoon sticker cheering pumping fist holding trophy confetti clapping",
        "cute cartoon sticker flexing muscles encouraging fighting spirit",
    ],
    "BIRTHDAY": [
        "cute cartoon sticker with birthday cake lit candles party hat celebration",
    ],
    "MONEY": [
        "cute cartoon sticker holding cash banknotes gold coins rich",
        "cute cartoon sticker holding empty wallet broke crying over money",
    ],
    "SURPRISE": [
        "cute cartoon sticker shocked wide eyes jaw dropped gasping surprised",
        "cute cartoon sticker startled exclamation mark amazed",
    ],
    "THINKING": [
        "cute cartoon sticker with question mark hand on chin thinking confused",
        "cute cartoon sticker puzzled scratching head wondering",
    ],
    "SHY": [
        "cute cartoon sticker blushing rosy cheeks covering face shy embarrassed",
    ],
    "SCARED": [
        "cute cartoon sticker terrified shivering trembling hiding in fear ghost",
    ],
    "COOL": [
        "cute cartoon sticker wearing dark sunglasses cool boss swagger pose",
    ],
    "TEASE": [
        "cute cartoon sticker sticking tongue out playfully teasing winking",
        "cute cartoon sticker smug mischievous grin poking cheekily",
    ],
    "FIGHT": [
        "cute cartoon sticker punching slapping kicking hitting fighting action",
        "cute cartoon sticker flipping table swinging broom hammer battle",
    ],
    "DANCE_PARTY": [
        "cute cartoon sticker dancing singing with microphone musical notes",
        "cute cartoon sticker wearing headphones vibing disco party dancing",
    ],
    "PHONE_GAME": [
        "cute cartoon sticker holding smartphone texting looking at phone screen",
        "cute cartoon sticker holding video game controller playing gaming",
    ],
    "TRAVEL_OUT": [
        "cute cartoon sticker riding scooter driving car running fast outdoors",
        "cute cartoon sticker holding luggage umbrella beach vacation swimming",
    ],
    "FLOWER_GIFT": [
        "cute cartoon sticker holding rose flower bouquet offering flowers",
        "cute cartoon sticker holding wrapped gift present box ribbon",
    ],
    "SICK_WEATHER": [
        "cute cartoon sticker sick with thermometer ice pack face mask sneezing",
        "cute cartoon sticker sweating hot sun fan or shivering cold snow",
    ],
    "TET": [
        "cute cartoon sticker holding lucky red envelope lunar new year blossom",
        "cute cartoon sticker traditional asian new year lantern firecracker",
    ],
    "XMAS": [
        "cute cartoon sticker wearing red santa hat christmas tree snow reindeer",
    ],
    "CUTE_POSE": [
        "cute cartoon sticker adorable chibi character posing sweetly with stars",
        "cute cartoon sticker cute animal sitting innocently sparkling eyes",
    ],
    "NEUTRAL_VIS": [
        "cute cartoon sticker standing still plain blank expression",
        "cute cartoon sticker showing colorful bold word art lettering only",
    ],
}

# Set B: Strictly uniform short caption prompts.
CAPTION_PROMPTS: dict[str, list[str]] = {
    "HELLO": ['text "hello"', 'text "hi"', 'text "xin chào"', 'text "chào bà con"', 'text "hế lô"'],
    "BYE": ['text "bye bye"', 'text "bye"', 'text "bái bai"', 'text "tạm biệt"'],
    "THANKS": ['text "thank you"', 'text "thanks"', 'text "cảm ơn"', 'text "cảm ơn nha"'],
    "SORRY": ['text "sorry"', 'text "xin lỗi"'],
    "OK": ['text "ok"', 'text "oke"', 'text "ok!"', 'text "đồng ý"', 'text "đã xem"', 'text "yes"'],
    "NO": ['text "no"', 'text "không"', 'text "chê!"'],
    "LOVE": ['text "i love you"', 'text "love u"', 'text "love"', 'text "mãi iu"', 'text "chu~"'],
    "SAD": ['text "miss you"', 'text "buồn"', 'text "buồn chán"', 'text "huhu"'],
    "SLEEP": ['text "good night"', 'text "ngủ ngon"', 'text "zzz"'],
    "FOOD": ['text "ăn cơm chưa?"', 'text "đói quá"', 'text "mlem"', 'text "yummy"'],
    "DRINK": ['text "cà phê"', 'text "cà phê hok?"', 'text "coffee"', 'text "trà sữa"'],
    "WORK_OFFICE": ['text "đi làm"', 'text "deadline"', 'text "busy"'],
    "TIRED_LAZY": ['text "mệt quá"', 'text "mệt quá trời"', 'text "lười quá"'],
    "MONEY": ['text "hết tiền"', 'text "hông có tiền"', 'text "phá sản"'],
    "CHEER": ['text "cố lên"', 'text "chúc mừng"', 'text "fighting!"', 'text "yeahhh"', 'text "quá đỉnh!"', 'text "good job"'],
    "BIRTHDAY": ['text "happy birthday"', 'text "chúc mừng sinh nhật"'],
    "SURPRISE": ['text "wow"', 'text "omg"', 'text "ơ kìa!"', 'text "ủa"'],
    "WAIT": ['text "chờ chút"', 'text "waiting"', 'text "đợi xíu"'],
    "LAUGH": ['text "haha"', 'text "hihi"', 'text "hehe"', 'text "lol"'],
    "TET": ['text "chúc mừng năm mới"', 'text "tết"', 'text "lì xì"'],
    "XMAS": ['text "merry christmas"', 'text "giáng sinh"'],
    "NO_TEXT": ["blank cartoon picture with no text and no letters at all"],
}

TEXT_DETECTOR_PROMPTS = [
    "cartoon sticker containing visible text words speech bubble letters caption",
    "pure cartoon drawing with zero text no letters and no words",
]

# Expanded Vietnamese/English OCR lexicon.
OCR_LEXICON: list[tuple[list[str], list[str]]] = [
    (["xin chao", "chao ba con", "chao ban", "chao nhe", "chao cau", "chao", "he lo", "he lu", "lam quen", "say hi"], INTENT_TAGS["HELLO"]),
    (["hello", "hi hi", "hi there", "hey", "good morning", "chao buoi sang", "ta da"], INTENT_TAGS["HELLO"]),
    (["bye bye", "bai bai", "tam biet", "bye", "see you", "hen gap lai", "ve thoi"], INTENT_TAGS["BYE"]),
    (["cam on nhieu", "cam on nha", "cam on", "da ta", "tks"], INTENT_TAGS["THANKS"]),
    (["thank you", "thanks", "thank u"], INTENT_TAGS["THANKS"]),
    (["xin loi", "sorry", "minh sai", "tha loi"], INTENT_TAGS["SORRY"]),
    (["dong y lun", "dong y", "duoc roi", "chot don", "chot", "duyet", "chuan", "da hieu", "oke", "okie", "okela", "ok", "yes", "nice", "good", "like"], INTENT_TAGS["OK"]),
    (["da xem", "seen", "vay di", "biet roi"], ["ok", "đã xem", "biết rồi", "👍"]),
    (["hong be oi", "khong", "khong nha", "khong thich", "hem", "che", "no", "nope", "never", "bo tay", "thoi di"], INTENT_TAGS["NO"]),
    (["mai iu", "love u", "love you", "love", "yeu qua", "yeu", "thuong qua", "thuong", "hun cai", "kiss", "muah", "chu", "tim ne"], INTENT_TAGS["LOVE"]),
    (["om cai", "om", "hug"], INTENT_TAGS["HUG"]),
    (["buon chan", "buon qua", "buon", "miss you", "nho qua", "khoc", "huhuhu", "huhu", "hix", "xu ca na", "co don", "tui than"], INTENT_TAGS["SAD"]),
    (["gian roi", "gian", "cau kinh", "tuc qua", "doi", "cay cu", "cuc suc", "quau"], INTENT_TAGS["ANGRY"]),
    (["ngu ngon", "good night", "di ngu", "buon ngu", "ngu", "kho kho", "sleep"], INTENT_TAGS["SLEEP"]),
    (["an com chua", "an com", "chuc ngon mieng", "doi qua", "doi bung", "them an", "mlem", "ngon qua", "ngon", "an thoi", "yummy"], INTENT_TAGS["FOOD"]),
    (["ca phe hok", "ca phe", "tra sua", "coffee", "di nhau", "nhau di", "nhau khong", "uong nuoc", "cheers"], INTENT_TAGS["DRINK"]),
    (["di lam", "deadline", "cong so", "tang ca", "hop", "busy", "ban qua", "luong dau", "giup em voi", "cuu voi"], INTENT_TAGS["WORK_OFFICE"]),
    (["met qua troi", "met qua", "met moi", "luoi qua", "luoi", "chan qua", "chan", "oai qua", "duoi qua", "het pin"], INTENT_TAGS["TIRED_LAZY"]),
    (["co len", "chuc mung", "thang roi", "qua dinh", "qua gioi", "fighting", "yeahhh", "yeah", "may man nhe", "thich quaa", "choi luon", "gioi lam", "gioi qua", "tuyet voi", "xuat sac", "vo dich"], INTENT_TAGS["CHEER"]),
    (["happy birthday", "sinh nhat", "hpbd", "cmsn"], INTENT_TAGS["BIRTHDAY"]),
    (["happy", "vui ve"], INTENT_TAGS["HAPPY"]),
    (["o kia", "dau roi", "ua gi vay", "ua", "cai gi", "troi oi", "wow", "omg", "what", "that a", "thiet hong", "ao that"], INTENT_TAGS["SURPRISE"]),
    (["hong co tien", "het tien", "pha san roi", "pha san", "co tien", "giau", "luong ve", "rich", "money"], INTENT_TAGS["MONEY"]),
    (["ngai qua", "ngai", "xau ho", "nguong"], INTENT_TAGS["SHY"]),
    (["suy nghi", "khong hieu", "sao vay", "tai sao", "why", "huh"], INTENT_TAGS["THINKING"]),
    (["so qua", "ta giun", "run qua", "hoang"], INTENT_TAGS["SCARED"]),
    (["chuc mung nam moi", "nam moi", "tet", "li xi", "xuan", "phat tai", "an khang"], INTENT_TAGS["TET"]),
    (["giang sinh", "merry christmas", "noel", "xmas"], INTENT_TAGS["XMAS"]),
    (["ngau qua", "ngau", "chat", "cool", "dinh", "vip"], INTENT_TAGS["COOL"]),
    (["leu leu", "treu", "ca khia", "he he", "nhay mat", "troll"], INTENT_TAGS["TEASE"]),
    (["danh cho", "tat", "dam", "bonk", "slap", "quanh"], INTENT_TAGS["FIGHT"]),
    (["quay len", "quay", "nhay", "party", "chill", "vui ghe", "vui qua"], INTENT_TAGS["DANCE_PARTY"]),
    (["choi game", "online", "nhan tin", "rep tin nhan"], INTENT_TAGS["PHONE_GAME"]),
    (["di choi", "du lich", "di thoi", "dang toi", "len duong", "let go"], INTENT_TAGS["TRAVEL_OUT"]),
    (["tang hoa", "tang qua", "hoa ne"], INTENT_TAGS["FLOWER_GIFT"]),
    (["nong the", "nong qua", "lanh qua", "om roi", "benh"], INTENT_TAGS["SICK_WEATHER"]),
    (["haha", "ha ha", "hihi", "hehe", "cuoi", "lol", "mac cuoi"], INTENT_TAGS["LAUGH"]),
    (["cho chut", "doi xiu", "cho ti", "waiting", "wait"], INTENT_TAGS["WAIT"]),
    (["biet roi kho lam", "kho lam"], ["biết rồi", "khổ lắm", "😅"]),
    (["trom via", "trom viaa"], ["trộm vía", "🙏"]),
    (["de thuong", "cute", "xinh qua", "ngoan"], INTENT_TAGS["CUTE_POSE"]),
]

OCR_WATERMARK_BLOCKLIST = {"360mobi", "360mobl", "zma2018", "zalo", "zagoo", "line", "vng"}

# Pack-level clean species/character/theme cues for neutral remainder fallback (NO contradictory core emotion spam).
PACK_THEME_CUES: list[tuple[list[str], list[str]]] = [
    (["tết", "du xuân", "xuân"], ["tết", "lì xì", "chúc mừng năm mới", "🧧"]),
    (["giáng sinh", "xmas", "noel"], ["giáng sinh", "noel", "🎄"]),
    (["sinh nhật", "birthday"], ["sinh nhật", "chúc mừng", "🎂"]),
    (["đi làm", "văn phòng", "công sở", "workaholic", "vng"], ["đi làm", "công sở", "deadline", "💻"]),
    (["giận", "cáu", "cục súc", "nóng nảy"], ["giận", "cáu", "dỗi", "😤"]),
    (["ngày không vui"], ["buồn", "chán", "😢"]),
    (["vui ghê", "vui vẻ", "vui nhộn", "happy"], ["vui", "haha", "😊"]),
    (["yêu quá", "đang yêu", "couple", "kiss"], ["yêu", "thương", "❤️"]),
    (["bất ngờ", "wow"], ["ủa", "bất ngờ", "😮"]),
    (["tỷ phú", "rich"], ["tiền", "giàu", "lương", "💰"]),
    (["mùa dịch", "stay at home"], ["ở nhà", "mệt", "😷"]),
    (["nghỉ lễ", "holiday", "summertime", "quẩy xuyên hè"], ["đi chơi", "nghỉ lễ", "quẩy", "🏖️"]),
    (["bóng đá", "vô địch"], ["bóng đá", "cố lên", "vô địch", "⚽"]),
    (["music", "nhạc"], ["nghe nhạc", "quẩy", "🎵"]),
    (["thỏ", "rabbit", "usagi", "usagyuuun", "bunnie"], ["thỏ", "dễ thương", "🐰"]),
    (["mèo", "cat", "neko", "méo", "zameo", "meo"], ["mèo", "dễ thương", "🐱"]),
    (["chó", "cún", "puppy", "cậu vàng", "terrier", "scottie", "buppy"], ["chó", "cún", "dễ thương", "🐶"]),
    (["gấu", "bear", "cubs", "tonton"], ["gấu", "dễ thương", "🐻"]),
    (["gà", "chim", "piyo", "peep", "eagle", "cò"], ["gà", "chim", "dễ thương", "🐥"]),
    (["vịt", "ogu"], ["vịt", "dễ thương", "🦆"]),
    (["rồng", "draco", "pikalong"], ["rồng", "dễ thương", "🐉"]),
    (["hổ", "tiger"], ["hổ", "dễ thương", "🐯"]),
    (["sói", "wolf"], ["sói", "ngầu", "🐺"]),
    (["cá", "mặp"], ["cá", "dễ thương", "🐟"]),
    (["hải cẩu"], ["hải cẩu", "dễ thương", "🦭"]),
    (["ếch", "frog"], ["ếch", "vui", "🐸"]),
    (["heo", "ủn ủn"], ["heo", "dễ thương", "🐷"]),
    (["rau củ", "dứa", "đậu đỏ", "siukay", "pepero"], ["ăn", "đói", "ngon", "😋"]),
    (["ngáo", "vô tri", "zô tri", "dô tri", "ngố", "lú lẫn", "tăng động", "cà tưng", "nhí nhố", "tinh quái", "nhây", "xàm"], ["vô tri", "ngáo", "haha", "🤪"]),
    (["nhạt", "không cảm xúc"], ["nhạt", "chán", "😐"]),
    (["phật giáo"], ["bình an", "cảm ơn", "🙏"]),
]

GENERIC_PACK_WORDS = {"1", "2", "3", "4", "5", "6", "01", "02", "pack", "sticker", "zalo", "daily", "text", "friends"}

_OCR_ENGINE: RapidOCR | None = None


def fold_text(text: str) -> str:
    nfc = unicodedata.normalize("NFC", text).lower().strip()
    nfd = unicodedata.normalize("NFD", nfc)
    stripped = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    folded = stripped.replace("đ", "d")
    folded = re.sub(r"[^a-z0-9\s]", " ", folded)
    return re.sub(r"\s+", " ", folded).strip()


def clean_literal_ocr_phrase(raw: str) -> str | None:
    """Keep clean short Vietnamese/English phrases directly read by OCR."""
    text = unicodedata.normalize("NFC", raw).strip()
    text = re.sub(r"\s+", " ", text)
    text = text.strip(".,!?;:\"'~-_()[]{}*/\\|<>•·")
    if len(text) < 2 or len(text) > 22:
        return None
    letters = sum(1 for ch in text if ch.isalpha())
    if letters < 2 or letters / max(1, len(text.replace(" ", ""))) < 0.78:
        return None
    # Skip weird OCR gibberish like single repeated char or all-digit/symbol junk
    folded = fold_text(text)
    if len(folded) < 2 or len(folded.split()) > 5 or folded in OCR_WATERMARK_BLOCKLIST:
        return None
    if re.search(r"[0-9]{3,}", folded):
        return None
    return text.lower()


def match_ocr_lines(raw_entries: list[list]) -> list[str]:
    """Match OCR lines (each [text, score]) against lexicon + clean high-conf literal phrases."""
    raw_lines = [item[0] for item in raw_entries if float(item[1]) >= 0.60]
    joined = fold_text(" ".join(raw_lines))
    candidates = [fold_text(line) for line in raw_lines]
    if joined:
        candidates.append(joined)
    candidates = [c for c in candidates if len(c) >= 2]

    tags: list[str] = []
    seen: set[str] = set()

    def add_tag(val: str) -> None:
        key = fold_text(val) or val
        if key not in seen:
            seen.add(key)
            tags.append(val)

    for patterns, emitted in OCR_LEXICON:
        matched = False
        for pat in patterns:
            pat_re = re.compile(rf"(?:^|\s){re.escape(pat)}(?:$|\s)")
            if any(pat_re.search(c) for c in candidates):
                matched = True
                break
            if len(pat) >= 6:
                for cand in candidates:
                    if abs(len(cand) - len(pat)) <= 2 and SequenceMatcher(None, cand, pat).ratio() >= 0.90:
                        matched = True
                        break
                if matched:
                    break
        if matched:
            for item in emitted:
                add_tag(item)

    # Also capture clean high-confidence literal phrase if OCR was very confident (>= 0.84)
    for text, score in raw_entries:
        if float(score) >= 0.84:
            lit = clean_literal_ocr_phrase(text)
            if lit:
                add_tag(lit)
    if len(raw_entries) >= 2 and all(float(s) >= 0.84 for _, s in raw_entries[:2]):
        lit_join = clean_literal_ocr_phrase(" ".join(t for t, _ in raw_entries[:2]))
        if lit_join:
            add_tag(lit_join)

    return tags[:10]


def pack_fallback_tags(pack_name: str) -> list[str]:
    norm = unicodedata.normalize("NFC", pack_name).lower().strip()
    folded = fold_text(norm)
    tags: list[str] = []
    seen: set[str] = set()

    def add_tag(val: str) -> None:
        k = fold_text(val) or val
        if k and k not in seen:
            seen.add(k)
            tags.append(val)

    # Clean full pack name without trailing index
    cleaned_name = re.sub(r"\s+\d+$", "", norm).strip()
    if len(cleaned_name) >= 2 and cleaned_name not in GENERIC_PACK_WORDS:
        add_tag(cleaned_name)
    for seg in re.split(r"[\-&,/!]+", cleaned_name):
        s = seg.strip()
        if len(s) >= 3 and s not in GENERIC_PACK_WORDS and sum(ch.isalpha() for ch in s) >= 3:
            add_tag(s)

    for cues, emitted in PACK_THEME_CUES:
        for cue in cues:
            cf = fold_text(cue)
            if (cue in norm) or (cf and re.search(rf"(?:^|\s){re.escape(cf)}(?:$|\s)", folded)):
                for t in emitted:
                    add_tag(t)
                break

    if len(tags) < 2:
        for t in ("dễ thương", "cute", "✨"):
            add_tag(t)
    return tags[:8]


def load_representative_rgb(path: Path) -> Image.Image:
    """Pick the sharpest mid/late frame composited onto a white background."""
    with Image.open(path) as im:
        n_frames = getattr(im, "n_frames", 1)
        if n_frames <= 1:
            rgba = im.convert("RGBA")
            bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            return Image.alpha_composite(bg, rgba).convert("RGB")

        indices = sorted({min(n_frames - 1, max(0, p)) for p in (n_frames // 2, (3 * n_frames) // 4, n_frames - 1)})
        best_img: Image.Image | None = None
        best_score = -1.0
        for fi in indices:
            im.seek(fi)
            rgba = im.convert("RGBA")
            alpha = np.asarray(rgba.getchannel("A"), dtype=np.float32)
            opaque = float((alpha > 32).sum())
            bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
            comp = Image.alpha_composite(bg, rgba).convert("RGB")
            arr = np.asarray(comp, dtype=np.float32)
            edge = float(np.abs(np.diff(arr, axis=1)).mean() + np.abs(np.diff(arr, axis=0)).mean())
            score = opaque * 0.01 + edge * 10.0
            if best_img is None or score > best_score:
                best_score = score
                best_img = comp
        assert best_img is not None
        return best_img


def _init_ocr_worker() -> None:
    global _OCR_ENGINE
    _OCR_ENGINE = RapidOCR(use_cls=False, intra_op_num_threads=1, inter_op_num_threads=1)


def _scan_ocr_sticker(args_tuple: tuple[str, str]) -> tuple[str, list[list]]:
    rel_key, path_str = args_tuple
    assert _OCR_ENGINE is not None
    path = Path(path_str)
    entries: list[list] = []
    seen: set[str] = set()
    try:
        comp = load_representative_rgb(path)
        if comp.width < 260:
            comp = comp.resize((comp.width * 2, comp.height * 2), Image.Resampling.BICUBIC)
        res, _ = _OCR_ENGINE(np.array(comp), use_cls=False)
        if res:
            for _, text, score in res:
                sc = float(score)
                if sc >= 0.58:
                    cleaned = text.strip()
                    fk = fold_text(cleaned)
                    if fk and fk not in seen:
                        seen.add(fk)
                        entries.append([cleaned, round(sc, 4)])
    except Exception:
        return rel_key, []
    return rel_key, entries


def collect_stickers(packs_dir: Path, pack_filter: list[str] | None) -> list[tuple[Path, str, str]]:
    allowed = {name.strip().lower() for name in pack_filter} if pack_filter else None
    items: list[tuple[Path, str, str]] = []
    for pack_dir in sorted((d for d in packs_dir.iterdir() if d.is_dir()), key=lambda d: d.name.lower()):
        if allowed is not None and pack_dir.name.lower() not in allowed:
            continue
        for file_path in sorted(pack_dir.iterdir(), key=lambda f: f.name.lower()):
            if file_path.is_file() and file_path.suffix.lower() in STICKER_EXTS:
                rel_key = f"{pack_dir.name}/{file_path.name}"
                items.append((file_path, pack_dir.name, rel_key))
    return items


def _encode_prompt_groups(
    processor: AutoProcessor,
    model: AutoModel,
    prompt_dict: dict[str, list[str]],
) -> tuple[list[str], np.ndarray, np.ndarray]:
    names = list(prompt_dict.keys())
    texts: list[str] = []
    gids: list[int] = []
    for gi, n in enumerate(names):
        for p in prompt_dict[n]:
            texts.append(p)
            gids.append(gi)
    with torch.no_grad():
        ti = processor(text=texts, padding="max_length", max_length=64, truncation=True, return_tensors="pt")
        to = model.get_text_features(**ti)
        tf = to.pooler_output if hasattr(to, "pooler_output") else to
        tf = tf / tf.norm(dim=-1, keepdim=True)
    return names, tf.cpu().numpy().astype(np.float32), np.array(gids)


def _encode_texts(processor: AutoProcessor, model: AutoModel, texts: list[str]) -> np.ndarray:
    with torch.no_grad():
        ti = processor(text=texts, padding="max_length", max_length=64, truncation=True, return_tensors="pt")
        to = model.get_text_features(**ti)
        tf = to.pooler_output if hasattr(to, "pooler_output") else to
        tf = tf / tf.norm(dim=-1, keepdim=True)
    return tf.cpu().numpy().astype(np.float32)


def _agg_max(logits: np.ndarray, g_arr: np.ndarray, n_g: int) -> np.ndarray:
    out = np.zeros((logits.shape[0], n_g), dtype=np.float32)
    for g in range(n_g):
        out[:, g] = logits[:, g_arr == g].max(axis=1)
    return out


def compute_or_load_embeddings(
    items: list[tuple[Path, str, str]],
    model: AutoModel,
    processor: AutoProcessor,
    cache_path: Path | None,
    batch_size: int,
) -> tuple[np.ndarray, float, float]:
    keys = [rel_key for _, _, rel_key in items]
    if cache_path is not None and cache_path.is_file():
        data = np.load(cache_path, allow_pickle=False)
        cached_keys = data["keys"].tolist()
        if cached_keys == keys:
            feats = data["feats"].astype(np.float32)
            scale = float(data["scale"])
            bias = float(data["bias"])
            print(f"Loaded cached SigLIP2 embeddings: {feats.shape} from {cache_path}", flush=True)
            return feats, scale, bias

    scale = model.logit_scale.exp().item()
    bias = model.logit_bias.item() if hasattr(model, "logit_bias") and model.logit_bias is not None else 0.0
    n = len(items)
    all_feats: list[np.ndarray] = []
    started = time.time()

    with ThreadPoolExecutor(max_workers=4) as loader, torch.no_grad():
        # Prefetch next batch while forward pass runs
        def load_batch(batch_items: list[tuple[Path, str, str]]) -> list[Image.Image]:
            return list(loader.map(lambda it: load_representative_rgb(it[0]), batch_items))

        batches = [items[i : i + batch_size] for i in range(0, n, batch_size)]
        next_fut = loader.submit(load_batch, batches[0]) if batches else None
        for bi, batch in enumerate(batches):
            assert next_fut is not None
            images = next_fut.result()
            if bi + 1 < len(batches):
                next_fut = loader.submit(load_batch, batches[bi + 1])
            img_inputs = processor(images=images, return_tensors="pt")
            img_out = model.get_image_features(**img_inputs)
            img_feats = img_out.pooler_output if hasattr(img_out, "pooler_output") else img_out
            img_feats = img_feats / img_feats.norm(dim=-1, keepdim=True)
            all_feats.append(img_feats.cpu().numpy().astype(np.float16))

            done = min(n, (bi + 1) * batch_size)
            if (bi + 1) % 8 == 0 or done == n:
                dt = max(0.01, time.time() - started)
                rate = done / dt
                print(
                    f"SigLIP2 embed: {done}/{n} ({rate:.1f} img/s, eta={(n - done) / rate:.0f}s)",
                    flush=True,
                )

    feats16 = np.concatenate(all_feats, axis=0) if all_feats else np.zeros((0, 768), dtype=np.float16)
    if cache_path is not None:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            cache_path,
            keys=np.array(keys),
            feats=feats16,
            scale=np.float32(scale),
            bias=np.float32(bias),
        )
        print(f"Saved SigLIP2 embeddings cache -> {cache_path}", flush=True)
    return feats16.astype(np.float32), scale, bias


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


def main() -> int:
    parser = argparse.ArgumentParser(description="Full-coverage multimodal sticker tagger (SigLIP2 + RapidOCR + Pack Fallback).")
    parser.add_argument("--dir", type=Path, default=DEFAULT_PACKS_DIR)
    parser.add_argument("--model", type=str, default=DEFAULT_MODEL)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--threads", type=int, default=6)
    parser.add_argument("--packs", nargs="*", default=None)
    parser.add_argument("--cache-emb", type=Path, default=None)
    parser.add_argument("--cache-ocr", type=Path, default=None)
    parser.add_argument("--ocr-top-k", type=int, default=1400, help="Max text-likely stickers to scan with RapidOCR.")
    parser.add_argument("--no-ocr", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--tags-zip", type=Path, default=DEFAULT_TAGS_ZIP)
    parser.add_argument("--full-zip", type=Path, default=DEFAULT_FULL_ZIP)
    args = parser.parse_args()

    if not args.dir.is_dir():
        raise SystemExit(f"Directory not found: {args.dir}")

    items = collect_stickers(args.dir, args.packs)
    torch.set_num_threads(max(1, args.threads))

    t_load = time.time()
    print(f"Loading {args.model}...", flush=True)
    processor = AutoProcessor.from_pretrained(args.model)
    model = AutoModel.from_pretrained(args.model)
    model.eval()
    print(f"Model loaded in {time.time() - t_load:.1f}s", flush=True)

    # Stage 1: Compute or load cached SigLIP 2 embeddings for all stickers
    img_feats, scale, bias = compute_or_load_embeddings(items, model, processor, args.cache_emb, args.batch_size)

    vis_names, vis_tf, vis_g = _encode_prompt_groups(processor, model, VISUAL_PROMPTS)
    cap_names, cap_tf, cap_g = _encode_prompt_groups(processor, model, CAPTION_PROMPTS)
    txt_tf = _encode_texts(processor, model, TEXT_DETECTOR_PROMPTS)

    vis_l = _agg_max((img_feats @ vis_tf.T) * scale + bias, vis_g, len(vis_names))
    cap_l = _agg_max((img_feats @ cap_tf.T) * scale + bias, cap_g, len(cap_names))
    txt_l = (img_feats @ txt_tf.T) * scale + bias
    vis_p = 1.0 / (1.0 + np.exp(-vis_l))
    cap_p = 1.0 / (1.0 + np.exp(-cap_l))

    vis_neu_idx = vis_names.index("NEUTRAL_VIS")
    cap_no_idx = cap_names.index("NO_TEXT")

    # Stage 2: Targeted RapidOCR across known text packs + SigLIP2 text-likely stickers (with JSON cache)
    ocr_cache: dict[str, list[list]] = {}
    if args.cache_ocr is not None and args.cache_ocr.is_file():
        ocr_cache = json.loads(args.cache_ocr.read_text(encoding="utf-8"))
        print(f"Loaded OCR cache: {len(ocr_cache)} entries from {args.cache_ocr}", flush=True)

    if not args.no_ocr:
        text_delta = txt_l[:, 0] - txt_l[:, 1]
        cap_best = cap_l[:, :cap_no_idx].max(axis=1) - cap_l[:, cap_no_idx]
        text_score = text_delta + 0.5 * cap_best
        top_text_indices = set(np.argsort(-text_score)[: args.ocr_top_k].tolist())

        to_scan: list[tuple[str, str]] = []
        for idx, (path, pack_name, rel_key) in enumerate(items):
            if rel_key in ocr_cache:
                continue
            if pack_name.strip().lower() in DEFAULT_OCR_PACKS or idx in top_text_indices:
                to_scan.append((rel_key, str(path)))

        if to_scan:
            t_ocr = time.time()
            print(f"Stage 2 (RapidOCR): Scanning {len(to_scan)} text-likely stickers ({args.threads} workers)...", flush=True)
            # Release PyTorch model memory before spawning OCR worker processes if needed; keep workers lightweight
            with ProcessPoolExecutor(max_workers=max(1, args.threads), initializer=_init_ocr_worker) as pool:
                done_ocr = 0
                for rel_key, entries in pool.map(_scan_ocr_sticker, to_scan, chunksize=8):
                    ocr_cache[rel_key] = entries
                    done_ocr += 1
                    if done_ocr % 250 == 0 or done_ocr == len(to_scan):
                        dt = max(0.01, time.time() - t_ocr)
                        print(f"  OCR progress: {done_ocr}/{len(to_scan)} ({done_ocr / dt:.1f} img/s)", flush=True)
            if args.cache_ocr is not None:
                args.cache_ocr.parent.mkdir(parents=True, exist_ok=True)
                args.cache_ocr.write_text(json.dumps(ocr_cache, ensure_ascii=False), encoding="utf-8")
                print(f"Saved OCR cache ({len(ocr_cache)} entries) -> {args.cache_ocr}", flush=True)

    # Stage 3: Per-class robust z-score debiasing + calibrated 4-tier assignment (100% meaningful coverage)
    vis_core = vis_l[:, :vis_neu_idx]
    if vis_core.shape[0] >= 20:
        med = np.median(vis_core, axis=0, keepdims=True)
        q75 = np.percentile(vis_core, 75, axis=0, keepdims=True)
        q25 = np.percentile(vis_core, 25, axis=0, keepdims=True)
        iqr_std = np.maximum((q75 - q25) / 1.349, 0.5)
        vis_z_mat = (vis_core - med) / iqr_std
    else:
        vis_z_mat = vis_core - np.median(vis_core, axis=1, keepdims=True)

    by_pack: dict[Path, dict[str, list[str]]] = {}
    stats = {"OCR": 0, "CAP": 0, "VIS_HIGH": 0, "VIS_MED": 0, "PACK_FALLBACK": 0}
    intent_counts: dict[str, int] = {}

    for i, (path, pack_name, rel_key) in enumerate(items):
        # Tier 1: Exact RapidOCR match
        ocr_entries = ocr_cache.get(rel_key)
        ocr_tags = match_ocr_lines(ocr_entries) if ocr_entries else []
        if ocr_tags:
            by_pack.setdefault(path.parent, {})[path.name] = ocr_tags
            stats["OCR"] += 1
            intent_counts["OCR"] = intent_counts.get("OCR", 0) + 1
            continue

        # Caption scores (Set B)
        cl_row = cap_l[i, :cap_no_idx]
        c_ord = np.argsort(-cl_row)
        c1, c2 = int(c_ord[0]), int(c_ord[1])
        c_p1 = float(cap_p[i, c1])
        c_z = float(cl_row[c1] - np.median(cl_row))
        c_margin = float(cl_row[c1] - cl_row[c2])

        # Debiased visual scores (Set A)
        z_row = vis_z_mat[i]
        v_ord = np.argsort(-z_row)
        v1, v2 = int(v_ord[0]), int(v_ord[1])
        z1, z2 = float(z_row[v1]), float(z_row[v2])
        raw1 = float(vis_core[i, v1])
        cand_vis = vis_names[v1]

        chosen_intent: str | None = None
        source = "PACK_FALLBACK"

        if c_p1 >= 0.12 and c_z >= 3.8 and c_margin >= 1.6:
            chosen_intent = cap_names[c1]
            source = "CAP"
        elif z1 >= 2.1 and (z1 - z2) >= 0.35 and raw1 > -9.5:
            chosen_intent = cand_vis
            source = "VIS_HIGH"
        elif z1 >= 1.25 and (z1 - z2) >= 0.15 and raw1 > -10.8 and (cand_vis != "THANKS" or z1 >= 2.0):
            chosen_intent = cand_vis
            source = "VIS_MED"

        if chosen_intent is not None:
            tags = list(INTENT_TAGS[chosen_intent])
            if source == "VIS_MED":
                p_tags = pack_fallback_tags(pack_name)
                seen = {fold_text(t) or t for t in tags}
                for pt in p_tags[:2]:
                    k = fold_text(pt) or pt
                    if k not in seen:
                        seen.add(k)
                        tags.append(pt)
            by_pack.setdefault(path.parent, {})[path.name] = tags[:10]
            stats[source] += 1
            intent_counts[chosen_intent] = intent_counts.get(chosen_intent, 0) + 1
        else:
            tags = pack_fallback_tags(pack_name)
            by_pack.setdefault(path.parent, {})[path.name] = tags
            stats["PACK_FALLBACK"] += 1
            intent_counts["PACK_FALLBACK"] = intent_counts.get("PACK_FALLBACK", 0) + 1

    total_tagged = sum(len(m) for m in by_pack.values())
    print(f"\nSummary: {total_tagged}/{len(items)} tagged ({100.0 * total_tagged / max(1, len(items)):.1f}%) | breakdown={stats}")
    print("Top intents:", sorted(intent_counts.items(), key=lambda kv: -kv[1])[:25], flush=True)

    if not args.dry_run:
        written = 0
        for pack_dir in sorted((d for d in args.dir.iterdir() if d.is_dir()), key=lambda d: d.name.lower()):
            tags_file = pack_dir / "tags.json"
            mapping = by_pack.get(pack_dir)
            if mapping:
                tags_file.write_text(json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8")
                written += 1
            elif tags_file.is_file():
                tags_file.unlink()
        print(f"Wrote tags.json for {written} packs.", flush=True)

        if args.tags_zip is not None:
            t_cnt, t_bytes = build_tags_zip(args.dir, args.tags_zip)
            print(f"Tags ZIP: {args.tags_zip} ({t_cnt} packs, {t_bytes / 1024:.1f} KiB)", flush=True)
        if args.full_zip is not None:
            f_cnt, f_bytes = build_full_zip(args.dir, args.full_zip)
            print(f"Full ZIP: {args.full_zip} ({f_cnt} files, {f_bytes / (1024 * 1024):.2f} MiB)", flush=True)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
