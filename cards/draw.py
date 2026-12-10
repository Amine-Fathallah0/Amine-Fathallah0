"""Draws the profile README cards (SVG files) from cards/config.py and live GitHub numbers.

    pip install fonttools brotli
    GH_TOKEN=<token with read:user> python cards/draw.py     real numbers, writes img/
    python cards/draw.py --sample                            made-up numbers, writes preview/ and preview/index.html

Why every card is a self-contained SVG: GitHub shows README images through <img>, and an image can't load
outside fonts, stylesheets or links. So each card carries what it needs: the fonts are cut down to the
letters that card uses and embedded as base64, and so is the logo. CSS animations inside the SVG still play,
but links inside it don't, which is why every clickable thing (a button, a project) is its own file.
"""
import argparse
import base64
import datetime as dt
import html
import io
import json
import os
import random
import re
import subprocess
import sys
import urllib.request
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

import config as C

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
W = 1200   # full-width cards are 1200 units wide; the README scales them with width="100%"
HALF = 580  # half-width cards, two per row at width="49%"
PAD = 52   # margin inside a card
FONTS = {  # class used in the SVG: (file in cards/fonts, family name inside the SVG, style, fallbacks)
    'serif': ('Fraunces.woff2', 'F', 'normal', "Georgia,'Times New Roman',serif"),
    'italic': ('Fraunces-Italic.woff2', 'FI', 'italic', "Georgia,'Times New Roman',serif"),
    'mono': ('JetBrainsMono.woff2', 'M', 'normal', 'ui-monospace,SFMono-Regular,Menlo,Consolas,monospace'),
}
FONT_CSS = ''.join(f".{c}{{font-family:'{fam}',{fb};font-style:{st}}}" for c, (_, fam, st, fb) in FONTS.items())
FADE_CSS = '.in{animation:in .7s cubic-bezier(.2,.8,.2,1) both}@keyframes in{from{opacity:0;transform:translateY(10px)}}'
CALM_CSS = '@media (prefers-reduced-motion:reduce){*{animation:none!important}}'


# ---- text: measuring, wrapping, drawing ----------------------------------------------------------------------

@lru_cache(maxsize=None)
def _metrics(font, weight):
    """Character map and advance widths of one font at one weight (variable fonts get wider as they get bolder)."""
    f = TTFont(HERE / 'fonts' / FONTS[font][0])
    if 'fvar' in f:
        f = instancer.instantiateVariableFont(f, {'wght': weight})
    return f.getBestCmap(), f['hmtx'].metrics, f['head'].unitsPerEm


def width(s, size, font='mono', weight=400):
    """How wide a string is drawn, in SVG units. Ignores kerning, which only makes real text a little narrower."""
    cmap, hmtx, upm = _metrics(font, weight)
    return sum(hmtx[cmap.get(ord(ch), '.notdef')][0] for ch in s) * size / upm


def wrap(s, max_w, size, font='mono', weight=400):
    lines = []
    for word in filter(None, s.split(' ')):  # only plain spaces break: a non-breaking space (\u00a0) glues words
        if lines and width(f'{lines[-1]} {word}', size, font, weight) <= max_w:
            lines[-1] += ' ' + word
        else:
            lines.append(word)
    return lines


def fit(s, max_w, size, font='mono', weight=400):
    """The largest size up to `size` at which s fits in max_w, so a long line in config.py shrinks instead of overflowing."""
    return min(size, round(size * max_w / max(width(s, size, font, weight), 1), 1))


def esc(s):
    return html.escape(str(s), quote=True)


def t(x, y, s, size, font='mono', weight=400, fill=C.TEXT, anchor='start', extra=''):
    return (f'<text x="{x:.1f}" y="{y:.1f}" class="{font}" font-size="{size}" font-weight="{weight}" '
            f'fill="{fill}" text-anchor="{anchor}"{extra}>{esc(s)}</text>')


def fade(content, delay=0):
    return f'<g class="in" style="animation-delay:{delay:.2f}s">{content}</g>'


def chips(items, x0, y0, max_x, size=14, h=32, hot=lambda s: False):
    """Pills laid out left to right, wrapping at max_x. Returns the SVG and the bottom edge."""
    out, x, y, pad = [], x0, y0, size * 1.05
    for s in items:
        cw = width(s, size) + 2 * pad
        if x > x0 and x + cw > max_x:
            x, y = x0, y + h + 10
        on = hot(s)
        out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{cw:.1f}" height="{h}" rx="{h / 2}" '
                   f'fill="{C.ACCENT if on else C.PANEL}" stroke="{C.ACCENT if on else C.LINE}"/>'
                   + t(x + pad, y + h / 2 + size * .36, s, size, fill=C.ON_ACCENT if on else C.SOFT,
                       weight=600 if on else 400))
        x += cw + 10
    return ''.join(out), y + h


