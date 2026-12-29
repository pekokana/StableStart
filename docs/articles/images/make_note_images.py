#!/usr/bin/env python3
"""StableStart note画像生成: ベース絵に統一デザインで文字を載せる。
記事を増やすときは ARTICLES に1行足して再実行する。"""
from PIL import Image, ImageDraw, ImageFont
import os

BASE = os.path.join(os.path.dirname(__file__), "images",
                    "media-generation-wide-editorial-illustration-no-0-44e15201-15b8-4dc5-816a-265ab9c5f785.webp")
OUT = os.path.join(os.path.dirname(__file__), "images")
W, H = 1280, 670  # note見出し画像推奨サイズ
SANS_B = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
SANS_R = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
ORANGE = (255, 140, 40)
WHITE = (255, 255, 255)
NAVY = (10, 18, 40)

ARTICLES = [
    ("note-header-01-idle.png", "Vol.01", ["競馬の世界を眺めて", "ニマニマする放置ゲーム"], "遊び方・入口"),
    ("note-header-02-pedigree.png", "Vol.02", ["血統表を眺めるのが", "好きな人へ"], "血統・繁殖"),
    ("note-header-03-world.png", "Vol.03", ["国ごとの勢力と、", "国を越える馬の移籍"], "世界・歴史"),
    ("note-header-04-exchange.png", "Vol.04", ["馬の交換コードで", "名馬を渡せます"], "配布・公開"),
    ("note-header-05-longrun.png", "Vol.05", ["100年眺めても", "重くならないようにしました"], "遊び方・近況"),
]


def base():
    im = Image.open(BASE).convert("RGB")
    im = im.resize((W, int(im.height * W / im.width)))
    im = im.crop((0, 0, W, H))
    # 左側に紺のグラデーション（文字の可読性確保）
    overlay = Image.new("L", (W, H), 0)
    px = overlay.load()
    for x in range(W):
        a = int(215 * max(0.0, 1 - x / 900) ** 1.3)
        for y in range(H):
            px[x, y] = a
    navy = Image.new("RGB", (W, H), NAVY)
    return Image.composite(navy, im, overlay)


def font(path, size):
    return ImageFont.truetype(path, size)


def badge(d, x, y, text, size=34):
    f = font(SANS_B, size)
    tw = d.textlength(text, font=f)
    d.rounded_rectangle([x, y, x + tw + 36, y + size + 24], radius=14, fill=ORANGE)
    d.text((x + 18, y + 10), text, font=f, fill=WHITE)
    return y + size + 24


def draw_title(d, x, y, lines, size=64):
    f = font(SANS_B, size)
    for line in lines:
        d.text((x, y), line, font=f, fill=WHITE,
               stroke_width=2, stroke_fill=(0, 0, 0))
        y += int(size * 1.32)
    return y


def header(fname, vol, lines, category):
    im = base(); d = ImageDraw.Draw(im)
    y = badge(d, 64, 56, f"StableStart  {vol}")
    y = draw_title(d, 64, y + 36, lines, 62)
    d.rectangle([64, y + 14, 64 + 120, y + 22], fill=ORANGE)
    d.text((64, y + 40), category, font=font(SANS_R, 34), fill=(255, 210, 170))
    im.save(os.path.join(OUT, fname))
    print(fname, im.size)


def cover():
    im = base(); d = ImageDraw.Draw(im)
    y = badge(d, 64, 64, "noteマガジン", 34)
    d.text((64, y + 30), "StableStart", font=font(SANS_B, 96), fill=WHITE,
           stroke_width=2, stroke_fill=(0, 0, 0))
    y2 = draw_title(d, 64, y + 168, ["競馬の世界を眺めて", "ニマニマする放置ゲーム"], 56)
    d.rectangle([64, y2 + 12, 64 + 120, y2 + 20], fill=ORANGE)
    d.text((64, y2 + 36), "10分で10年。名馬と系統の歴史を眺める",
           font=font(SANS_R, 32), fill=(255, 210, 170))
    im.save(os.path.join(OUT, "note-magazine-cover-stablestart.png"))
    print("note-magazine-cover-stablestart.png", im.size)


def template():
    im = base(); d = ImageDraw.Draw(im)
    y = badge(d, 64, 56, "StableStart")
    d.text((64, y + 36), "競馬世界を眺める", font=font(SANS_B, 62), fill=WHITE,
           stroke_width=2, stroke_fill=(0, 0, 0))
    d.text((64, y + 118), "放置観賞ゲーム", font=font(SANS_B, 62), fill=WHITE,
           stroke_width=2, stroke_fill=(0, 0, 0))
    im.save(os.path.join(OUT, "note-header-template.png"))
    print("note-header-template.png", im.size)


if __name__ == "__main__":
    cover(); template()
    for a in ARTICLES:
        header(*a)
