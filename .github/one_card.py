# -*- coding: utf-8 -*-
"""MATCH VISION: ONE CARD EVERYWHERE (Philip 28 Dec 2026, his final pictures FINAL 1, FINAL 2 and 13).

Every post is 1080 x 1080 with the same row: number or tick on the left, the two badges on top of each other, the pick on ONE
line, 'Home vs Away' under it (never a score), the odds on the right.
  before()   before the games: the slanted name, the day, the rows, the total odds in the card's own colour (Banker and Single
             lime, Telegram Bonus blue, VIP gold)
  vip_won()  every VIP result, won, a part won or lost (28 Dec: 'use our old style', no ash card): black top, gold crown and name, green line, white WON box, full green box at the bottom
  won()      Banker / Single / Telegram Bonus WON = his old card: coloured bar, big WON, total odds, N IN A ROW, the games in
             their boxes with the coloured edge
Pillow only and nothing of the bot (the drawing pen is won_new.Pen), so the laptop and the cloud draw the very same card.
rows = [(home, away, PICK, odds text, None / True / 'lost' / 'void')]; crest(name) = a picture or None.
"""
import math
import os

from PIL import Image, ImageChops, ImageDraw, ImageFilter

import won_new as N

LIME, GOLD, BLUE, GREEN, WH, DARK = (223, 255, 79), (233, 196, 110), (42, 171, 238), (34, 197, 94), (255, 255, 255), (17, 18, 20)
G1, ASH, FAINT, TOPB = (22, 163, 74), (142, 142, 147), (100, 100, 106), (12, 12, 14)
YEL, GRY = (250, 204, 21), (150, 150, 158)
BLK, SEMI, ITA = N.BLK, N.SEMI, N.ITA
BADGE = 0.9                                           # Philip 28 Dec 21:2x: 'the sizes of the crest is big. Reduce it by 10%'
PICK, PICK1, POST1, TEAM, TEAM1 = 30, 32, 35, 20, 23              # 28 Dec 22:2x, his word: every text has a limit. The biggest pick (2 games and
# more, one game) and the biggest team names, the same on every card; the longer the words, the smaller they get
TEAMS = .76                                           # the team names are never bigger than this part of the pick
SIZE = 540                                            # the card's own units; the picture is 1080 x 1080
DROP = ('fc', 'united', 'utd', 'warriors', 'rovers', 'wanderers', 'athletic', 'albion', 'rangers', 'town', 'city', 'club', 'sc')


def kind_of(title):
    t = str(title or '').upper()
    return 'crown' if t.startswith('VIP') else 'tg' if t.startswith('TELEGRAM') else 'star' if t.startswith('SINGLE') else 'shield'


def _num(o):
    try:
        return float(o)
    except (TypeError, ValueError):
        return 0.0


def total_of(rows):
    """The product of the odds as they were posted ('' when a price is missing)."""
    v = [_num(r[3]) for r in rows]
    return f'{math.prod(v):.2f}' if v and all(v) else ''


def short(pick, home, away):
    """One game with long words: the last common word of a team name goes (Nasarawa United -> Nasarawa), so the words can be big.
    Never when the two names would look the same or too little is left."""
    def cut(n):
        w = str(n).split()
        return ' '.join(w[:-1]) if len(w) > 1 and w[-1].lower() in DROP and len(' '.join(w[:-1])) >= 4 else str(n)
    h, a = cut(home), cut(away)
    if h.lower() == a.lower():
        return pick, home, away
    for n, s in ((home, h), (away, a)):
        if n != s:
            pick = pick.replace(str(n).upper(), s.upper())
    return pick, h, a


def _crown(p, x, y, s, col):
    """The crown of the VIP win: three balls and a foot."""
    K = p.K
    p.d.polygon([((x + a * s) * K, (y + b * s) * K) for a, b in
                 ((.12, .62), (.02, .20), (.30, .46), (.50, .04), (.70, .46), (.98, .20), (.88, .62))], fill=col)
    p.d.rounded_rectangle(((x + .12 * s) * K, (y + .67 * s) * K, (x + .88 * s) * K, (y + .745 * s) * K), radius=.03 * s * K, fill=col)
    r = .055 * s
    for a, b in ((.02, .18), (.5, .03), (.98, .18)):
        p.d.ellipse(((x + a * s - r) * K, (y + b * s - r) * K, (x + a * s + r) * K, (y + b * s + r) * K), fill=col)