# ---- the card shell ----------------------------------------------------------------------------------------------

def svg(w, h, alt, body, css=''):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
            f'viewBox="0 0 {w} {h:.0f}" width="{w}" height="{h:.0f}" role="img" aria-label="{esc(alt)}">'
            f'<style>/*FONTS*/{FONT_CSS}{FADE_CSS}{css}{CALM_CSS}</style>\n{body}\n</svg>\n')


def frame(w, h):
    """Background, outline, and a thin inner frame that repeats the one around the logo."""
    return (f'<rect width="{w}" height="{h:.0f}" rx="18" fill="{C.BG}"/>'
            f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1:.0f}" rx="17.5" fill="none" stroke="{C.LINE}"/>'
            f'<rect x="14.5" y="14.5" width="{w - 29}" height="{h - 29:.0f}" fill="none" stroke="{C.FRAME}" '
            f'stroke-opacity=".2"/>')


def embed_fonts(doc):
    """Swap the /*FONTS*/ marker for @font-face rules holding only the letters this card draws."""
    body = re.sub(r'<style>.*?</style>', '', doc, flags=re.S)
    letters = html.unescape(''.join(re.findall(r'>([^<>]+)<', body))) + ' '
    faces = []
    for cls, (file, fam, style, _) in FONTS.items():
        if not re.search(rf'class="[^"]*\b{cls}\b', body):
            continue
        font = TTFont(HERE / 'fonts' / file, recalcTimestamp=False)  # a fixed timestamp keeps unchanged cards byte-identical
        opts = subset.Options()
        opts.flavor, opts.layout_features, opts.hinting = 'woff2', ['kern'], False
        sub = subset.Subsetter(opts)
        sub.populate(text=letters)
        sub.subset(font)
        buf = io.BytesIO()
        font.save(buf)
        data = base64.b64encode(buf.getvalue()).decode()
        faces.append(f"@font-face{{font-family:'{fam}';src:url(data:font/woff2;base64,{data}) format('woff2');"
                     f"font-weight:300 800;font-style:{style}}}")
    return doc.replace('/*FONTS*/', ''.join(faces))


# ---- hand-made cards -----------------------------------------------------------------------------------------------

def hero():
    h, x0 = 330, 300
    logo = base64.b64encode((HERE / 'logo.png').read_bytes()).decode()
    lh = 276  # logo height; the file is 304 x 374
    body = [frame(W, h),
            fade(f'<image x="36" y="{(h - lh) / 2:.0f}" width="{lh * 304 / 374:.0f}" height="{lh}" '
                 f'xlink:href="data:image/png;base64,{logo}"/>'),
            fade(f'<text x="{x0}" y="132" class="serif" font-size="74" font-weight="600" letter-spacing="-1.5" '
                 f'fill="{C.TEXT}">Hi, I\'m <tspan class="italic" font-weight="500" fill="{C.ACCENT}">'
                 f'{esc(C.NAME)}</tspan></text>', .1)]
    for i, line in enumerate(C.TAGLINE):
        body.append(fade(t(x0 + 2, 184 + i * 34, line, 25, 'serif', 400, C.SOFT), .2 + i * .08))
    x = x0 + 2
    for i, (label, on) in enumerate(C.CHIPS):
        cw = width(label, 15) + 32
        body.append(fade(f'<rect x="{x:.1f}" y="250" width="{cw:.1f}" height="38" rx="19" fill="{C.PANEL}" '
                         f'stroke="{C.ACCENT if on else C.LINE}"/>' + t(x + 16, 274.5, label, 15, fill=C.TEXT),
                         .4 + i * .08))
        x += cw + 12
    # the sticker: one line per entry in STICKER, shrunk if it would run into the name
    name_end = x0 + width("Hi, I'm ", 74, 'serif', 600) + width(C.NAME, 74, 'italic', 500)
    size, room = 16, W - 44 - (name_end + 28)
    sw = max(width(s, size, weight=700) for s in C.STICKER) + 36
    if sw > room:
        size, sw = round(size * (room - 36) / (sw - 36), 1), room
    lh, sh = size * 1.4, len(C.STICKER) * size * 1.4 + 22
    sx, sy = W - 44 - sw, 40
    first = sy + (sh - (len(C.STICKER) - 1) * lh) / 2 + size * .36  # centres the block of lines in the sticker
    body.append(f'<g class="stamp"><g transform="rotate(-3 {sx + sw / 2:.0f} {sy + sh / 2:.0f})">'
                f'<rect x="{sx:.1f}" y="{sy}" width="{sw:.1f}" height="{sh:.1f}" rx="8" fill="{C.ACCENT}"/>'
                + ''.join(t(sx + sw / 2, first + i * lh, s, size, weight=700, fill=C.ON_ACCENT, anchor='middle')
                          for i, s in enumerate(C.STICKER)) + '</g></g>')
    css = ('.stamp{transform-box:fill-box;transform-origin:center;'
           'animation:stamp .6s cubic-bezier(.34,1.56,.64,1) .8s both}'
           '@keyframes stamp{from{opacity:0;transform:rotate(-12deg) scale(.6)}}')
    alt = f"Hi, I'm {C.NAME}. {' '.join(C.TAGLINE)} {' '.join(C.STICKER).capitalize()}."
    return svg(W, h, alt, ''.join(body), css)


