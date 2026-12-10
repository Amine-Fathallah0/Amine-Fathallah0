"""One-time asset prep for the profile cards. Already done: rerun it only to change a font or the logo.

    pip install fonttools brotli pillow numpy
    python cards/prepare.py

Fonts: downloads Fraunces and JetBrains Mono from the Google Fonts repo (both SIL Open Font License, no
Reserved Font Names, so subsetting and embedding them is allowed). Fraunces has four variation axes; this
pins three of them (optical size, softness, "wonk") and keeps only weight variable, which makes the file
smaller and makes text widths predictable for draw.py.

Logo: crops assets/logo-dark.png to its frame and turns the black background transparent, so the logo
sits on any dark card without a visible black square.
"""
import io
import urllib.request
from pathlib import Path

import numpy as np
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
GF = 'https://raw.githubusercontent.com/google/fonts/main/ofl/'

FONTS = {
    # output file: (source path in google/fonts, axis values to pin; an axis left out stays variable)
    'Fraunces.woff2': ('fraunces/Fraunces%5BSOFT,WONK,opsz,wght%5D.ttf', {'opsz': 48, 'SOFT': 50, 'WONK': 0}),
    'Fraunces-Italic.woff2': ('fraunces/Fraunces-Italic%5BSOFT,WONK,opsz,wght%5D.ttf', {'opsz': 48, 'SOFT': 50, 'WONK': 1}),
    'JetBrainsMono.woff2': ('jetbrainsmono/JetBrainsMono%5Bwght%5D.ttf', {}),
}
LICENSES = {'OFL-Fraunces.txt': 'fraunces/OFL.txt', 'OFL-JetBrainsMono.txt': 'jetbrainsmono/OFL.txt'}


def fetch(path):
    return urllib.request.urlopen(GF + path, timeout=60).read()


def fonts():
    out = HERE / 'fonts'
    out.mkdir(exist_ok=True)
    for name, (src, pins) in FONTS.items():
        font = TTFont(io.BytesIO(fetch(src)))
        limits = dict(pins)
        if 'wght' in [a.axisTag for a in font['fvar'].axes]:
            limits['wght'] = (300, 800)  # the cards only use weights in this range
        font = instancer.instantiateVariableFont(font, limits)
        font.flavor = 'woff2'
        font.save(out / name)
        print('font', name, (out / name).stat().st_size // 1024, 'KB')
    for name, src in LICENSES.items():
        (out / name).write_bytes(fetch(src))


def logo():
    img = Image.open(ROOT / 'assets' / 'logo-dark.png').convert('RGB')
    rgb = np.asarray(img, dtype=np.float32) / 255
    # The background is pure black, so every pixel is "colour c at opacity a over black": pixel = a * c.
    # The smallest opacity that explains the pixel is its brightest channel; dividing by it gives c back.
    alpha = rgb.max(axis=2, keepdims=True)
    colour = np.where(alpha > 0, rgb / np.maximum(alpha, 1e-6), 0)
    alpha[alpha < 0.03] = 0  # drop the near-black noise around the artwork
    rgba = np.concatenate([colour, alpha], axis=2)
    out = Image.fromarray((rgba * 255).round().astype(np.uint8), 'RGBA')
    out = out.crop((90, 64, 394, 438))  # the frame plus the leaves that reach past it on the left
    out.save(HERE / 'logo.png', optimize=True)
    print('logo', out.size, (HERE / 'logo.png').stat().st_size // 1024, 'KB')


if __name__ == '__main__':
    fonts()
    logo()