def _crown_flat(p, x, cy, s, col):
    y = cy - s * .4
    p.d.polygon([((x + a * s) * p.K, (y + b * s) * p.K) for a, b in
                 ((0, .12), (.25, .42), (.5, 0), (.75, .42), (1, .12), (.9, .8), (.1, .8))], fill=col)


def _cross(p, x, cy, size, col=ASH):
    s = size * .22
    for g in (1, -1):
        p.d.line([((x + size / 2 - s) * p.K, (cy - s * g) * p.K), ((x + size / 2 + s) * p.K, (cy + s * g) * p.K)], fill=col, width=int(3 * p.K))


def _row(p, r, i, y, h, own, winc, pick_col, crest, n):
    """One game of the open rows (before the games, VIP win, lost)."""
    home, away, pick, odds, res = r
    cy, one, x, k = y + h / 2, n == 1, 24, min(1.0, h / 84.0)
    full = (home, away)
    if one:
        pick, home, away = short(pick, home, away)
        one = p.tw(pick, BLK, 21, -.5) <= 283         # very long words: the smaller badges of the other cards, so the words stay big
    tk = 40 if one else 33 * max(.86, k)
    if res is None:
        z = 33 if one else 27 * max(.9, k)
        p.text(x + tk / 2 - p.tw(str(i), BLK, z) / 2, y, h, str(i), BLK, z, own)
    elif res == 'lost':
        _cross(p, x, cy, tk)
    else:
        p.tick(x, cy, tk, N.ASHT if res == 'void' else winc)
    tx, g = x + tk + (11 if one else 14), 2.5
    s = min(70 if one else 44, (h * .84 - g) / 2) * BADGE
    p.crest(crest(full[0]), home, tx, cy - (s + g) / 2, s)
    p.crest(crest(full[1]), away, tx, cy + (s + g) / 2, s)
    tx += s + (13 if one else 15)
    oz = 35 if one else 29 * max(.9, k)
    p.text(516, y, h, odds, BLK, oz, ASH if res == 'lost' else winc if res else pick_col, -.6, right=True)
    mw = 516 - p.tw(odds, BLK, oz, -.6) - 12 - tx
    vs = f'{home} vs {away}'
    ps = p.fit(pick, BLK, (PICK1 if res else POST1) if one else PICK * max(.84, k), -.5, mw)      # the post before the game: bigger (his word)
    ss = min(p.fit(vs, SEMI, TEAM1 if one else TEAM * max(.84, k), 0, mw), ps * TEAMS)
    a, b = ps * 1.25, ss * 1.4
    t = cy - (a + b) / 2
    p.text(tx, t, b, vs, SEMI, ss, (90, 90, 96) if res == 'lost' else N.SUB)   # S14.480 (Philip 29 Dec): the teams on top, the pick under them
    p.text(tx, t + b, a, pick, BLK, ps, FAINT if res == 'lost' else WH, -.5)


def _rows(p, rows, y0, own, winc, pick_col, crest):
    n, y1 = len(rows), 432
    h = 180 if n == 1 else min(112, (y1 - y0) / n)
    y = y0 + (y1 - y0 - n * h) / 2
    for i, r in enumerate(rows):
        if i:
            p.d.rectangle((24 * p.K, int((y + i * h) * p.K), 516 * p.K, int((y + i * h) * p.K) + p.K), fill=(39, 39, 42))
        _row(p, r, i + 1, y + i * h, h, own, winc, pick_col, crest, n)


SLANT = True                                          # S14.503: the VIP bar with the slanted end (the laptop's Setting VIP CARD BAR sets it)


def slant(im, box, r, x, s, left, right):
    """S14.503 (Philip 31 Dec, his number 2): the bar of a VIP card, dark on the left, the slanted full colour behind the number.
    Everything in pixels: box, corner r, x = the middle of the slanted edge, s = half its lean."""
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    w, h, k = x1 - x0, y1 - y0, 3
    col, m = Image.new('RGB', (w * k, h * k), left), Image.new('L', (w * k, h * k), 0)
    ImageDraw.Draw(col).polygon([((x - x0 + s) * k, -1), (w * k + 1, -1), (w * k + 1, h * k + 1), ((x - x0 - s) * k, h * k + 1)], fill=right)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w * k - 1, h * k - 1), radius=r * k, fill=255)
    im.paste(col.resize((w, h), Image.LANCZOS), (x0, y0), m.resize((w, h), Image.LANCZOS))