def buttons():
    out = {}
    for name, label, small, _, on in C.LINKS:
        bw = 22 + width(label, 17, weight=700) + (14 + width(small, 14) if small else 0) + 22
        fg, bg, sub = (C.ON_ACCENT, C.ACCENT, '#3b4a42') if on else (C.TEXT, C.PANEL, C.MUTED)
        tail = f'<tspan font-weight="400" font-size="14" fill="{sub}" dx="14">{esc(small)}</tspan>' if small else ''
        out[name] = svg(round(bw), 48, f'{label} {small}'.strip(),
                        f'<rect x="1" y="1" width="{bw - 2:.1f}" height="46" rx="11" fill="{bg}" '
                        f'stroke="{C.ACCENT if on else C.LINE}"/>'
                        f'<text x="22" y="30" class="mono" font-size="17" font-weight="700" fill="{fg}">'
                        f'{esc(label)}{tail}</text>')
    return out


def terminal():
    y, rows = 136, []
    for i, (kind, s) in enumerate(C.TERMINAL):
        if kind == '$' and i:
            y += 14
        mark = {'$': ('$', C.ACCENT), '->': ('→', C.DIM), '': ('', '')}[kind]
        row = (t(70, y, mark[0], 18, weight=700, fill=mark[1]) if mark[0] else '') + \
            t(98 if mark[0] else 70, y, s, 18, weight=700 if kind == '$' else 400,
              fill=C.TEXT if kind == '$' else C.SOFT)
        rows.append(f'<g class="ty" style="animation-delay:{.4 + i * .3:.2f}s">{row}</g>')
        y += 34
    rows.append(f'<g class="ty" style="animation-delay:{.4 + len(C.TERMINAL) * .3:.2f}s">'
                + t(70, y + 14, '$', 18, weight=700, fill=C.ACCENT)
                + f'<rect x="98" y="{y - 1}" width="11" height="20" fill="{C.ACCENT}" class="blink"/></g>')
    h = y + 70
    window = (f'<rect x="32" y="32" width="{W - 64}" height="{h - 64}" rx="10" fill="{C.PANEL}" stroke="{C.LINE}"/>'
              f'<circle cx="60" cy="61" r="6" fill="{C.DEEP}"/><circle cx="80" cy="61" r="6" fill="{C.HEAT[2]}"/>'
              f'<circle cx="100" cy="61" r="6" fill="{C.ACCENT}"/>'
              + t(W / 2, 66, C.TERMINAL_TITLE, 15, fill=C.DIM, anchor='middle')
              + f'<line x1="32" y1="90.5" x2="{W - 32}" y2="90.5" stroke="{C.LINE}"/>')
    css = ('.ty{animation:ty .5s steps(20) both}@keyframes ty{from{clip-path:inset(0 100% 0 0)}}'
           '.blink{animation:blink 1.1s steps(1) infinite}@keyframes blink{50%{opacity:0}}')
    alt = ' '.join(s for _, s in C.TERMINAL[1:] if s not in ('cat now.txt', 'cat ask-me-about.txt'))
    return svg(W, h, f'whoami: {alt}', frame(W, h) + window + ''.join(rows), css)


