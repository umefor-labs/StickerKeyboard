from pathlib import Path
from PIL import Image, ImageSequence

PACKS_DIR = Path(r"E:\Drive\Project\Sticker Keyboard\app\src\main\assets\stickers\packs")
OUT_DIR = Path(r"E:\Drive\Project\Sticker Keyboard\promo-video\assets\stickers")
SPRITE_DIR = Path(r"E:\Drive\Project\Sticker Keyboard\promo-video\assets\sprites")
OUT_DIR.mkdir(parents=True, exist_ok=True)
SPRITE_DIR.mkdir(parents=True, exist_ok=True)

TARGETS = {
    # Hook (3)
    "mochi_xin_chao.png": "mochi_cat/xin_chao.gif",
    "capybara_chill.png": "capybara_chill/suong_chill.gif",
    "duck_cuoi.png": "chubby_duck/cuoi_lan.gif",
    # Proof 1: "iu anh nhìu lắm" (5)
    "mochi_om_tim.png": "mochi_cat/om_tim.gif",
    "bear_om_chat.png": "sugar_bears/om_chat.gif",
    "bear_thom_ma.png": "sugar_bears/thom_ma.gif",
    "mochi_tang_hoa.png": "mochi_cat/tang_hoa.gif",
    "heart_3d.png": "fluent_anim_hearts/tim_do.gif",
    # Proof 2: "khum chịu đâu" (5)
    "bunny_doi.png": "pastel_bunny/doi_roi.gif",
    "mochi_doi.png": "mochi_cat/doi_roi.gif",
    "pig_doi.png": "rosy_pig/phong_ma.gif",
    "lop_biu_moi.png": "lop_cat/biu_moi.gif",
    "lop_an_va.png": "lop_cat/an_va.gif",
    # Proof 3+: packs showcase
    "corgi_deadline.png": "office_corgi/deadline.gif",
    "panda_them_an.png": "bao_panda/them_an.gif",
    "vn_okela.png": "vn_pop_stickers/okela.gif",
    "poodle_cam_on.png": "poodle_tea/cam_on.gif",
    "otter_dap_chan.png": "healing_otter/dap_chan.gif",
    "penguin_balo.png": "fluffy_penguin/deo_balo.gif",
    "fox_ngai.png": "peach_fox/che_duoi.gif",
    "seal_chill.png": "mochi_seal/gai_bung.gif",
    "squirrel_hong.png": "cheeky_squirrel/nghe_len.gif",
    "duo_cong.png": "cat_dog_duo/cong_nhau.gif",
    "blobfox_quai.png": "blobfox_anim/bongo_hyper.gif",
    "vn_cam_on.png": "vn_pop_stickers/cam_on.gif",
}

SPRITES = {
    # Hook
    "mochi_xin_chao_strip.png": "mochi_cat/xin_chao.gif",
    "capybara_chill_strip.png": "capybara_chill/suong_chill.gif",
    "duck_cuoi_strip.png": "chubby_duck/cuoi_lan.gif",
    # Chat & Tag Editor
    "mochi_om_tim_strip.png": "mochi_cat/om_tim.gif",
    "bunny_doi_strip.png": "pastel_bunny/doi_roi.gif",
    "bear_om_chat_strip.png": "sugar_bears/om_chat.gif",
    "heart_3d_strip.png": "fluent_anim_hearts/tim_do.gif",
    # Library & Band preview
    "corgi_deadline_strip.png": "office_corgi/deadline.gif",
    "panda_them_an_strip.png": "bao_panda/them_an.gif",
    "vn_okela_strip.png": "vn_pop_stickers/okela.gif",
    "blobfox_quai_strip.png": "blobfox_anim/bongo_hyper.gif",
    "otter_dap_chan_strip.png": "healing_otter/dap_chan.gif",
    "penguin_balo_strip.png": "fluffy_penguin/deo_balo.gif",
}


def resolve_src(src_rel: str) -> Path:
    src = PACKS_DIR / src_rel
    if not src.exists():
        pack_dir = PACKS_DIR / src_rel.split("/")[0]
        candidates = sorted(pack_dir.glob("*.gif")) + sorted(pack_dir.glob("*.png"))
        if not candidates:
            raise FileNotFoundError(f"Missing {src}")
        src = candidates[0]
    return src


def pick_best_frame(gif_path: Path) -> Image.Image:
    with Image.open(gif_path) as im:
        frames = [f.convert("RGBA") for f in ImageSequence.Iterator(im)]
    idx = min(len(frames) - 1, max(0, len(frames) // 3))
    best = frames[idx]
    best_alpha = sum(1 for a in best.getchannel("A").get_flattened_data() if a > 20) if hasattr(Image.Image, "get_flattened_data") else sum(1 for a in best.getchannel("A").getdata() if a > 20)
    if best_alpha < 500:
        best = max(frames, key=lambda fr: sum(1 for a in fr.getchannel("A").getdata() if a > 20))
    return best


def export_sticker(src_rel: str, out_name: str):
    src = resolve_src(src_rel)
    img = pick_best_frame(src)
    bbox = img.getbbox()
    if bbox:
        img = img.crop(bbox)
    img.thumbnail((236, 236), Image.Resampling.LANCZOS)
    canvas = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    canvas.paste(img, ((256 - img.width) // 2, (256 - img.height) // 2), img)
    canvas.save(OUT_DIR / out_name, "PNG", optimize=True)


def export_sprite_strip(src_rel: str, out_name: str):
    src = resolve_src(src_rel)
    with Image.open(src) as im:
        frames = [f.convert("RGBA") for f in ImageSequence.Iterator(im)]
    if len(frames) > 10:
        step = len(frames) / 10.0
        frames = [frames[int(i * step)] for i in range(10)]
    # Union bounding box across all frames so character never jitters
    ubox = None
    for fr in frames:
        b = fr.getbbox()
        if b:
            if ubox is None:
                ubox = b
            else:
                ubox = (min(ubox[0], b[0]), min(ubox[1], b[1]), max(ubox[2], b[2]), max(ubox[3], b[3]))
    if ubox is None:
        ubox = (0, 0, frames[0].width, frames[0].height)
    cw = max(1, ubox[2] - ubox[0])
    ch = max(1, ubox[3] - ubox[1])
    scale = min(236.0 / cw, 236.0 / ch)
    tw = max(1, int(round(cw * scale)))
    th = max(1, int(round(ch * scale)))
    ox = (256 - tw) // 2
    oy = (256 - th) // 2

    strip = Image.new("RGBA", (256 * len(frames), 256), (0, 0, 0, 0))
    for i, fr in enumerate(frames):
        cropped = fr.crop(ubox).resize((tw, th), Image.Resampling.LANCZOS)
        strip.paste(cropped, (i * 256 + ox, oy), cropped)
    strip.save(SPRITE_DIR / out_name, "PNG", optimize=True)
    print(f"SPRITE: {out_name:26s} | frames={len(frames):2d} | {strip.width}x{strip.height} <- {src.relative_to(PACKS_DIR)}")


for out_name, src_rel in TARGETS.items():
    export_sticker(src_rel, out_name)
for out_name, src_rel in SPRITES.items():
    export_sprite_strip(src_rel, out_name)

print("Done:", len(list(OUT_DIR.glob("*.png"))), "PNGs,", len(list(SPRITE_DIR.glob("*.png"))), "sprite strips")
