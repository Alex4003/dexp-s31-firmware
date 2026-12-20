"""Build the trial set: originals, compact subsets, previews, HTML, manifest.

Run with PYTHONPATH pointing at .vendor (fontTools + brotli).
"""
import base64
import hashlib
import io
import json
import os
import shutil

from fontTools import subset
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "raw")
FONTS = os.path.join(ROOT, "fonts")
COMPACT = os.path.join(FONTS, "compact")
PREVIEW = os.path.join(ROOT, "preview")

PANG = "Съешь же ещё этих мягких французских булок, да выпей чаю."
ALPH = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ абвгдеёжзийклмнопрстуфхцчшщъыьэюя 0123456789 «№» —"
PARA = (
    "Иван Ильич, прокуратор Иудеи, вышел на балкон, и первый луч солнца, "
    "пробившийся сквозь утреннюю дымку, коснулся его лица. Он долго смотрел "
    "на город, раскинувшийся внизу, и думал о том, что этот день будет "
    "непохож на все предыдущие."
)

UNICODES = (
    list(range(0x20, 0x7F))
    + list(range(0xA0, 0x100))
    + list(range(0x400, 0x460))
    + list(range(0x490, 0x492))
    + [0x2010, 0x2011, 0x2012, 0x2013, 0x2014, 0x2015, 0x2018, 0x2019, 0x201A,
       0x201B, 0x201C, 0x201D, 0x201E, 0x201F, 0x2020, 0x2021, 0x2022, 0x2023,
       0x2024, 0x2025, 0x2026, 0x2027, 0x2030, 0x2032, 0x2033, 0x2039, 0x203A,
       0x2044, 0x20AC, 0x20BD, 0x2116, 0x2122, 0x2190, 0x2191, 0x2192, 0x2193,
       0x2212, 0x2260, 0x2264, 0x2265, 0x25A0, 0x25A1]
)

FONTS_LIST = [
    dict(key="pressstart", src="PressStart2P.ttf", out="PressStart2P.ttf",
         title="Press Start 2P", style="аркадный, очень широкий",
         note="Классика 8-бит: каждая буква в квадрате 8×8. Для текста слишком широкий, "
              "зато идеален для заголовков, меню и цифр.",
         url="https://fonts.google.com/specimen/Press+Start+2P",
         license="OFL 1.1"),
    dict(key="handjet", src="Handjet.ttf", out="Handjet.ttf",
         title="Handjet", style="точечная матрица, тонкий штрих",
         note="Точечный шрифт: буквы собраны из точек, на e-ink почти не «залипает». "
              "Мелкий кегль читается плохо, лучше 24 px и больше.",
         url="https://fonts.google.com/specimen/Handjet",
         license="OFL 1.1"),
    dict(key="tiny5", src="Tiny5.ttf", out="Tiny5.ttf",
         title="Tiny5", style="компактный, 5-пиксельная сетка",
         note="Самый компактный из набора: много текста на экран. Чуть жирнее остальных, "
              "на 800×600 смотрится плотно, но разборчиво.",
         url="https://fonts.google.com/specimen/Tiny5",
         license="OFL 1.1"),
    dict(key="pixellari", src="Pixellari.ttf", out="Pixellari.ttf",
         title="Pixellari", style="чистый 8-битный UI",
         note="Аккуратные пропорциональные буквы, хорошо держит и заголовок, и текст. "
              "Нет типографских тире, кавычек-ёлочек, многоточия и № — только базовые знаки.",
         url="https://github.com/YuRaNnNzZZ/PixellariCyrillic",
         license="OFL 1.1"),
    dict(key="medeo-square", src="medeo_MedeoPixel-Square.ttf", out="MedeoPixel-Square.ttf",
         title="Medeo Pixel Square", style="геометрический, квадратная точка",
         note="Современный пиксельный шрифт от DNF: буквы собраны из квадратиков, "
              "широкие пробелы. Хорош для обложек и подписей, для длинного текста редковат.",
         url="https://github.com/DNFDEVS/medeo-font",
         license="OFL 1.1"),
    dict(key="medeo-circle", src="medeo_MedeoPixel-Circle.ttf", out="MedeoPixel-Circle.ttf",
         title="Medeo Pixel Circle", style="геометрический, круглая точка",
         note="Тот же Medeo Pixel, но точка круглая — мягче и «теплее» квадратной версии.",
         url="https://github.com/DNFDEVS/medeo-font",
         license="OFL 1.1"),
    dict(key="terminus", src="terminus_TerminusTTF-4.49.3.ttf", out="Terminus.ttf",
         title="Terminus", style="терминальный, моноширинный",
         note="Легендарный терминальный шрифт, моноширинный, с очень чистыми формами. "
              "Самый читаемый на 800×600 из набора; выглядит «пиксельно», но без игривости.",
         url="https://files.ax86.net/terminus-ttf/",
         license="OFL 1.1"),
]