def project_alt(p):
    return f"{p['title']} ({p['where']}): {p['figure'][0]} {p['figure'][1]}. {p['text']} Built with {', '.join(p['tech'])}."


def projects():
    out = {}
    # the featured project: text on the left, its key figure on the right
    p, h = C.PROJECTS[0], 0
    split = 790
    lines = wrap(p['text'], split - PAD - 40, 21, 'serif')
    y_text = 172
    tech, bottom = chips(p['tech'], PAD, y_text + len(lines) * 31 + 6, split - 40, size=15, h=34)
    h = bottom + 54
    fig, cap = p['figure']
    body = [frame(W, h),
            fade(t(PAD, 70, p['where'], fit(p['where'], split - PAD - 40, 16), fill=C.DIM)),
            fade(t(PAD, 124, p['title'], 42, 'serif', 600, extra=letter_spacing(-.8)), .1),
            fade(''.join(t(PAD, y_text + i * 31, s, 21, 'serif', 400, C.SOFT) for i, s in enumerate(lines)), .2),
            fade(tech, .3),
            f'<line x1="{split}.5" y1="48" x2="{split}.5" y2="{h - 48:.0f}" stroke="{C.LINE}"/>',
            t(W - PAD, h - 50, 'repo ↗', 16, fill=C.ACCENT, anchor='end')]
    cap_lines = wrap(cap, W - PAD - split - 60, 16)
    fy = h / 2 + 22 - len(cap_lines) * 12
    body.append(fade(t(W - PAD, fy, fig, 150, 'serif', 500, C.ACCENT, 'end', letter_spacing(-4)), .3))
    body.append(fade(''.join(t(W - PAD, fy + 40 + i * 24, s, 16, fill=C.MUTED, anchor='end')
                             for i, s in enumerate(cap_lines)), .4))
    out[p['name']] = svg(W, h, project_alt(p), ''.join(body))

    # the rest: half-width cards, all the same height so each row lines up
    inner = HALF - 2 * PAD
    drawn = []
    for p in C.PROJECTS[1:]:
        fig, cap = p['figure']
        fw = width(fig, 58, 'serif', 500) - 1.2 * len(fig)
        cap_lines = wrap(cap, inner - fw - 18, 16)
        lines = wrap(p['text'], inner, 21, 'serif')
        y_text = 226
        parts = [fade(t(PAD, 70, p['where'], fit(p['where'], inner - 34, 16), fill=C.DIM)),
                 t(HALF - PAD, 70, '↗', 18, fill=C.ACCENT, anchor='end'),
                 fade(t(PAD, 116, p['title'], 34, 'serif', 600, extra=letter_spacing(-.6)), .1),
                 fade(t(PAD, 180, fig, 58, 'serif', 500, C.ACCENT, extra=letter_spacing(-1.2))
                      + ''.join(t(PAD + fw + 18, 178 - (len(cap_lines) - 1) * 21 + i * 21, s, 16, fill=C.MUTED)
                                for i, s in enumerate(cap_lines)), .2),
                 fade(''.join(t(PAD, y_text + i * 30, s, 21, 'serif', 400, C.SOFT) for i, s in enumerate(lines)), .3)]
        drawn.append((p, parts, y_text + len(lines) * 30 + 4))
    tops = [top for _, _, top in drawn]
    chip_y = max(tops)
    tech_rows = [chips(p['tech'], PAD, chip_y, HALF - PAD, size=15, h=34) for p, _, _ in drawn]
    h = max(b for _, b in tech_rows) + 50
    for (p, parts, _), (tech, _) in zip(drawn, tech_rows):
        out[p['name']] = svg(HALF, h, project_alt(p), frame(HALF, h) + ''.join(parts) + fade(tech, .4))
    return out


def letter_spacing(v):
    return f' letter-spacing="{v}"'


def tiles(n):
    """x positions of n equal tiles across a full-width card."""
    tw = (W - 2 * PAD - (n - 1) * 24) / n
    return [(PAD + i * (tw + 24), tw) for i in range(n)]


