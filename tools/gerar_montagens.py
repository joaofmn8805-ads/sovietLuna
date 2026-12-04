import math
import os

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "static", "images", "luna")
OUT = os.path.join(SRC, "arte")
os.makedirs(OUT, exist_ok=True)

PAPER = (250, 249, 246)
RED = (200, 29, 37)
RED_DARK = (159, 20, 27)
BLACK = (17, 17, 17)
YELLOW = (244, 196, 48)
WHITE = (255, 255, 255)
GRAY = (92, 89, 82)
MATTE = (58, 58, 58)
MATTE_MID = (128, 126, 120)

F_IMPACT = "/usr/share/fonts/truetype/msttcorefonts/Impact.ttf"
F_MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
F_NARROW = "/usr/share/fonts/truetype/liberation/LiberationSansNarrow-Bold.ttf"


def font(path, size):
    return ImageFont.truetype(path, size)


def star_points(cx, cy, radius, inner=0.42, count=5, rotation=-math.pi / 2):
    points = []
    for i in range(count * 2):
        angle = rotation + i * math.pi / count
        r = radius if i % 2 == 0 else radius * inner
        points.append((cx + r * math.cos(angle), cy + r * math.sin(angle)))
    return points


def draw_star(draw, cx, cy, radius, fill, outline=None, width=2):
    points = star_points(cx, cy, radius)
    draw.polygon(points, fill=fill)
    if outline:
        draw.line(points + [points[0]], fill=outline, width=width, joint="curve")


def draw_rays(draw, cx, cy, count=14, inner=80, outer=1500, width=24, color=RED, rotation=0):
    for i in range(count):
        angle = rotation + i * 2 * math.pi / count
        length = outer if i % 2 == 0 else outer * 0.62
        p1 = (cx + inner * math.cos(angle), cy + inner * math.sin(angle))
        p2 = (cx + length * math.cos(angle), cy + length * math.sin(angle))
        draw.line([p1, p2], fill=color, width=width)


def detect_eyes(img):
    arr = np.asarray(img).astype(np.int16)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    mask = (r > 70) & (g > 70) & (b < g - 25) & (r < g + 55) & (g < 235)
    ys, xs = np.nonzero(mask)
    if len(xs) < 24:
        return []
    middle = float(np.median(xs))
    found = []
    for side in (xs <= middle, xs > middle):
        px, py = xs[side], ys[side]
        if len(px) < 10:
            continue
        cx, cy = float(px.mean()), float(py.mean())
        x0, x1 = int(max(0, cx - 45)), int(min(arr.shape[1], cx + 45))
        y0, y1 = int(max(0, cy - 45)), int(min(arr.shape[0], cy + 45))
        if np.asarray(gray_local(img, (x0, y0, x1, y1))).mean() > 120:
            continue
        found.append((cx, cy, float(max(px.max() - px.min(), py.max() - py.min())) / 2))
    return found[:2]


def gray_local(img, box):
    return ImageOps.grayscale(img.crop(box))


def soft_vignette(size, strength=0.92):
    w, h = size
    yy, xx = np.mgrid[0:h, 0:w]
    nx = (xx - w / 2) / (w * 0.54 * strength)
    ny = (yy - h / 2) / (h * 0.56 * strength)
    dist = np.sqrt(nx * nx + ny * ny)
    return Image.fromarray(np.uint8(np.clip((1.08 - dist) / 0.26, 0, 1) * 255))


def photo_crop(name, crop, size):
    img = Image.open(os.path.join(SRC, name)).convert("RGB")
    w, h = img.size
    x0, y0, x1, y1 = crop
    img = img.crop((int(x0 * w), int(y0 * h), int(x1 * w), int(y1 * h)))
    return ImageOps.fit(img, size, method=Image.Resampling.LANCZOS)


def cat_cutout(name, crop, size, threshold=118, contrast=1.55, matte=False, eye_scale=1.0):
    photo = photo_crop(name, crop, size)
    eyes = detect_eyes(photo)
    gray = ImageOps.grayscale(photo)
    gray = ImageOps.autocontrast(gray, cutoff=1)
    gray = ImageEnhance.Contrast(gray).enhance(contrast)
    values = np.asarray(gray).astype(np.float32)
    soft = np.uint8(np.clip((threshold + 36 - values) / 72 * 255, 0, 255))
    mask = Image.fromarray(soft).filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(11))
    mask = mask.filter(ImageFilter.GaussianBlur(3))
    mask = ImageChops.multiply(mask, soft_vignette(size))
    dark, mid, light = (MATTE, MATTE_MID, PAPER) if matte else (BLACK, GRAY, PAPER)
    art = ImageOps.colorize(gray, black=dark, mid=mid, white=light)
    result = Image.new("RGBA", size, (0, 0, 0, 0))
    result.paste(art.convert("RGBA"), (0, 0), mask)
    if eyes:
        boosted = ImageEnhance.Color(photo).enhance(2.8 * eye_scale)
        boosted = ImageEnhance.Brightness(boosted).enhance(1.18)
        for ex, ey, spread in eyes:
            radius = int(max(16, min(spread * 1.6, 58)))
            patch = boosted.crop((int(ex - radius), int(ey - radius), int(ex + radius), int(ey + radius))).convert("RGBA")
            yy, xx = np.mgrid[0:patch.height, 0:patch.width]
            distance = np.sqrt((xx - patch.width / 2) ** 2 + (yy - patch.height / 2) ** 2) / radius
            feather = Image.fromarray(np.uint8(np.clip((1 - distance) / 0.35, 0, 1) * 255))
            result.paste(patch, (int(ex - radius), int(ey - radius)), feather)
    return result