CYR = set(range(0x0410, 0x0450)) | {0x0401, 0x0451}
PUNCT = "«»„“”–—-…№"


def load(path, size):
    with open(path, "rb") as fh:
        return ImageFont.truetype(io.BytesIO(fh.read()), size)


def bit(img):
    return img.convert("L").point(lambda v: 0 if v < 128 else 255).convert("1")


def subset_font(src, dst):
    opts = subset.Options()
    opts.name_IDs = ["*"]
    opts.name_legacy = True
    opts.name_languages = ["*"]
    opts.notdef_outline = True
    opts.recalc_bounds = True
    opts.recalc_timestamp = False
    opts.canonical_order = True
    opts.layout_features = ["*"]
    opts.glyph_names = False
    opts.drop_tables += ["FFTM", "DSIG"]
    font = subset.load_font(src, opts)
    sub = subset.Subsetter(options=opts)
    sub.populate(unicodes=UNICODES)
    sub.subset(font)
    subset.save_font(font, dst, opts)


def inspect(path):
    f = TTFont(path, lazy=True)
    cmap = f.getBestCmap()
    out = {
        "bytes": os.path.getsize(path),
        "glyphs": f["maxp"].numGlyphs,
        "upem": f["head"].unitsPerEm,
        "cyr": len(CYR & set(cmap)),
        "cyr_missing": "".join(chr(c) for c in sorted(CYR - set(cmap))),
        "punct_missing": "".join(ch for ch in PUNCT if ord(ch) not in cmap),
        "family": f["name"].getDebugName(1),
        "subfamily": f["name"].getDebugName(2),
        "fsType": f["OS/2"].fsType if "OS/2" in f else None,
        "sha256": hashlib.sha256(open(path, "rb").read()).hexdigest(),
    }
    f.close()
    return out


def fit(draw, text, font, maxw):
    if draw.textlength(text, font=font) <= maxw:
        return text
    while text and draw.textlength(text + "…", font=font) > maxw:
        text = text[:-1]
    return text + "…"


def render_sheet(items, path, width=1240):
    pad_x, pad_top, left = 26, 52, 224
    head = load("C:/Windows/Fonts/segoeui.ttf", 15)
    name_f = load("C:/Windows/Fonts/segoeuib.ttf", 15)
    meta_f = load("C:/Windows/Fonts/segoeui.ttf", 12)
    row_h = 128
    img = Image.new("L", (width, pad_top + row_h * len(items) + 10), 255)
    d = ImageDraw.Draw(img)
    sd = d
    d.text((pad_x, 16), "Пиксельные шрифты для пробы · кириллица + латиница · 16 и 24 px",
           font=head, fill=90)
    d.line((pad_x, 40, width - pad_x, 40), fill=150)
    y = pad_top
    for it in items:
        f16 = load(it["path"], 16)
        f24 = load(it["path"], 24)
        d.text((pad_x, y + 4), it["title"], font=name_f, fill=0)
        d.text((pad_x, y + 26), f'{it["kb"]:.0f} КБ · compact {it["compact_kb"]:.0f} КБ', font=meta_f, fill=110)
        d.text((pad_x, y + 42), f'{it["glyphs"]} глифов', font=meta_f, fill=110)
        x = pad_x + left
        d.line((x - 16, y, x - 16, y + row_h - 26), fill=210)
        avail = width - x - pad_x
        sd.text((x, y + 2), fit(sd, PANG, f16, avail), font=f16, fill=0)
        sd.text((x, y + 30), fit(sd, ALPH, f16, avail), font=f16, fill=0)
        sd.text((x, y + 62), fit(sd, "Съешь ещё этих мягких булок — 0123456789", f24, avail), font=f24, fill=0)
        d.line((pad_x, y + row_h - 18, width - pad_x, y + row_h - 18), fill=232)
        y += row_h
    img.save(path)
    print("sheet:", path)