def wins():
    top, tw = 108, tiles(3)[0][1]
    details = [wrap(detail, tw - 48, 15) for *_, detail in C.WINS]
    th = 150 + max(map(len, details)) * 21 + 10  # tall enough for the longest detail
    h = top + th + 46
    body = [frame(W, h), fade(t(PAD, 76, 'Wins', 38, 'serif', 600, extra=letter_spacing(-.6)))]
    for i, ((x, tw), (place, suffix, event, _)) in enumerate(zip(tiles(3), C.WINS)):
        body.append(fade(
            f'<rect x="{x:.1f}" y="{top}" width="{tw:.1f}" height="{th}" rx="12" fill="{C.PANEL}" stroke="{C.LINE}"/>'
            f'<text x="{x + 24:.1f}" y="{top + 82}" class="serif" font-size="76" font-weight="500" fill="{C.ACCENT}" '
            f'letter-spacing="-2">{esc(place)}<tspan font-size="30" dy="-36" letter-spacing="0">{esc(suffix)}</tspan></text>'
            + t(x + 24, top + 122, event, 22, 'serif', 600)
            + ''.join(t(x + 24, top + 150 + j * 21, s, 15, fill=C.MUTED) for j, s in enumerate(details[i])),
            .1 + i * .1))
    alt = 'Wins: ' + '; '.join(f'{p}{s}, {e} ({d})' for p, s, e, d in C.WINS) + '.'
    return svg(W, h, alt, ''.join(body))


def setter():
    top, pad = 108, 28
    tw = tiles(2)[0][1]
    inner = tw - 2 * pad
    laid = []
    for s in C.SETTER:
        fig, cap = s['figure']
        fw = width(fig, 56, 'serif', 500) - 1.2 * len(fig)
        laid.append((s, fw, wrap(cap, inner - fw - 18, 15), wrap(s['text'], inner, 19, 'serif')))
    th = 214 + (max(len(lines) for *_, lines in laid) - 1) * 28 + 38  # tall enough for the longest paragraph
    h = top + th + 46
    body = [frame(W, h), fade(t(PAD, 76, 'Problem setter', 38, 'serif', 600, extra=letter_spacing(-.6))),
            fade(t(W - PAD, 74, C.SETTER_NOTE, 21, 'italic', 400, C.MUTED, 'end'), .1)]
    for i, ((x, tw), (s, fw, caps, lines)) in enumerate(zip(tiles(2), laid)):
        x0, fig = x + pad, s['figure'][0]
        pw = width(s['tag'], 14, weight=600) + 26
        body.append(fade(
            f'<rect x="{x:.1f}" y="{top}" width="{tw:.1f}" height="{th}" rx="12" fill="{C.PANEL}" stroke="{C.LINE}"/>'
            f'<rect x="{x0:.1f}" y="{top + 26}" width="{pw:.1f}" height="28" rx="14" fill="{C.ACCENT}"/>'
            + t(x0 + 13, top + 45, s['tag'], 14, weight=600, fill=C.ON_ACCENT)
            + t(x0 + pw + 12, top + 45, s['org'], fit(s['org'], inner - pw - 12, 15), fill=C.DIM)
            + t(x0, top + 100, s['event'], 32, 'serif', 600, extra=letter_spacing(-.5))
            + t(x0, top + 168, fig, 56, 'serif', 500, C.ACCENT, extra=letter_spacing(-1.2))
            + ''.join(t(x0 + fw + 18, top + 166 - (len(caps) - 1) * 20 + j * 20, c, 15, fill=C.MUTED)
                      for j, c in enumerate(caps))
            + ''.join(t(x0, top + 214 + j * 28, line, 19, 'serif', 400, C.SOFT) for j, line in enumerate(lines)),
            .15 + i * .1))
    alt = 'Problem setter: ' + ' '.join(
        f"{s['event']} ({s['tag']}, {s['org']}): {s['figure'][0]} {s['figure'][1]}. {s['text']}" for s in C.SETTER)
    return svg(W, h, alt, ''.join(body))


def stack():
    y, rows, x0 = 112, [], PAD + 190
    for i, (group, items) in enumerate(C.STACK):
        pills, bottom = chips(items, x0, y, W - PAD, size=14.5, h=34, hot=lambda s: s in C.PRIMARY)
        rows.append(fade(t(PAD, y + 22, group, 15, fill=C.DIM, weight=600) + pills, .1 + i * .08))
        y = bottom + 22
    h = y + 30
    alt = 'Stack. ' + ' '.join(f'{g}: {", ".join(items)}.' for g, items in C.STACK)
    return svg(W, h, alt, frame(W, h) + fade(t(PAD, 76, 'Stack', 38, 'serif', 600, extra=letter_spacing(-.6)))
               + ''.join(rows))


# ---- cards drawn from GitHub numbers ---------------------------------------------------------------------------