def wrap_lines(text, draw, fnt, max_width):
    lines = []
    current = ""
    for word in text.split():
        candidate = (current + " " + word).strip()
        if not current or draw.textlength(candidate, font=fnt) <= max_width:
            current = candidate
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def text_block(draw, text, x, y, max_width, fnt, fill, leading=0.94):
    lines = wrap_lines(text, draw, fnt, max_width)
    for index, line in enumerate(lines):
        draw.text((x, y + index * fnt.size * leading), line, font=fnt, fill=fill)
    return y + len(lines) * fnt.size * leading


def draw_beret(img, cx, cy, width):
    draw = ImageDraw.Draw(img)
    height = width * 0.30
    draw.ellipse((cx - width * 0.52, cy - height * 0.92, cx + width * 0.52, cy + height * 0.46), fill=RED, outline=BLACK, width=max(3, int(width * 0.02)))
    draw.polygon(((cx - width * 0.46, cy + height * 0.12), (cx + width * 0.46, cy + height * 0.12), (cx + width * 0.38, cy + height * 0.52), (cx - width * 0.38, cy + height * 0.52)), fill=RED_DARK, outline=BLACK)
    draw.line((cx + width * 0.06, cy - height * 1.06, cx + width * 0.15, cy - height * 0.72), fill=BLACK, width=max(3, int(width * 0.025)))
    draw_star(draw, cx + width * 0.22, cy - height * 0.30, width * 0.15, YELLOW, BLACK, 3)


def base_canvas(size):
    canvas = Image.new("RGB", size, PAPER)
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((14, 14, size[0] - 15, size[1] - 15), outline=BLACK, width=2)
    return canvas, draw


def footer(draw, width, height, left, right):
    draw.line((60, height - 70, width - 60, height - 70), fill=BLACK, width=2)
    draw.text((60, height - 54), left, font=font(F_MONO, 19), fill=BLACK)
    draw.text((width - 60, height - 54), right, font=font(F_MONO, 19), fill=RED, anchor="ra")


def make_hero():
    size = (1000, 1250)
    canvas, draw = base_canvas(size)
    draw_rays(draw, 500, 500, count=16, inner=95, outer=1050, width=20, color=RED, rotation=0.12)
    draw.rectangle((0, 0, 54, 1250), fill=BLACK)
    draw.text((28, 625), "SOVIETLUNA / COMITÊ CENTRAL FELINO / 2026", font=font(F_MONO, 18), fill=YELLOW, anchor="mm")
    cat = cat_cutout("1000226003.jpg", (0.14, 0.02, 0.86, 0.79), size)
    canvas.paste(cat, (60, 118), cat.getchannel("A"))
    draw = ImageDraw.Draw(canvas)
    draw_beret(canvas, 500, 118 + 1000 * 0.19, 360)
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((54, 1058, 1000, 1235), fill=BLACK)
    draw.text((92, 1082), "TODO PODER AOS MIADOS", font=font(F_IMPACT, 72), fill=WHITE)
    draw.text((92, 1170), "RETRATO OFICIAL DA CAMARADA LUNA", font=font(F_MONO, 20), fill=YELLOW)
    draw_star(draw, 915, 1150, 44, RED, YELLOW, 3)
    canvas.save(os.path.join(OUT, "luna-soviet-hero.png"), optimize=True)


def make_sticker(slug, photo, crop, headline, index, beret=False):
    size = (1200, 900)
    canvas, draw = base_canvas(size)
    draw.rectangle((690, 96, 1170, 800), fill=RED)
    draw_star(draw, 1100, 155, 46, YELLOW, BLACK, 3)
    cat = cat_cutout(photo, crop, (640, 700), threshold=116)
    canvas.paste(cat, (530, 120), cat.getchannel("A"))
    draw = ImageDraw.Draw(canvas)
    if beret:
        draw_beret(canvas, 530 + 320, 120 + 700 * 0.19, 310)
    draw.line((500, 96, 500, 800), fill=BLACK, width=3)
    draw.text((66, 92), "ADESIVO VINÍLICO / " + index, font=font(F_MONO, 20), fill=RED)
    text_block(draw, headline, 66, 202, 408, font(F_IMPACT, 84), BLACK, 1.0)
    draw_star(draw, 92, 690, 32, YELLOW, BLACK, 3)
    footer(draw, 1200, 900, "COMITÊ CENTRAL FELINO", "SOVIETLUNA " + index)
    canvas.save(os.path.join(OUT, slug + ".png"), optimize=True)