def wrap(draw, text, font, maxw):
    words, line, lines = text.split(), "", []
    for w in words:
        probe = (line + " " + w).strip()
        if draw.textlength(probe, font=font) <= maxw:
            line = probe
        else:
            lines.append(line)
            line = w
    lines.append(line)
    return lines


def render_page(path, out, size=22, w=800, h=600):
    f = load(path, size)
    title = load(path, 30)
    small = load(path, 13)
    img = Image.new("L", (w, h), 255)
    d = ImageDraw.Draw(img)
    d.text((30, 22), "Глава 1", font=title, fill=0)
    y = 78
    for ln in wrap(d, PARA, f, w - 60):
        d.text((30, y), ln, font=f, fill=0)
        y += int(size * 1.5)
    d.text((30, h - 28), "стр. 12 / 240", font=small, fill=0)
    bit(img).save(out)
    print("page:", out)


HTML_HEAD = """<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Пиксельные шрифты — проба</title>
<style>
  :root { --ink:#111; --paper:#f6f4ee; --muted:#6b675f; --line:#d8d3c6; }
  * { box-sizing: border-box; }
  body { margin:0; background:var(--paper); color:var(--ink);
         font-family: ui-sans-serif, "Segoe UI", Roboto, Arial, sans-serif; }
  header { max-width:1100px; margin:0 auto; padding:34px 24px 10px; }
  h1 { font-size:26px; margin:0 0 10px; letter-spacing:-.01em; }
  .lead { color:var(--muted); max-width:72ch; line-height:1.55; font-size:14.5px; margin:0 0 6px; }
  .lead code { background:#e8e3d6; padding:1px 5px; border-radius:4px; font-size:13px; }
  main { max-width:1100px; margin:0 auto; padding:10px 24px 60px; }
  .card { border-top:1px solid var(--line); padding:26px 0 30px; }
  .head { display:flex; flex-wrap:wrap; align-items:baseline; gap:10px 14px; margin-bottom:4px; }
  .name { font-size:18px; font-weight:600; }
  .chip { font-size:12px; color:var(--muted); border:1px solid var(--line);
          border-radius:999px; padding:2px 9px; white-space:nowrap; }
  .note { color:var(--muted); font-size:13.5px; line-height:1.5; max-width:78ch; margin:8px 0 18px; }
  .row { display:flex; align-items:baseline; gap:16px; padding:6px 0; border-bottom:1px dashed #e5e0d3; }
  .row:last-child { border-bottom:0; }
  .px { flex:0 0 52px; color:var(--muted); font-size:11.5px; font-family:ui-monospace,Consolas,monospace; }
  .s { flex:1 1 auto; overflow:hidden; white-space:nowrap; }
  .para { margin-top:14px; max-width:64ch; line-height:1.55; }
  a { color:#2a5b8f; }
  footer { max-width:1100px; margin:0 auto; padding:0 24px 60px; color:var(--muted); font-size:12.5px; line-height:1.6; }
</style>
</head>
<body>
<header>
  <h1>Пиксельные шрифты — проба</h1>
  <p class="lead">Семь начертаний с полной кириллицей, все под OFL 1.1. Ниже — один и тот же текст
  в четырёх кеглях и абзац для оценки чтения. Рядом лежат <code>sheet.png</code> (общий лист),
  <code>page_*.png</code> (макет страницы 800×600 в 1 бит) и папка <code>fonts/compact</code>
  с урезанными версиями для прошивки.</p>
</header>
<main>
"""

HTML_TAIL = """</main>
<footer>
  Шрифты: SIL Open Font License 1.1. Урезанные версии — производные файлы; при публикации
  переименуйте семейство, если у шрифта зарезервировано имя. Полные тексты лицензий — в
  <code>LICENSES.md</code>.
</footer>
</body>
</html>
"""