def calendar_live(login):
    """Every day of the last year with its contribution count, from the GitHub GraphQL API."""
    query = ('query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{'
             'weeks{contributionDays{date contributionCount}}}}}}')
    tokens = [os.environ.get(k, '').strip() for k in ('GH_TOKEN', 'GH_TOKEN_FALLBACK')]
    if not any(tokens):  # on your own computer: borrow the GitHub CLI's login, if it has one
        try:
            tokens = [subprocess.run(['gh', 'auth', 'token'], capture_output=True, text=True).stdout.strip()]
        except FileNotFoundError:
            pass
    tokens = [x for x in tokens if x]
    if not tokens:
        raise RuntimeError('no GitHub token: set GH_TOKEN (a token with read:user), or try the design with --sample')
    for i, token in enumerate(tokens, 1):
        req = urllib.request.Request('https://api.github.com/graphql',
                                     json.dumps({'query': query, 'variables': {'login': login}}).encode(),
                                     {'Authorization': f'bearer {token}', 'User-Agent': 'profile-cards'})
        try:
            data = json.load(urllib.request.urlopen(req, timeout=30))
            user = (data.get('data') or {}).get('user')
            if not user:
                raise RuntimeError(data.get('errors') or 'no such user')
            weeks = user['contributionsCollection']['contributionCalendar']['weeks']
            return [(dt.date.fromisoformat(d['date']), d['contributionCount'])
                    for w in weeks for d in w['contributionDays']]
        except Exception as e:  # an expired token, a rate limit, a GitHub hiccup: try the next one
            print(f'token {i} of {len(tokens)} failed: {e}', file=sys.stderr)
    raise RuntimeError('could not read the contribution calendar with any token')


def calendar_sample(today):
    """A made-up year with quiet and busy spells, for trying designs without a token."""
    rnd, days = random.Random(7), []
    d = today - dt.timedelta(days=364)
    d -= dt.timedelta(days=(d.weekday() + 1) % 7)  # GitHub's calendar starts on a Sunday
    busy = .35
    while d <= today:
        busy = min(.85, max(.05, busy + rnd.uniform(-.09, .09)))
        days.append((d, 0 if rnd.random() > busy else int(rnd.expovariate(.3)) + 1))
        d += dt.timedelta(days=1)
    return days


def fmt(n):
    return f'{n:,}'


def day(d):
    return f'{d.day} {d:%b %Y}'


def span(a, b):
    if a == b:
        return day(a)
    if (a.year, a.month) == (b.year, b.month):
        return f'{a.day}–{b.day} {b:%b %Y}'
    return f'{a.day} {a:%b} – {day(b)}' if a.year == b.year else f'{day(a)} – {day(b)}'


def note(x, s, sample):
    return t(x, 72, 'sample data, not real numbers' if sample else s, 15, fill='#d9a35f' if sample else C.DIM,
             anchor='end', weight=600 if sample else 400)


def stats(days, sample):
    today = days[-1][0]
    year = [(d, n) for d, n in days if d > today - dt.timedelta(days=365)]
    total = sum(n for _, n in year)
    best, run, end = 0, 0, today
    for d, n in year:
        run = run + 1 if n else 0
        if run > best:
            best, end = run, d
    peak_day, peak = max(year, key=lambda x: (x[1], x[0]))
    items = [(fmt(total), '', ['contributions in', 'the last 12 months'], True),
             (str(best), 'days' if best != 1 else 'day',
              ['longest streak,', span(end - dt.timedelta(days=best - 1), end) if best else 'still to come'], False),
             (fmt(peak), '', ['busiest day,', day(peak_day) if peak else 'still to come'], False)]
    h, top, th = 320, 108, 170
    body = [frame(W, h), fade(t(PAD, 76, 'On GitHub', 38, 'serif', 600, extra=letter_spacing(-.6))),
            note(W - PAD, f'redrawn every night · {day(today)}', sample)]
    for i, ((x, tw), (big, unit, small, on)) in enumerate(zip(tiles(3), items)):
        fg, sub, bg = (C.ON_ACCENT, '#3b4a42', C.ACCENT) if on else (C.TEXT, C.MUTED, C.PANEL)
        unit_svg = f'<tspan class="mono" font-size="18" font-weight="400" fill="{sub}" dx="12" letter-spacing="0">{unit}</tspan>' if unit else ''
        body.append(fade(
            f'<rect x="{x:.1f}" y="{top}" width="{tw:.1f}" height="{th}" rx="12" fill="{bg}" '
            f'stroke="{C.ACCENT if on else C.LINE}"/>'
            f'<text x="{x + 24:.1f}" y="{top + 82}" class="serif" font-size="70" font-weight="600" fill="{fg}" '
            f'letter-spacing="-2">{big}{unit_svg}</text>'
            + ''.join(t(x + 24, top + 120 + j * 23, s, 16, fill=sub) for j, s in enumerate(small)), .1 + i * .1))
    alt = (f'On GitHub: {fmt(total)} contributions in the last 12 months, a longest streak of {best} days, '
           f'and {fmt(peak)} contributions on the busiest day.')
    return svg(W, h, alt, ''.join(body))