def _mv(p):
    p.text(270 - p.tw('MV.', ITA, 22) / 2, 501, 34, 'MV.', ITA, 22, LIME)


def before(title, date, rows, crest, fonts, box=None, lost=False):
    """Before the games (number, odds), or lost=True: the ash card with ticks and crosses. box = (label, value) of the bottom."""
    kind, n = kind_of(title), len(rows)
    top, tc = (GOLD, DARK) if kind == 'crown' else (BLUE, WH) if kind == 'tg' else (LIME, DARK)
    own, winc = top, BLUE if kind == 'tg' else GREEN
    if lost:
        top, tc = (74, 74, 79), (229, 229, 234)
    p, bar, w = N.Pen(SIZE, SIZE, fonts), 90, 398
    K = p.K
    p.d.rectangle((0, 0, SIZE * K, bar * K - 1), fill=N.BAR)
    p.d.rectangle((0, (bar - 3) * K, SIZE * K, bar * K - 1), fill=top)
    p.d.polygon([(0, 0), ((w + 34) * K, 0), (w * K, bar * K - 1), (0, bar * K - 1)], fill=top)
    if kind == 'crown':
        _crown_flat(p, 22, bar / 2, 37, tc)
    elif kind == 'tg':
        p.icon('tg', 20, bar / 2 - 1, 41, top)
    else:
        p.poly(N._path(N.P_STAR if kind == 'star' else N.P_SHIELD), 20, bar / 2 - 20, 40 / 24, tc)
        if kind == 'shield':
            p.stroke([(8.2, 12.3), (10.8, 14.9), (15.8, 9.7)], 20, bar / 2 - 20, 40 / 24, 2.4, top)
    p.text(70, 0, bar - 2, title, BLK, p.fit(title, BLK, 35, -.8, 318), tc, -.8)
    nw = sum(1 for r in rows if r[4] not in (None, 'lost'))
    a, b = (f'{nw}/{n}', 'WON') if lost else (str(n), 'GAME' if n == 1 else 'GAMES')
    m = (w + 14 + SIZE) / 2 - (p.tw(a, BLK, 27, -.5) + 8 + p.tw(b, BLK, 19)) / 2
    e = p.text(m, 0, bar - 2, a, BLK, 27, ASH if lost else own, -.5)
    p.text(e + 8, 1, bar - 2, b, BLK, 19, WH)
    p.text(24, bar + 10, 38, date, BLK, p.fit(date, BLK, 19, 0, 330), ASH)
    if lost:
        t = p.tw('LOST', BLK, 18) + 34
        p.box(516 - t, bar + 10, 516, bar + 48, 19, (58, 58, 63))
        p.text(516 - t + 17, bar + 9, 38, 'LOST', BLK, 18, WH)
    _rows(p, rows, bar + 50, own, winc, BLUE if kind == 'tg' else GOLD, crest)
    lab, val = box or ('TOTAL ODDS', total_of(rows))
    y, h, r, k = 440, 56, 13, 516 - p.tw(val, BLK, 31, -.6) - 46
    p.box(24, y, 516, y + h, r, top)                  # the slanted total: the card's own colour behind the number
    full, cut = Image.new('L', p.im.size, 0), Image.new('L', p.im.size, 0)
    ImageDraw.Draw(full).rounded_rectangle((24 * K, y * K, 516 * K - 1, (y + h) * K - 1), radius=r * K, fill=255)
    ImageDraw.Draw(cut).polygon([(0, 0), ((k + 14) * K, 0), ((k + 14) * K, y * K), ((k - 14) * K, (y + h) * K), (0, (y + h) * K)], fill=255)
    p.im.paste((32, 33, 37), (0, 0), ImageChops.multiply(full, cut))
    p.d = ImageDraw.Draw(p.im)
    p.text(498, y, h, val, BLK, 31, tc, -.6, right=True)
    p.text(42, y, h, lab, BLK, p.fit(lab, BLK, 20.5, -.3, k - 14 - 42 - 8), ASH if lost else WH, -.3)
    _mv(p)
    return p.out()