SAMPLES = [(16, PANG), (20, PANG), (24, PANG), (28, "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ 0123456789")]


def build_html(items, path):
    parts = [HTML_HEAD]
    for it in items:
        b64 = base64.b64encode(open(it["compact_path"], "rb").read()).decode("ascii")
        parts.append(f'<section class="card" style="--f:\'{it["title"]}\'">')
        parts.append('<div class="head">')
        parts.append(f'<span class="name">{it["title"]}</span>')
        parts.append(f'<span class="chip">{it["style"]}</span>')
        parts.append(f'<span class="chip">{it["kb"]:.0f} КБ · compact {it["compact_kb"]:.0f} КБ</span>')
        parts.append(f'<span class="chip">{it["license"]}</span>')
        parts.append("</div>")
        parts.append(f'<p class="note">{it["note"]}</p>')
        parts.append(
            "<style>@font-face{font-family:'F%s';src:url(data:font/ttf;base64,%s) format('truetype');"
            "font-display:block;}</style>" % (it["key"], b64)
        )
        fam = "F" + it["key"]
        for px, text in SAMPLES:
            parts.append(
                f'<div class="row"><span class="px">{px}px</span>'
                f'<span class="s" style="font-family:\'{fam}\';font-size:{px}px">{text}</span></div>'
            )
        parts.append(
            f'<div class="para" style="font-family:\'{fam}\';font-size:20px">'
            + PARA.replace("Иван Ильич, прокуратор Иудеи", "Иван Ильич, прокуратор Иудеи")
            + "</div>"
        )
        if it["cyr_missing"] or it["punct_missing"]:
            miss = []
            if it["cyr_missing"]:
                miss.append("нет букв: " + it["cyr_missing"])
            if it["punct_missing"]:
                miss.append("нет знаков: " + it["punct_missing"])
            parts.append(f'<p class="note" style="margin-top:12px">⚠ {"; ".join(miss)}</p>')
        parts.append("</section>")
    parts.append(HTML_TAIL)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(parts))
    print("html:", path)


def main():
    os.makedirs(COMPACT, exist_ok=True)
    items = []
    for meta in FONTS_LIST:
        src = os.path.join(RAW, meta["src"])
        orig = os.path.join(FONTS, meta["out"])
        shutil.copyfile(src, orig)
        compact = os.path.join(COMPACT, meta["out"])
        subset_font(orig, compact)
        oi, ci = inspect(orig), inspect(compact)
        item = dict(meta)
        item.update(
            path=orig,
            compact_path=compact,
            kb=oi["bytes"] / 1024,
            compact_kb=ci["bytes"] / 1024,
            glyphs=oi["glyphs"],
            compact_glyphs=ci["glyphs"],
            cyr_missing=oi["cyr_missing"],
            punct_missing=oi["punct_missing"],
            fsType=oi["fsType"],
            sha256=oi["sha256"],
            compact_sha256=ci["sha256"],
            meta=f'{oi["bytes"] / 1024:.0f} КБ · {oi["glyphs"]} глифов',
        )
        items.append(item)
        print(f'{meta["key"]:<14} {item["kb"]:>7.1f}K -> {item["compact_kb"]:>6.1f}K  '
              f'cyr_missing={item["cyr_missing"] or "-"} punct_missing={item["punct_missing"] or "-"}')

    render_sheet(items, os.path.join(PREVIEW, "sheet.png"))
    for it in items:
        render_page(it["compact_path"], os.path.join(PREVIEW, f'page_{it["key"]}.png'))
    build_html(items, os.path.join(PREVIEW, "preview.html"))

    manifest = {
        "generated": "2026-12-07",
        "charset": "ASCII + Latin-1 + Cyrillic (U+0400-045F) + типографская пунктуация",
        "fonts": [
            {k: it[k] for k in ("key", "title", "style", "note", "url", "license", "kb",
                                "compact_kb", "glyphs", "compact_glyphs", "cyr_missing",
                                "punct_missing", "fsType", "sha256", "compact_sha256")}
            for it in items
        ],
    }
    with open(os.path.join(ROOT, "manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
    print("manifest written")
    return items


if __name__ == "__main__":
    main()


