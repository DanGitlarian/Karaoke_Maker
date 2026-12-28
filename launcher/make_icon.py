"""Draws launcher/karaoke.ico: a note, and under it a word that is half sung (gold) and half still to come (white)."""
import os

from PIL import Image, ImageDraw, ImageFont

GOLD, WHITE, TOP, BOTTOM = (255, 200, 50), (255, 255, 255), (58, 36, 104), (20, 14, 44)
FOLDER = os.path.dirname(os.path.abspath(__file__))
BIG = 1024


def draw(size):
    small = size < 64       # letters would be a blur: a gold and white bar instead
    # dark rounded square
    shade = Image.new("RGB", (1, BIG))
    for y in range(BIG):
        shade.putpixel((0, y), tuple(round(a + (b - a) * y / BIG) for a, b in zip(TOP, BOTTOM)))
    mask = Image.new("L", (BIG, BIG))
    ImageDraw.Draw(mask).rounded_rectangle((8, 8, BIG - 8, BIG - 8), 200, fill=255)
    img = Image.new("RGBA", (BIG, BIG))
    img.paste(shade.resize((BIG, BIG)), mask=mask)
    d = ImageDraw.Draw(img)

    # two notes joined by a beam
    left, right, top, foot = 400, 700, 130, 560
    wide = 62 if small else 46
    head = (120, 88) if small else (108, 78)
    for x, dy in ((left, 0), (right, -50)):
        d.rectangle((x - wide, top + 60 + dy, x, foot + dy), fill=GOLD)
        ball = Image.new("L", (400, 400))
        ImageDraw.Draw(ball).ellipse((200 - head[0], 200 - head[1], 200 + head[0], 200 + head[1]), fill=255)
        ball = ball.rotate(20, resample=Image.BICUBIC)
        img.paste(Image.new("RGBA", (400, 400), GOLD), (x - head[0] + 8 - 200, foot + dy - 200), ball)
    d.polygon([(left - wide, top + 50), (right, top), (right, top + 130), (left - wide, top + 180)], fill=GOLD)

    # the lyrics: gold up to here, white from here on
    words = Image.new("L", (BIG, BIG))
    w = ImageDraw.Draw(words)
    if small:
        w.rounded_rectangle((130, 740, BIG - 130, 880), 70, fill=255)
    else:
        font = ImageFont.truetype("ariblk.ttf", 176)
        x0, y0, x1, y1 = w.textbbox((0, 0), "KARAOKE", font=font)
        text = Image.new("L", (x1 - x0, y1 - y0))
        ImageDraw.Draw(text).text((-x0, -y0), "KARAOKE", font=font, fill=255)
        text = text.resize((BIG - 150, 170), Image.LANCZOS)
        words.paste(text, (75, 735))
    colors = Image.new("RGBA", (BIG, BIG), WHITE)
    colors.paste(GOLD, (0, 0, round(BIG * 0.54), BIG))
    img.paste(colors, mask=words)
    return img.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    sizes = [256, 128, 64, 48, 32, 24, 16]
    images = [draw(s) for s in sizes]
    images[0].save(os.path.join(FOLDER, "karaoke.ico"), sizes=[(s, s) for s in sizes], append_images=images[1:])