def make_three_d(slug, photo, crop, headline, kicker, beret=False, star_icon=False):
    size = (1200, 900)
    canvas, draw = base_canvas(size)
    for x in range(60, 1150, 46):
        draw.line((x, 60, x, 820), fill=(236, 233, 225), width=1)
    draw.ellipse((150, 690, 670, 780), fill=(232, 229, 221))
    draw.rectangle((180, 720, 640, 810), fill=(242, 240, 234), outline=BLACK, width=2)
    draw.ellipse((180, 688, 640, 752), fill=PAPER, outline=BLACK, width=2)
    cat = cat_cutout(photo, crop, (520, 580), threshold=110, contrast=1.35, matte=True, eye_scale=1.1)
    canvas.paste(cat, (155, 148), cat.getchannel("A"))
    draw = ImageDraw.Draw(canvas)
    if beret:
        draw_beret(canvas, 155 + 260, 148 + 580 * 0.19, 270)
    if star_icon:
        draw_star(draw, 410, 300, 62, RED, BLACK, 4)
        draw.line((376, 300, 444, 300), fill=YELLOW, width=10)
        draw.line((410, 266, 410, 334), fill=YELLOW, width=10)
    draw.text((62, 92), kicker, font=font(F_MONO, 20), fill=RED)
    draw.rectangle((62, 742, 400, 798), fill=BLACK)
    draw.text((80, 754), "PLA FOSCO / EDIÇÃO LIMITADA", font=font(F_MONO, 16), fill=YELLOW)
    draw.text((1140, 100), "03D", font=font(F_IMPACT, 62), fill=BLACK, anchor="ra")
    text_block(draw, headline, 720, 250, 390, font(F_IMPACT, 76), BLACK, 1.0)
    footer(draw, 1200, 900, "IMPRESSÃO AUTORAL", "SOVIETLUNA / 2026")
    canvas.save(os.path.join(OUT, slug + ".png"), optimize=True)


def make_poster(slug, photo, crop, headline, kicker):
    size = (1200, 900)
    canvas, draw = base_canvas(size)
    draw.polygon((560, 60, 1160, 60, 1160, 330), fill=RED)
    draw.polygon((940, 820, 1160, 520, 1160, 820), fill=BLACK)
    cat = cat_cutout(photo, crop, (600, 690), threshold=114, contrast=1.6)
    canvas.paste(cat, (575, 96), cat.getchannel("A"))
    draw = ImageDraw.Draw(canvas)
    draw.text((66, 88), kicker, font=font(F_MONO, 20), fill=RED)
    text_block(draw, headline, 66, 172, 500, font(F_IMPACT, 100), BLACK, 0.96)
    draw_star(draw, 90, 655, 42, YELLOW, BLACK, 3)
    footer(draw, 1200, 900, "ESTAMPA CONSTRUTIVISTA", "SOVIETLUNA / 2026")
    canvas.save(os.path.join(OUT, slug + ".png"), optimize=True)


def main():
    make_hero()
    make_sticker("adesivo-meios-de-sache", "1000226003.jpg", (0.14, 0.02, 0.86, 0.79), "OS MEIOS DE SACHÊ PERTENCEM AOS GATOS", "01")
    make_sticker("adesivo-proletarios-sofa", "1000282382.jpg", (0.18, 0.10, 0.88, 0.72), "PROLETÁRIOS DO SOFÁ, UNI-VOS", "02")
    make_sticker("adesivo-porta-fechada", "1000282392.jpg", (0.20, 0.12, 0.80, 0.68), "ABAIXO A DITADURA DA PORTA FECHADA", "03")
    make_three_d("3d-busto-luna-boina", "1000226003.jpg", (0.14, 0.02, 0.86, 0.79), "BUSTO CAMARADA LUNA", "IMPRESSÃO 3D / 01", beret=True)
    make_three_d("3d-chaveiro-foice-patinha", "1000282398.jpg", (0.16, 0.08, 0.86, 0.74), "CHAVEIRO FOICE & PATINHA", "IMPRESSÃO 3D / 02", star_icon=True)
    make_three_d("3d-marcador-manifesto", "1000282392.jpg", (0.20, 0.12, 0.80, 0.68), "MARCADOR MANIFESTO", "IMPRESSÃO 3D / 03")
    make_poster("ecobag-manifesto-sache", "1000300923.jpg", (0.32, 0.06, 0.60, 0.56), "MANIFESTO DO SACHÊ", "ECOBAG / ALGODÃO CRU")
    make_poster("poster-construtivista-luna", "1000282392.jpg", (0.20, 0.12, 0.80, 0.68), "COMITÊ CENTRAL LUNA", "PÔSTER A3 / EDIÇÃO 2026")
    for name in sorted(os.listdir(OUT)):
        print(name, os.path.getsize(os.path.join(OUT, name)))


if __name__ == "__main__":
    main()
