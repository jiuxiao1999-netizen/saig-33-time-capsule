"""Print-sized illustrated keepsakes. SVG contains only built-in vector shapes."""
import base64
import os
import random
import re
import subprocess
from functools import lru_cache
from io import BytesIO
from pathlib import Path

import resvg_py
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps, PngImagePlugin

from .redline import Rejection

LABEL = "AI 辅助生成 · Mark印时间胶囊"
LIMIT = 2 * 1024 * 1024
# paper, ink, stamp, sky, horizon, landscape, light, caption
PALETTES = {
    "sunset": ("#fff3df", "#522b2b", "#bc4028", "#b74c52", "#ffba73", "#713348", "#ffedb1", "江城晚霞"),
    "starlight": ("#171e3b", "#fff3d8", "#f4bc75", "#0b1538", "#6369a2", "#151b3b", "#ffe4af", "暗夜星轨"),
    "film": ("#f1e4cb", "#362821", "#964d2d", "#7b8278", "#ecc993", "#3d342d", "#fff4c5", "胶片时光"),
    "ginkgo": ("#f9edcc", "#203f37", "#97512b", "#12382f", "#597358", "#193b33", "#ffce69", "银杏秋笺"),
    "celadon": ("#e7f1e9", "#173f43", "#317467", "#7eaaa6", "#eff1db", "#275b5d", "#fffce2", "晨雾青瓷"),
    "gold": ("#1e1d1c", "#f5dfb0", "#e6be72", "#101313", "#65523b", "#191918", "#f4ce82", "烫金纪念"),
}