def vip_won(title, date, rows, crest, fonts, pill='WON', box=None, minus=False):
    """A VIP win, all or a part of the games ('3/5 WON'). minus = the bar in grey (S14.505: only the days on the website)."""
    p, bar = N.Pen(SIZE, SIZE, fonts), 90
    K = p.K
    p.d.rectangle((0, 0, SIZE * K, bar * K - 1), fill=TOPB)
    t = p.tw(pill, BLK, 27, -.5) + 34
    p.box(516 - t, 21, 516, bar - 24, 11, WH)
    p.text(516 - t + 17, 20, bar - 45, pill, BLK, 27, G1, -.5)
    p.d.rectangle((0, (bar - 3) * K, SIZE * K, bar * K - 1), fill=G1)
    _crown(p, 23, 26, 44, GOLD)
    p.text(78, 0, bar - 3, title, BLK, p.fit(title, BLK, 37, -.8, 516 - t - 90), GOLD, -.8)
    p.text(24, bar + 9, 34, date, BLK, 19, ASH)
    _rows(p, rows, bar + (46 if len(rows) > 3 else 44), GREEN, GREEN, GREEN, crest)
    lab, val = box or ('TOTAL ODDS', total_of(rows))
    room = 498 - p.tw(val, BLK, 34, -.6)
    if SLANT:
        slant(p.im, (24 * K, 440 * K, 516 * K, 496 * K), 13 * K, (room - 27) * K, 13 * K, *(((32, 33, 37), (74, 74, 80)) if minus else ((15, 42, 26), G1)))
        p.d = ImageDraw.Draw(p.im)
        room -= 48
    else:
        p.box(24, 440, 516, 496, 13, (20, 83, 45), G1, 1.6)
        room -= 60
    p.text(498, 440, 56, val, BLK, 34, WH, -.6, right=True)
    p.text(42, 440, 56, lab, BLK, p.fit(lab, BLK, 23, -.3, room - (42 if SLANT else 0)), WH, -.3)
    _mv(p)
    return p.out()


def won_title(title):
    t = str(title or '').strip().upper()
    return t if t.endswith(' WON') else t + ' WON'


def _tray(im, F, n, cy, fill, tc):
    """The 'N IN A ROW' box with its glow, right of the big WON."""
    W = im.width
    k = W / 1080.0
    x1, w, h = W - 56 * k, 236 * k, 156 * k
    b = (x1 - w, cy - h / 2, x1, cy + h / 2)
    g = Image.new('RGBA', im.size, (0, 0, 0, 0))
    ImageDraw.Draw(g).rounded_rectangle(b, radius=34 * k, fill=fill + (120,))
    im = Image.alpha_composite(im.convert('RGBA'), g.filter(ImageFilter.GaussianBlur(20 * k))).convert('RGB')
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(b, radius=34 * k, fill=fill)
    d.text((x1 - w / 2, cy - 18 * k), str(n), font=F(86 * k), fill=tc, anchor='mm')
    d.text((x1 - w / 2, cy + 44 * k), 'IN A ROW', font=F(31 * k), fill=tc, anchor='mm')
    return im


