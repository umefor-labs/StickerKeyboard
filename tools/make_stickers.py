"""Regenerate the original sticker art. Requires Pillow 12."""

from math import cos, pi, sin
from pathlib import Path

from PIL import Image, ImageDraw


OUT = Path(__file__).resolve().parents[1] / "app/src/main/assets/stickers"
SIZE = 256
SCALE = 3
INK = "#28423A"
WHITE = "#FFF9EA"

PALETTES = {
    "hello": ("#E5B9D8", "#F6E1EF", "#B56FA8"),
    "thanks": ("#FBCC8F", "#FFF0CE", "#EA8279"),
    "sorry": ("#BBC5ED", "#EAF0FF", "#777FBC"),
    "laugh": ("#F4D883", "#FFF5C8", "#DC8365"),
    "sad": ("#A7CEDF", "#DEEDF5", "#599ECA"),
    "okay": ("#B4D5A8", "#EAF6D8", "#72AB80"),
    "cheer": ("#FAC39F", "#FFECD6", "#EA7649"),
    "sleep": ("#CCC2E8", "#F1E7FC", "#8272B3"),
}


def render(kind, phase):
    fur, pale, accent = PALETTES[kind]
    canvas = Image.new("RGBA", (SIZE * SCALE, SIZE * SCALE))
    draw = ImageDraw.Draw(canvas)
    bob = round(sin(phase) * (7 if kind == "cheer" else 3))

    def box(x1, y1, x2, y2):
        return tuple(round(value * SCALE) for value in (x1, y1, x2, y2))

    def oval(x1, y1, x2, y2, color, outline=None, width=3):
        draw.ellipse(box(x1, y1, x2, y2), color, outline, width * SCALE)

    def line(points, color=INK, width=4):
        draw.line([(round(x * SCALE), round(y * SCALE)) for x, y in points], color, width * SCALE, joint="curve")

    def arc(bounds, start, end, color=INK, width=4):
        draw.arc(box(*bounds), start, end, color, width * SCALE)

    def label_shape(points, fill, stroke=WHITE):
        vertices = [(round(x * SCALE), round(y * SCALE)) for x, y in points]
        draw.polygon(vertices, fill)
        line(points + points[:1], stroke, 3)

    def glint(x, y, radius, color):
        label_shape([(x, y - radius), (x + radius * .26, y - radius * .26),
                     (x + radius, y), (x + radius * .26, y + radius * .26),
                     (x, y + radius), (x - radius * .26, y + radius * .26),
                     (x - radius, y), (x - radius * .26, y - radius * .26)], color)

    def heart(x, y, radius, color):
        points = []
        for step in range(64):
            theta = step / 64 * 2 * pi
            dx = sin(theta) ** 3 * radius
            dy = -(13 * cos(theta) - 5 * cos(2 * theta) - 2 * cos(3 * theta)
                   - cos(4 * theta)) * radius / 16
            points.append((x + dx, y + dy))
        label_shape(points, color)

    oval(48, 195 + bob, 209, 229 + bob, pale, WHITE, 6)
    for x, y, length in [(75, 37, 89), (135, 26, 101)]:
        oval(x - 3, y + bob - 3, x + 50, y + bob + length + 3, WHITE, WHITE, 5)
        oval(x, y + bob, x + 47, y + bob + length, fur, INK, 4)
        oval(x + 11, y + bob + 12, x + 35, y + bob + length - 10, pale)
    oval(40, 85 + bob, 219, 214 + bob, WHITE, WHITE, 9)
    oval(42, 87 + bob, 217, 213 + bob, fur, INK, 4)
    oval(55, 102 + bob, 204, 202 + bob, pale)
    for x in (74, 175):
        oval(x, 152 + bob, x + 23, 166 + bob, "#F2A9A1")

    for x in (100, 153):
        if kind in ("laugh", "sleep", "sorry"):
            arc((x - 11, 131 + bob, x + 11, 148 + bob), 190 if kind == "laugh" else 5,
                350 if kind == "laugh" else 175)
        else:
            oval(x - 4, 132 + bob, x + 5, 147 + bob, INK)
            oval(x - 2, 134 + bob, x + 1, 137 + bob, WHITE)

    if kind == "laugh":
        oval(108, 153 + bob, 146, 182 + bob, INK)
        oval(117, 169 + bob, 137, 179 + bob, "#EC8F81")
    elif kind in ("sorry", "sad"):
        arc((115, 159 + bob, 141, 174 + bob), 185, 355)
        line([(93, 127 + bob), (105, 121 + bob)], INK, 3)
        line([(147, 121 + bob), (159, 127 + bob)], INK, 3)
    elif kind == "sleep":
        oval(121, 158 + bob, 133, 171 + bob, INK)
    else:
        arc((115, 151 + bob, 143, 176 + bob), 12, 166)

    wave = round(sin(phase) * 12)
    if kind == "hello":
        oval(181, 149 + wave, 235, 200 + wave, fur, WHITE, 6)
        oval(183, 151 + wave, 233, 198 + wave, fur, INK, 3)
        for finger in (195, 204, 213):
            line([(finger, 158 + wave), (finger + 2, 168 + wave)], INK, 2)
        glint(35, 110 + wave, 13, accent)
        arc((214, 120 + wave, 248, 153 + wave), 287, 354, accent, 4)
    elif kind == "thanks":
        heart(128, 196 + bob, 22 + wave * .22, accent)
        heart(221, 84 - wave, 11, accent)
        heart(42, 114 + wave, 8, accent)
    elif kind == "sorry":
        label_shape([(212, 116 + wave), (202, 137 + wave), (205, 150 + wave),
                     (219, 151 + wave), (224, 140 + wave)], "#8FCBDF")
        oval(86, 188 + bob, 121, 215 + bob, fur, INK, 3)
        oval(137, 188 + bob, 172, 215 + bob, fur, INK, 3)
    elif kind in ("laugh", "sad"):
        for x, y in [(55, 148 + wave), (189, 151 - wave)]:
            oval(x, y, x + 14, y + 23, "#7CBDE4", WHITE, 2)
        if kind == "laugh":
            glint(214, 99 + wave, 15, accent)
    elif kind == "okay":
        oval(178, 151 + bob, 223, 196 + bob, fur, WHITE, 5)
        line([(187, 173 + bob), (196, 182 + bob), (214, 162 + bob)], INK, 5)
        glint(45, 112 + wave, 14, accent)
        glint(218, 84 - wave, 10, accent)
    elif kind == "cheer":
        for index, (x, y) in enumerate([(31, 92), (217, 69), (229, 135), (46, 174)]):
            glint(x, y + wave * (-1) ** index, 15 if index % 2 else 11, accent)
        heart(127, 197 + bob, 14, accent)
    elif kind == "sleep":
        oval(186, 71 + wave, 224, 112 + wave, "#F7D68B", WHITE, 4)
        oval(202, 65 + wave, 228, 96 + wave, pale)
        glint(228, 61 - wave, 9, accent)
        glint(38, 118 + wave, 9, accent)
    return canvas.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


def gif_frame(rgba):
    indexed = rgba.convert("RGB").quantize(colors=240)
    palette = indexed.getpalette()
    indexed.putpalette(palette + [0] * (768 - len(palette)))
    transparent = rgba.getchannel("A").point(lambda alpha: 255 if alpha < 128 else 0)
    indexed.paste(255, mask=transparent)
    return indexed


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for sticker in PALETTES:
        render(sticker, 0).save(OUT / f"{sticker}-still.png", optimize=True)
        frames = [gif_frame(render(sticker, step * pi / 6)) for step in range(12)]
        frames[0].save(OUT / f"{sticker}-motion.gif", save_all=True, append_images=frames[1:],
                       duration=105, loop=0, transparency=255, disposal=2, optimize=False)


if __name__ == "__main__":
    main()