def heatmap(days, sample):
    cols = defaultdict(list)
    first = days[0][0]
    for d, n in days:
        cols[(d - first).days // 7].append((d, n))
    weeks = [cols[k] for k in sorted(cols)][-26:]
    vals = sorted(n for w in weeks for _, n in w if n)
    cuts = [vals[int(len(vals) * f)] for f in (.25, .5, .75)] if vals else [1, 2, 3]
    x0, y0, step, size = PAD + 50, 132, 40, 36
    cells, labels = [], []
    for ci, w in enumerate(weeks):
        x = x0 + ci * step
        if ci == 0 or w[0][0].month != weeks[ci - 1][0][0].month:
            labels.append((ci, f'{w[-1][0]:%b}' if ci == 0 else f'{w[0][0]:%b}'))
        for d, n in w:
            y = y0 + ((d.weekday() + 1) % 7) * step
            lv = 0 if not n else 1 + sum(n > c for c in cuts)
            ink = C.ON_ACCENT if lv >= 3 else C.TEXT
            cells.append(f'<g class="pop" style="animation-delay:{ci * .025:.3f}s">'
                         f'<rect x="{x}" y="{y}" width="{size}" height="{size}" rx="7" fill="{C.HEAT[lv]}"/>'
                         + (t(x + size / 2, y + size / 2 + 4.5, n, 12.5 if n < 100 else 11, weight=600, fill=ink,
                              anchor='middle') if n else '') + '</g>')
    if len(labels) > 1 and labels[1][0] - labels[0][0] < 3:
        labels.pop(0)  # the first column's month would collide with the next label
    total = sum(n for w in weeks for _, n in w)
    legend = ''.join(f'<rect x="{1004 + k * 22}" y="{y0 + 7 * step + 18}" width="16" height="16" rx="4" fill="{c}"/>'
                     for k, c in enumerate(C.HEAT))
    ly = y0 + 7 * step + 31
    h = ly + 40
    body = [frame(W, h),
            fade(f'<text x="{PAD}" y="80" class="serif" font-size="42" font-weight="600" fill="{C.ACCENT}" '
                 f'letter-spacing="-1">{fmt(total)}<tspan font-size="25" fill="{C.TEXT}" dx="12" letter-spacing="0">'
                 f'contributions in the last 6 months</tspan></text>'),
            note(W - PAD, '', sample) if sample else '',
            ''.join(t(x0 + ci * step, y0 - 14, m, 15, fill=C.MUTED) for ci, m in labels),
            ''.join(t(PAD, y0 + r * step + 23, d, 14, fill=C.DIM) for r, d in ((1, 'Mon'), (3, 'Wed'), (5, 'Fri'))),
            ''.join(cells),
            t(PAD, ly, 'contributions per day', 15, fill=C.DIM),
            t(994, ly, 'less', 15, fill=C.DIM, anchor='end'), legend, t(1116, ly, 'more', 15, fill=C.DIM)]
    css = ('.pop{transform-box:fill-box;transform-origin:center;animation:pop .45s cubic-bezier(.34,1.56,.64,1) both}'
           '@keyframes pop{from{opacity:0;transform:scale(.4)}}')
    return svg(W, h, f'{fmt(total)} contributions in the last 6 months, shown per day.', ''.join(body), css)


def months(days, sample):
    today = days[-1][0]
    per = defaultdict(int)
    for d, n in days:
        per[(d.year, d.month)] += n
    keys, (y, m) = [], (today.year, today.month)
    for _ in range(12):
        keys.append((y, m))
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    keys.reverse()
    done = [k for k in keys if k != keys[-1]]
    best = max(done, key=lambda k: (per[k], k))
    if per[keys[-1]] > per[best]:  # the month in progress already beats every finished one
        best = keys[-1]
    top = max(per[k] for k in keys) or 1
    base, slot = 304, (W - 2 * PAD) / 12
    bars = []
    for i, k in enumerate(keys):
        n, x = per[k], PAD + i * slot
        bh = max(3, 186 * n / top)
        on = k == best and per[k] > 0
        bars.append(
            f'<rect x="{x + slot / 2 - 30:.1f}" y="{base - bh:.1f}" width="60" height="{bh:.1f}" rx="6" '
            f'fill="{C.ACCENT if on else C.HEAT[2]}" class="bar" style="animation-delay:{.1 + i * .06:.2f}s"/>'
            + fade(t(x + slot / 2, base - bh - 10, fmt(n), 16, weight=600, fill=C.ACCENT if on else C.SOFT,
                     anchor='middle'), .5 + i * .06)
            + t(x + slot / 2, base + 27, f'{dt.date(k[0], k[1], 1):%b}', 15, fill=C.MUTED, anchor='middle')
            + (t(x + slot / 2, base + 48, 'so far', 13, fill=C.DIM, anchor='middle') if k == keys[-1] else ''))
    month = f'{dt.date(best[0], best[1], 1):%B}'
    head = (f'<text x="{PAD}" y="80" class="serif" font-size="38" font-weight="600" fill="{C.TEXT}" letter-spacing="-.6">'
            f'Busiest month: <tspan class="italic" font-weight="500" fill="{C.ACCENT}">{month}</tspan>, '
            f'with {fmt(per[best])}{" so far" if best == keys[-1] else ""}</text>') \
        if per[best] else t(PAD, 80, 'Month by month', 38, 'serif', 600)
    h = 394
    css = ('.bar{transform-box:fill-box;transform-origin:bottom;animation:grow .9s cubic-bezier(.2,.8,.2,1) both}'
           '@keyframes grow{from{transform:scaleY(0)}}')
    alt = 'Contributions per month, last 12 months: ' + ', '.join(
        f'{dt.date(k[0], k[1], 1):%b %Y} {per[k]}' for k in keys) + '.'
    return svg(W, h, alt, frame(W, h) + fade(head) + (note(W - PAD, '', sample) if sample else '')
               + f'<line x1="{PAD}" y1="{base}.5" x2="{W - PAD}" y2="{base}.5" stroke="{C.LINE}"/>' + ''.join(bars), css)


# ---- output ----------------------------------------------------------------------------------------------------

def preview_page(out):
    """preview/index.html: the README with its images pointed at preview/, on GitHub's dark and light backgrounds."""
    readme = (ROOT / 'README.md').read_text(encoding='utf-8').replace('src="img/', 'src="')
    (out / 'index.html').write_text(
        '<!doctype html><meta charset="utf-8"><title>Profile preview</title><style>'
        'body{margin:0;background:#0d1117;color:#e6edf3;font:16px/1.5 -apple-system,"Segoe UI",Helvetica,Arial,sans-serif}'
        '@media (prefers-color-scheme:light){body{background:#fff;color:#1f2328}}'
        'main{max-width:868px;margin:24px auto;padding:24px;border:1px solid #30363d;border-radius:6px}'
        'img{max-width:100%}a{color:#4493f8}</style><main>' + readme + '</main>\n', encoding='utf-8')


def main():
    ap = argparse.ArgumentParser(description='Draw the profile README cards.')
    ap.add_argument('--sample', action='store_true', help='made-up numbers, written to preview/ (needs no token)')
    args = ap.parse_args()
    out = ROOT / ('preview' if args.sample else 'img')
    out.mkdir(exist_ok=True)
    cards = {'hero': hero(), **buttons(), 'terminal': terminal(), **projects(), 'wins': wins(), 'setter': setter(),
             'stack': stack()}
    problem = None
    try:
        days = calendar_sample(dt.date.today()) if args.sample else calendar_live(C.LOGIN)
        cards |= {'stats': stats(days, args.sample), 'heatmap': heatmap(days, args.sample),
                  'months': months(days, args.sample)}
    except RuntimeError as e:  # still write the hand-made cards, then fail so the Action run shows red
        problem = e
    for name, doc in cards.items():
        path = out / f'{name}.svg'
        path.write_text(embed_fonts(doc), encoding='utf-8')
        print(f'{path.relative_to(ROOT)}  {path.stat().st_size / 1024:.0f} KB')
    if args.sample:
        preview_page(out)
        print('open preview/index.html')
    if problem:
        sys.exit(f'GitHub cards not redrawn: {problem}')


if __name__ == '__main__':
    main()