def won(rows, title, total, crest, fonts, blue=False, streak=0, date='', mark=None):
    """Banker / Single Of The Day / Telegram Bonus WON: his old card with the new rows. One game = everything in the middle."""
    title, n = won_title(title), max(1, len(rows))
    streak = int(streak or 0) if int(streak or 0) >= 2 else 0
    ac, bar, tc, oc = (BLUE, BLUE, WH, BLUE) if blue else (GREEN, G1, YEL, YEL)
    p = N.Pen(SIZE, SIZE, fonts)
    K, k = p.K, p.K / 2.0                             # k = dots of the big picture per dot of 1080
    gl = Image.new('RGB', (270, 270), (0, 0, 0))      # the soft light behind WON (small, then made big: the same and fast)
    ImageDraw.Draw(gl).ellipse((17, 15, 253, 130), fill=(11, 44, 62) if blue else (52, 59, 11))
    gl = gl.filter(ImageFilter.GaussianBlur(37.5)).resize(p.im.size, Image.BICUBIC)
    im = ImageChops.add(Image.new('RGB', p.im.size, (4, 4, 6)), gl)
    d, W = ImageDraw.Draw(im), im.width

    def F(s):
        return p.f(BLK, s / K)
    d.rectangle((0, 0, W, 118 * k), fill=bar)
    tx = 56
    if blue:
        a, b, s = 44 * k, 30 * k, 60 * k
        d.polygon([(a, b + s * .45), (a + s, b), (a + s * .62, b + s * .95), (a + s * .42, b + s * .62)], fill=WH)
        d.polygon([(a + s * .42, b + s * .62), (a + s, b), (a + s * .48, b + s * .82)], fill=(204, 204, 204))
        tx = 124
    fw = F(50 * k)
    tw = d.textlength('WON', font=fw)
    x0 = W - 116 * k - tw
    z = 58.0
    while z > 22 and d.textlength(title, font=F(z * k)) > x0 - (tx + 30) * k:
        z -= 1
    d.text((tx * k, 59 * k), title, font=F(z * k), fill=WH, anchor='lm')
    d.rounded_rectangle((x0, 24 * k, W - 56 * k, 94 * k), radius=35 * k, fill=WH)
    d.text((x0 + 30 * k + tw / 2, 59 * k), 'WON', font=fw, fill=bar, anchor='mm')
    hx, dy = W / 2 - (120 * k if streak else 0), 79 if n == 1 else 0      # one game: WON, the total and the game stand in the middle
    d.text((hx, (148 + dy) * k), str(date or ''), font=F(24 * k), fill=GRY, anchor='mm')
    d.text((hx, (262 + dy) * k), 'WON', font=F(205 * k), fill=ac, anchor='mm')
    d.text((hx, (412 + dy) * k), f'{_num(total):.2f} TOTAL ODDS', font=F(46 * k), fill=tc, anchor='mm')
    if streak:
        im = _tray(im, F, streak, (262 + dy) * k, BLUE if blue else (201, 222, 64), WH if blue else (0, 0, 0))
    p.im, p.d = im, ImageDraw.Draw(im)
    if mark is not None:
        m = mark.convert('RGBA')
        m = m.resize((int(78 * k), max(1, int(78 * k * m.height / m.width))), Image.LANCZOS)
        p.im.paste(m, (int(W / 2 - m.width / 2), int(1002 * k)), m)
    else:
        _mv(p)
    g = 10 if n < 4 else 6
    h = 160 if n == 1 else (260 - g * (n - 1)) / n
    y0, one, q = 281 if n == 1 else 234, n == 1, min(1.0, h / 100.0)
    tk, s, ps0, ss0, os0 = (36, 56 * BADGE, PICK1, TEAM1, 32) if one else (38 * q, 51 * BADGE * q, PICK * max(.7, q), TEAM * max(.7, q), 34 * max(.7, q))
    for i, (home, away, pick, odds, res) in enumerate(rows):
        yy, hs, as_ = y0 + i * (h + g), home, away
        cy = yy + h / 2
        if one:
            pick, hs, as_ = short(pick, home, away)
        p.box(24, yy, 516, yy + h, 12, (24, 24, 28), (45, 45, 52), 1)
        p.box(24, yy, 30, yy + h, 3, ac)
        x = 41
        p.tick(x, cy, tk, N.ASHT if res == 'void' else ac)
        x += tk + 11
        p.crest(crest(home), home, x, cy - (s + 3) / 2, s)
        p.crest(crest(away), away, x, cy + (s + 3) / 2, s)
        x += s + 13
        p.text(500, yy, h, odds, BLK, os0, oc, -.6, right=True)
        mw = 500 - p.tw(odds, BLK, os0, -.6) - 12 - x
        vs = f'{hs} vs {as_}'
        ps = p.fit(pick, BLK, ps0, -.5, mw)
        ss = min(p.fit(vs, SEMI, ss0, 0, mw), ps * TEAMS)
        a, b = ps * 1.25, ss * 1.4
        t = cy - (a + b) / 2
        p.text(x, t, b, vs, SEMI, ss, N.SUB)               # S14.480: the teams on top, the pick under them
        p.text(x, t + b, a, pick, BLK, ps, WH, -.5)
    return p.out()


def mark_of(*places):
    """The MV mark picture, from the first place that has it."""
    f = next((q for q in places if q and os.path.isfile(q)), None)
    return Image.open(f) if f else None