def custom_image(value):
    if value is None:
        return None
    try:
        if value.startswith("data:"):
            header, value = value.split(",", 1)
            if header.lower() not in {"data:image/" + t + ";base64" for t in ("png", "jpg", "jpeg", "webp")}:
                raise ValueError
        if len(value) > 4 * ((LIMIT + 2) // 3):
            raise ValueError
        raw = base64.b64decode(value, validate=True)
        if len(raw) > LIMIT:
            raise ValueError
        with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as im:
            if im.width * im.height > 20_000_000 or getattr(im, "is_animated", False):
                raise ValueError
            im.verify()
        with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as im:
            oriented = ImageOps.exif_transpose(im)
            clean = Image.new("RGB", oriented.size, "#fffaf0")
            rgba = oriented.convert("RGBA")
            clean.paste(rgba, mask=rgba.getchannel("A"))
            return clean
    except (ValueError, OSError, SyntaxError, TypeError, IndexError, Image.DecompressionBombError):
        raise Rejection(400, "INVALID_IMAGE", "请选择 2 MB 以内的有效 JPEG、PNG 或 WebP 静态图片") from None


@lru_cache(maxsize=2)
def face(serif):
    choices = [(os.getenv("CAPSULE_FONT", ""), 0)]
    if serif:
        choices += [("/System/Library/Fonts/Supplemental/Songti.ttc", 1),
                    ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc", 2)]
    choices += [("/System/Library/Fonts/STHeiti Medium.ttc", 1),
                ("/System/Library/Fonts/PingFang.ttc", 0),
                ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 2),
                ("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 0),
                ("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", 0),
                ("/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf", 0)]
    for path, index in choices:
        if Path(path).is_file():
            try:
                f = ImageFont.truetype(path, 24, index=index)
                if len({bytes(f.getmask(c)) for c in "时间胶囊"}) == 4:
                    return path, index
            except OSError:
                continue
    try:
        out = subprocess.check_output(["fc-list", ":lang=zh-cn", "-f", "%{file}\n"], timeout=3, text=True)
        for path in sorted(set(out.splitlines())):
            f = ImageFont.truetype(path, 24)
            if len({bytes(f.getmask(c)) for c in "时间胶囊"}) == 4:
                return path, 0
    except (OSError, subprocess.SubprocessError):
        pass
    raise RuntimeError("需要中文字体。请安装 fonts-noto-cjk 或设置 CAPSULE_FONT。")


@lru_cache(maxsize=32)
def font(size, serif=False):
    path, index = face(serif)
    return ImageFont.truetype(path, size, index=index)


def illustration(theme):
    _, _, _, sky, horizon, land, light, _ = PALETTES[theme]
    rng = random.Random(theme)
    art = [f'<svg width="1040" height="790" xmlns="http://www.w3.org/2000/svg">'
           f'<defs><linearGradient id="a" x2="0" y2="1"><stop stop-color="{sky}"/>'
           f'<stop offset=".69" stop-color="{horizon}"/><stop offset="1" stop-color="{sky}"/>'
           f'</linearGradient></defs><rect width="1040" height="790" fill="url(#a)"/>']
    add = art.append
    if theme in ("gold", "starlight"):
        for i in range(175):
            add(f'<circle cx="{rng.randrange(1040)}" cy="{rng.randrange(495)}" r="{rng.random()*2:.2f}" fill="{light}"/>')
        for i in range(13):
            add(f'<ellipse cx="520" cy="360" rx="{195+i*44}" ry="{195+i*14}" transform="rotate(-22 520 360)" '
                f'fill="none" stroke="{light}" stroke-opacity=".38" stroke-width="1.2"/>')
        if theme == "gold":
            for i in range(60):
                add(f'<path d="M520 178v-45" transform="rotate({i*6} 520 360)" stroke="{light}" stroke-width="2"/>')
    x = 520 if theme in ("gold", "starlight") else 706
    add(f'<circle cx="{x}" cy="360" r="139" fill="{light}"/>')
    if theme == "starlight":
        add(f'<circle cx="{x-47}" cy="317" r="132" fill="#343c6b"/>')
    for i in range(4):
        path = f"M-10 {420+35*i}" + "".join(
            f' Q{j*220+100} {rng.randint(180,540)+i*42} {j*220+220} {rng.randint(393,515)+i*32}' for j in range(5))
        add(f'<path d="{path}V600H-10Z" fill="{land}" opacity="{.12+i*.092}"/>')
    if theme in ("sunset", "film", "ginkgo"):
        for x0 in range(-30, 1100, 24):
            h = rng.randrange(15, 93)
            add(f'<rect x="{x0}" y="{550-h}" width="25" height="{h}" fill="{land}" opacity=".45"/>')
        add(f'<path d="M0 498H1040M0 535H1040" stroke="{land}" stroke-width="9"/>')
        for x0 in range(0, 1040, 45):
            add(f'<path d="M{x0} 498l22 37 23-37" fill="none" stroke="{land}" stroke-width="5"/>')
        for x0 in range(84, 1100, 218):
            add(f'<path d="M{x0} 535h38l7 51h-52Z" fill="{land}"/>')
    add(f'<path d="M0 580H1040V790H0Z" fill="{land}" opacity=".53"/>')
    for i in range(155):
        dx = rng.randrange(-135, 135) if i % 3 else rng.randrange(-760, 410)
        add(f'<path d="M{x+dx} {rng.randrange(586,790)}h{rng.randrange(8,91)}" stroke="{light}" '
            f'stroke-width="{rng.randrange(1,5)}" opacity="{rng.uniform(.1,.6):.2f}"/>')
    add(f'<path fill="{land}" d="M209 678h152l-23 16H224Z M290 666v-98l-63 98Z M298 588v78h44Z"/>')
    if theme == "ginkgo":
        for x0, y0, angle, scale in [(122,274,-39,1.6),(345,150,41,1.1),(485,360,-22,.9),(957,234,37,1.5),(133,408,60,.6)]:
            add(f'<g transform="translate({x0} {y0}) rotate({angle}) scale({scale})">'
                f'<path d="M0 0Q-122-58-93-93Q-67-126-15-133L0-96L9-135Q62-134 95-101Q114-71 0 0" fill="{light}"/>'
                f'<path d="M0 0Q-10 35 14 64" stroke="{light}" stroke-width="3" fill="none"/>')
            for dx in range(-78, 80, 13):
                add(f'<path d="M0 0L{dx} -115" stroke="{sky}" stroke-opacity=".21"/>')
            add("</g>")
    elif theme in ("sunset", "film", "celadon"):
        for x0, y0 in [(194,249),(312,171),(367,224),(453,130)]:
            add(f'<path d="M{x0} {y0}q25-4 35 9q9-18 34-22q-21 6-33 30q-19-17-36-17" fill="{land}"/>')
    if theme == "film":
        for y in (0, 733):
            add(f'<rect y="{y}" width="1040" height="57" fill="#292621"/>')
            for i in range(20):
                add(f'<rect x="{i*52+9}" y="{y+11}" width="32" height="35" rx="5" fill="#f1e4cb"/>')
    add("</svg>")
    png = resvg_py.svg_to_bytes(svg_string="".join(art), skip_system_fonts=True)
    return Image.open(BytesIO(png)).convert("RGB")


@lru_cache(maxsize=6)
def stationery(theme):
    paper, ink, stamp, *_, name = PALETTES[theme]
    im = Image.new("RGB", (1200, 1600), paper)
    im.paste(illustration(theme), (80, 185))
    # Low-amplitude grain, identical across channels.
    noise = Image.effect_noise((300, 400), 2).resize(im.size, Image.Resampling.NEAREST).convert("RGB")
    im = ImageChops.add(im, noise, offset=-127)
    draw = ImageDraw.Draw(im)
    draw.rectangle((34, 34, 1166, 1566), outline=ink, width=2)
    draw.rounded_rectangle((80, 68, 156, 144), radius=10, fill=stamp)
    draw.text((118, 104), "印", font=font(54, True), anchor="mm", fill=paper)
    draw.text((177, 106), "Mark  时间胶囊", font=font(41, True), anchor="lm", fill=ink)
    draw.text((1118, 106), name + "    /    10 YEARS", font=font(28), anchor="rm", fill=ink)
    draw.line((80, 1380, 1120, 1380), fill=ink, width=2)
    draw.text((80, 1435), "寄 往 未 来    /    TIME CAPSULE", font=font(26), anchor="lm", fill=ink)
    draw.text((1120, 1500), LABEL, font=font(27), anchor="rm", fill=ink)
    seal = Image.new("RGBA", (274, 274))
    d = ImageDraw.Draw(seal)
    for r in (117, 106):
        d.ellipse((137-r,137-r,137+r,137+r), outline=stamp, width=3)
    for y in (105, 167):
        d.line((43, y, 231, y), fill=stamp, width=2)
    for y, text, size in [(76, "十 年", 27), (135, "2026 → 2036", 26), (194, "启 封", 27)]:
        d.text((137, y), text, anchor="mm", font=font(size), fill=stamp)
    rotated = seal.rotate(-12, resample=Image.Resampling.BICUBIC)
    im.paste(rotated, (867, 995), rotated)
    return im


def excerpt(text, f, width, count):
    text = re.sub(r"\s+", " ", text).strip()
    for _ in range(count):
        if not text:
            break
        end = min(len(text), 64)
        while end > 1 and f.getlength(text[:end]) > width:
            end -= 1
        line, text = text[:end], text[end:]
        if text and _ == count - 1:
            line = line[:-1] + "…"
        yield line


def render(cid, title, content, theme, photo=None):
    _, ink, stamp, *_ = PALETTES[theme]
    im = stationery(theme).copy()
    if photo is not None:
        fitted = ImageOps.contain(photo, (1040, 790), Image.Resampling.LANCZOS)
        im.paste(Image.new("RGB", (1040, 790), ink), (80, 185))
        im.paste(fitted, (600-fitted.width//2, 580-fitted.height//2))
    d = ImageDraw.Draw(im)
    heading = font(58, True)
    d.text((82, 1064), next(excerpt(title, heading, 765, 1)), font=heading, anchor="lm", fill=ink)
    body = font(39, True)
    for i, line in enumerate(excerpt(content, body, 765, 3)):
        d.text((84, 1172+i*67), line, font=body, anchor="lm", fill=ink)
    d.text((80, 1500), "NO.   " + cid, font=font(28), anchor="lm", fill=stamp)
    meta = PngImagePlugin.PngInfo()
    for key, value in {"Software": "Mark Time Capsule 1.0", "AI-Generated": "true",
                       "AIGC-Label": "AI-assisted / Mark Time Capsule", "Capsule-ID": cid}.items():
        meta.add_text(key, value)
    output = BytesIO()
    im.save(output, format="PNG", pnginfo=meta, compress_level=1)
    return output.getvalue()
