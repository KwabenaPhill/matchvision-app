# -*- coding: utf-8 -*-
"""MATCH VISION: THE NEW WINNING CARD (Philip 27 Dec 2026, confirmed numbers 28, 29, 30).

Banker, Single Of The Day and Telegram Bonus WON in his card shape: the slanted name on the left, "N IN A ROW" (from the 2nd
win) or "2/2 WON" on the right, the day and a WON pill, one straight row per game with the final score, the total odds box.
The odds LOOK as big as the words beside them (his words of 27 Dec 22:51 and 22:57): thin figures need a little more than the same size. Green = won, the Telegram Bonus is Telegram blue, a refunded game = ash tick and ash odds. No foot.
  card()   the Telegram post (1080 wide, as tall as its games) and, square=True, the YouTube post (1080 x 1080)
  scene()  the long video (1920 x 1080) in parts, frame() = one moment of its movement
Pillow only and nothing of the bot, so the laptop (mv_won9) and the cloud (cloud_wins) draw the very same card.
rows = [(home, away, PICK, odds text, True / 'void', score text or '')]; crest(name) = a picture or None.
"""
import os
import re
from PIL import Image, ImageDraw, ImageFont

BG, BAR, WH, GREY, SUB, LINE = (11, 11, 12), (17, 18, 20), (255, 255, 255), (142, 142, 147), (154, 154, 160), (35, 35, 38)
GREEN, TOP, BLUE, LIME, ASHT = (34, 197, 94), (22, 163, 74), (42, 171, 238), (223, 255, 79), (180, 180, 186)
BLK, ITA, BOLD, SEMI = 'InterDisplay-Black.otf', 'InterDisplay-BlackItalic.otf', 'Inter-Bold.otf', 'Inter-SemiBold.otf'
ASC, DESC = 0.96875, 0.2412
P_SHIELD, P_STAR = 'M12 2.5l8 3v6c0 5-3.4 8.6-8 10-4.6-1.4-8-5-8-10v-6z', 'M12 2.6l2.8 5.8 6.3.9-4.6 4.4 1.1 6.3L12 17l-5.6 3 1.1-6.3L2.9 9.3l6.3-.9z'
P_PLANE = ('M5.3 11.7l12-4.6c.6-.2 1.1.1.9 1l-2 9.6c-.2.7-.6.8-1.2.5l-3.1-2.3-1.5 1.4c-.2.2-.3.3-.6.3l.2-3.2 5.8-5.3c.3-.2-.1-.4-.4-.2'
           'l-7.2 4.5-3.1-1c-.7-.2-.7-.7.2-1z')


def _path(s):
    """A small SVG path as points (M L l h v c z)."""
    pts, x, y = [], 0.0, 0.0
    for c, a in re.findall(r'([MLlhvcz])([^MLlhvcz]*)', s):
        n = [float(v) for v in re.findall(r'-?(?:\d+\.\d+|\.\d+|\d+)', a)]
        if c in 'ML':
            for i in range(0, len(n), 2):
                x, y = n[i], n[i + 1]
                pts.append((x, y))
        elif c == 'l':
            for i in range(0, len(n), 2):
                x, y = x + n[i], y + n[i + 1]
                pts.append((x, y))
        elif c == 'h':
            x += n[0]
            pts.append((x, y))
        elif c == 'v':
            y += n[0]
            pts.append((x, y))
        elif c == 'c':
            for i in range(0, len(n), 6):
                a1, b1, a2, b2, a3, b3 = n[i:i + 6]
                for k in range(1, 13):
                    t = k / 12.0
                    u = 1 - t
                    pts.append((x + 3 * u * u * t * a1 + 3 * u * t * t * a2 + t ** 3 * a3,
                                y + 3 * u * u * t * b1 + 3 * u * t * t * b2 + t ** 3 * b3))
                x, y = x + a3, y + b3
    return pts


class Pen:
    """Draws in the card's own units; K dots per unit, made smaller at the end so every edge is smooth."""

    def __init__(self, w, h, fonts, K=4, bg=BG):
        self.K, self.fonts, self.w, self.h, self._c = K, fonts, w, h, {}
        self.im = Image.new('RGB', (int(round(w * K)), int(round(h * K))), bg)
        self.d = ImageDraw.Draw(self.im)

    def f(self, name, size):
        k = (name, round(size * self.K))
        if k not in self._c:
            p = next((os.path.join(self.fonts, n) for n in (name, BLK if name == ITA else SEMI, BLK)
                      if os.path.isfile(os.path.join(self.fonts, n))), None)
            self._c[k] = ImageFont.truetype(p, k[1]) if p else ImageFont.load_default(k[1])
        return self._c[k]

    def tw(self, t, name, size, ls=0.0):
        return self.f(name, size).getlength(t) / self.K + ls * len(t) if t else 0.0

    def fit(self, t, name, size, ls, maxw, low=7.0):
        while size > low and self.tw(t, name, size, ls) > maxw:
            size -= 0.2
        return size

    def text(self, x, top, lh, t, name, size, col, ls=0.0, right=False, fat=0):
        """One line inside a line box (top, lh), like the app draws it. Returns where it ends."""
        F, K = self.f(name, size), self.K
        if right:
            x -= self.tw(t, name, size, ls)
        y = (top + (lh - (ASC + DESC) * size) / 2 + ASC * size) * K
        for i, ch in enumerate(t):
            if ch != ' ':
                self.d.text(((x + ls * i) * K + F.getlength(t[:i + 1]) - F.getlength(ch), y), ch, font=F, fill=col, anchor='ls',
                            stroke_width=fat, stroke_fill=col)
        return x + self.tw(t, name, size, ls)

    def box(self, x0, y0, x1, y1, r, fill, line=None, lw=0):
        K = self.K
        self.d.rounded_rectangle((x0 * K, y0 * K, x1 * K - 1, y1 * K - 1), radius=r * K, fill=fill, outline=line, width=int(round(lw * K)))

    def poly(self, pts, x, y, s, fill):
        self.d.polygon([((x + a * s) * self.K, (y + b * s) * self.K) for a, b in pts], fill=fill)

    def stroke(self, pts, x, y, s, w, fill):
        q = [((x + a * s) * self.K, (y + b * s) * self.K) for a, b in pts]
        r = w * s * self.K / 2
        self.d.line(q, fill=fill, width=int(round(r * 2)), joint='curve')
        for a, b in (q[0], q[-1]):
            self.d.ellipse((a - r, b - r, a + r, b + r), fill=fill)

    def tick(self, x, cy, size, fill):
        s = size / 24.0
        self.d.ellipse((x * self.K, (cy - size / 2) * self.K, (x + size) * self.K, (cy + size / 2) * self.K), fill=fill)
        self.stroke([(6.8, 12.4), (10.3, 15.9), (17.3, 8.6)], x, cy - size / 2, s, 2.6, WH)

    def crest(self, pic, name, x, cy, size):
        K = self.K
        if pic is None:                               # no crest: a round badge with the team's first letters
            self.box(x, cy - size / 2, x + size, cy + size / 2, size / 2, (38, 38, 43))
            ini = ''.join(w[0] for w in str(name).split()[:3]).upper()
            self.text(x + size / 2 - self.tw(ini, BLK, size * .36) / 2, cy - size / 2, size, ini, BLK, size * .36, WH)
            return
        c = pic.convert('RGBA')
        k = size * K / max(c.size)
        c = c.resize((max(1, round(c.width * k)), max(1, round(c.height * k))), Image.LANCZOS)
        self.im.paste(c, (round((x + size / 2) * K - c.width / 2), round(cy * K - c.height / 2)), c)

    def icon(self, kind, x, cy, size, top):
        s, y = size / 24.0, cy - size / 2
        if kind == 'tg':
            self.d.ellipse((x * self.K, y * self.K, (x + size) * self.K, (y + size) * self.K), fill=WH)
            self.poly(_path(P_PLANE), x, y, s, top)
        elif kind == 'star':
            self.poly(_path(P_STAR), x, y, s, WH)
        else:
            self.poly(_path(P_SHIELD), x, y, s, WH)
            self.stroke([(8.2, 12.3), (10.8, 14.9), (15.8, 9.7)], x, y, s, 2.4, top)

    def out(self, k=2):
        return self.im.resize((self.im.width // k, self.im.height // k), Image.LANCZOS)


def _look(blue):
    return dict(c=BLUE, top=BLUE, line=BLUE, box=(11, 36, 51)) if blue else dict(c=GREEN, top=TOP, line=(29, 168, 81), box=(12, 40, 22))


def _kind(title):
    t = str(title or '').upper()
    return 'tg' if t.startswith('TELEGRAM') else 'star' if t.startswith('SINGLE') else 'shield'


def name_of(title):
    """'BANKER WON' -> 'BANKER': the pill says WON."""
    return re.sub(r'\s+WON$', '', str(title or '').strip().upper())


def said(n, streak):
    """The words top right: from the 2nd win in a row how many, else every game won."""
    return (str(int(streak)), 'IN A ROW') if int(streak or 0) >= 2 else (f'{n}/{n}', 'WON')


STACK = True                                          # 5.25.1 (his Style 1): the two badges on top of each other; mv_won10 sets it from CARD CRESTS


def _row(p, r, y, z, L, line):
    """One game. z = the sizes of this card."""
    home, away, pick, odds, mark, score = (list(r) + [''])[:6]
    void = mark == 'void'
    x, W, cy = z['x'], p.w, y + z['h'] / 2
    if line:
        p.d.rectangle((z.get('lx', 0) * p.K, y * p.K, (W - z.get('lx', 0)) * p.K, (y + 1) * p.K - 1), fill=LINE)
    p.tick(x, cy, z['tick'], ASHT if void else L['c'])
    cx = x + z['tick'] + z['gap'] + z['cl']
    if STACK:
        g = z['h'] * 0.05
        s = (z['h'] * 0.86 - g) / 2
        p.crest(z['crest'](home), home, cx, cy - (s + g) / 2, s)
        p.crest(z['crest'](away), away, cx, cy + (s + g) / 2, s)
        tx, right = cx + s + z['gap'] * 1.4 + z['tl'], W - x
    else:
        p.crest(z['crest'](home), home, cx, cy, z['cs'])
        p.crest(z['crest'](away), away, cx + z['cs'] + z['gap'], cy, z['cs'])
        tx, right = cx + 2 * z['cs'] + 2 * z['gap'] + z['tl'], W - x
    if z['os'] and odds:
        p.text(right, cy - z['os'], z['os'] * 2, odds, BLK, z['os'], GREY if void else L['c'], z['ols'], right=True)
        right -= p.tw(odds, BLK, z['os'], z['ols']) + z['gap']
    mw, y0 = right - tx, cy - (z['pl'] + z['sl']) / 2
    ps = p.fit(pick, BLK, z['ps'], z['pls'], mw)
    p.text(tx, y0 + z['sl'], z['pl'], pick, BLK, ps, WH, z['pls'])   # S14.480: under the teams
    a, b = (f'{home} ', f' {away}') if score else (f'{home} vs {away}', '')
    wd = lambda s: p.tw(a, SEMI, s) + p.tw(score, z.get('sf', BOLD), s) + p.tw(b, SEMI, s)
    ss = z['ss']
    while ss > 7 and wd(ss) > mw:
        ss -= 0.2
    e = p.text(tx, y0, z['sl'], a, SEMI, ss, SUB)
    if score:
        e = p.text(e, y0, z['sl'], score, z.get('sf', BOLD), ss, WH, fat=0 if z.get('sf') else 1)
        p.text(e, y0, z['sl'], b, SEMI, ss, SUB)


def card(rows, title, total, crest, fonts, blue=False, streak=0, date='', square=False):
    """The Telegram post, or the square YouTube post."""
    L, n, W = _look(blue), max(1, len(rows)), 540
    nm, kind = name_of(title), _kind(title)
    small = kind != 'shield' or len(nm) > 10
    z = dict(x=24, gap=9, cl=5, tl=8, crest=crest)
    if n == 1:
        # his pick of 27 Dec ("the card looks too big"): small crests beside the pick, the odds on the right, no box
        z.update(h=118, gap=11, cl=0, tl=0, tick=38, cs=38, ps=29, pl=36.25, ss=20, sl=27, os=33, sf=BLK, ols=-.6, pls=-.6) if square else \
            z.update(h=86, gap=12, cl=0, tl=0, tick=34, cs=32, ps=25, pl=31.25, ss=17.5, sl=24, os=28.5, sf=BLK, ols=-.6, pls=-.6)
    elif square and n == 2:
        z.update(h=108, tick=34, cs=48, ps=27, pl=35, ss=19, sl=26, os=31, ols=-.6, pls=-.6)
    else:
        z.update(h=86, tick=34, cs=40, ps=25, pl=31, ss=17.5, sl=24, os=28.5, ols=-.6, pls=-.6)
        if STACK and not square:                      # the rows breathe, the words bigger
            z.update(h=98, ps=28.5, pl=35, ss=19.5, sl=27, os=30)
    if square:
        bar, dt, db, ds, bt, bh, bb, ls = (80, 22, 10, 20, 0, 0, 12, 0) if n == 1 else (80, 20, 14, 20, 14, 82, 15, 27)
        if n > 2:                                     # 3 or more games: lower rows, never off the card
            dt, db, bt, bb = 14, 6, 8, 8
            h = min(86.0, (540 - bar - dt - 42 - db - bt - bh - bb - 44) / n)
            k = min(1.0, h / 70.0)
            z.update({q: z[q] * k for q in ('tick', 'cs', 'ps', 'pl', 'ss', 'sl', 'os')}, h=h)
        H = 540
    else:
        bar, dt, db, ds, bt, bh, bb, ls = (70, 15, 8, 18, 0, 0, 8, 0) if n == 1 else (70, 17, 12, 19, 14, 70, 13, 24)
        H = bar + dt + 42 + db + n * z['h'] + bt + bh + bb + (42 if n == 1 else 46)
    p = Pen(W, H, fonts)
    t0 = 110 if square and n == 1 else 0              # the square single stands in the middle
    # the top: the slanted name, then what was won
    p.d.rectangle((0, t0 * p.K, W * p.K, (t0 + bar) * p.K - 1), fill=BAR)
    p.d.rectangle((0, (t0 + bar - 3) * p.K, W * p.K, (t0 + bar) * p.K - 1), fill=L['top'])
    fs, g, pl, pr = (25, 10, 18, 42 if t0 else 40) if small else (30, 13, 24, 50)
    fs = p.fit(nm, BLK, fs, -.8, 300)
    pw = pl + 33 + g + p.tw(nm, BLK, fs, -.8) + pr
    p.poly([(0, 0), (pw, 0), (pw - (31 if t0 else 28), bar - 3), (0, bar - 3)], 0, t0, 1, L['top'])
    p.icon(kind, pl, t0 + (bar - 3) / 2, 33, L['top'])
    p.text(pl + 33 + g, t0, bar - 3, nm, BLK, fs, WH, -.8)
    a, b = said(n, streak)
    bs = 21 if small else 27
    wa = p.tw(a, BLK, bs, -.6)
    x = pw + (W - pw - (wa + 9 + p.tw(b, BLK, bs, -.6))) / 2
    p.text(x, t0, bar, a, BLK, bs, L['c'], -.6)
    p.text(x + wa + 9, t0, bar, b, BLK, bs, WH, -.6)
    # the day and WON
    y = t0 + bar + dt
    df, dl, fat = (BLK, -.2, 0) if n == 1 else (BOLD, 0, 1)
    p.text(24, y, 42, date, df, ds, GREY, dl, fat=fat)
    wl = 0 if n == 1 else .4
    ww = p.tw('WON', df, 21, wl) + 42
    p.box(W - 24 - ww, y, W - 24, y + 42, 21, L['c'])
    p.text(W - 24 - ww + 21, y, 42, 'WON', df, 21, WH, wl, fat=fat)
    y += 42 + db
    for i, r in enumerate(rows):
        _row(p, r, y + i * z['h'], z, L, i > 0)
    y += n * z['h'] + bt
    if n > 1:
        p.box(24, y, W - 24, y + bh, 13, L['box'], L['line'], 2)
        p.text(46, y, bh, 'TOTAL ODDS', BLK, ls, WH, -.5)
        p.text(W - 46, y, bh, f'{float(total or 0):.2f}', BLK, ls * 1.18, L['c'], -.5, right=True)
    y += bh + bb
    ms = 25 if t0 else 23
    p.text((W - p.tw('MV.', ITA, ms, -1)) / 2, y, ms * 1.21, 'MV.', ITA, ms, LIME, -1)
    return p.out()


def scene(rows, title, total, crest, fonts, blue=False, streak=0, date=''):
    """The parts of the video scene, 1920 x 1080. Every part = (picture, x, y); one colour behind them all, so a part may move."""
    L, n, W, H = _look(blue), max(1, len(rows)), 960, 540
    nm, kind = name_of(title), _kind(title)
    one = n == 1
    dh = 20 + 58 + (14 if one else 6)
    z = dict(x=44, lx=44, gap=14, cl=8, tl=12, crest=crest, tick=50 if one else 48, cs=56 if one else 58, h=124 if one else 106,
             ps=41 if one else 37, ss=24 if one else 23, os=47 if one else 42, sf=BLK, ols=-1, pls=-1)
    room = H - 92 - dh - 126 - (10 if n > 2 else 0)
    if not one and n * z['h'] > room:                 # 3 or more games: lower rows, the same card
        k = room / (n * z['h'])
        z.update({q: z[q] * max(.5, k * 1.12 if k < .9 else 1) for q in ('tick', 'cs', 'ps', 'ss', 'os')}, h=room / n)
    if STACK:                                         # the words get the room of the second badge
        z.update(ps=z['ps'] * 1.1, ss=z['ss'] * 1.1)
    z.update(pl=z['ps'] * 1.2, sl=z['ss'] * 1.3)
    top = (H - 92 - dh - 6 - z['h'] - 10) / 2 if one else 0
    ry = top + 92 + dh + (6 if one else max(0, room - n * z['h']) / 2)
    p = Pen(W, H, fonts)
    P, K = {}, p.K

    def take(name, x0, y0, x1, y1, clear=BG):
        q = [int(round(v)) * 2 for v in (x0, y0, x1, y1)]
        P[name] = (p.im.crop([v * K // 2 for v in q]).resize((q[2] - q[0], q[3] - q[1]), Image.LANCZOS), q[0], q[1])
        p.d.rectangle([v * K // 2 for v in q], fill=clear)
    y = top + 92
    p.text(44, y + 20, 58, date, BLK, 26, GREY, -.4)
    ww = p.tw('WON', BLK, 32) + 64
    p.box(W - 44 - ww, y + 20, W - 44, y + 78, 29, L['c'])
    p.text(W - 44 - ww + 32, y + 20, 58, 'WON', BLK, 32, WH)
    take('pill', W - 44 - ww - 2, y + 18, W - 42, y + 80)
    take('date', 40, y + 18, W - 44 - ww - 4, y + 80)
    for i, r in enumerate(rows):
        _row(p, r, ry + i * z['h'], z, L, i > 0)
        take(f'row{i}', 0, ry + i * z['h'], W, ry + (i + 1) * z['h'])
    if not one:
        by = H - 126
        p.box(44, by, W - 44, by + 92, 19, L['box'], L['line'], 3)
        p.text(77, by, 92, 'TOTAL ODDS', BLK, 38, WH, -.8)
        take('box', 44, by, W - 44, by + 92)
        P['_num'] = (float(total or 0), W - 77, by, 92, L)
    # the bar and its two parts
    p.d.rectangle((0, top * K, W * K, (top + 92) * K - 1), fill=BAR)
    p.d.rectangle((0, (top + 88) * K, W * K, (top + 92) * K - 1), fill=L['top'])
    base = p.im.copy()
    fs = p.fit(nm, BLK, 43, -1.2, 520)
    pw = 44 + 48 + 18 + p.tw(nm, BLK, fs, -1.2) + 76
    p.d.rectangle((0, top * K, W * K, (top + 92) * K), fill=L['top'])
    p.icon(kind, 44, top + 46, 48, L['top'])
    p.text(110, top, 92, nm, BLK, fs, WH, -1.2)
    a = Image.new('L', p.im.size, 0)
    ImageDraw.Draw(a).polygon([(0, top * K), (pw * K, top * K), ((pw - 37) * K, (top + 92) * K), (0, (top + 92) * K)], fill=255)
    pl = p.im.copy()
    pl.putalpha(a)
    q = [0, int(round(top)) * K, int(pw + 1) * K, int(round(top + 92)) * K]
    P['plate'] = (pl.crop(q).resize((q[2] * 2 // K, (q[3] - q[1]) * 2 // K), Image.LANCZOS), 0, q[1] * 2 // K)
    p.d.rectangle((0, top * K, W * K, (top + 88) * K - 1), fill=BAR)
    a, b = said(n, streak)
    bs = 36 if kind == 'tg' else 39
    wb = p.tw(b, BLK, bs, -.8)
    wa = p.tw(a, BLK, bs, -.8)
    x = W - 44 - wb - 13 - wa
    p.text(x, top, 92, a, BLK, bs, L['c'], -.8)
    p.text(x + wa + 13, top, 92, b, BLK, bs, WH, -.8)
    take('streak', x - 4, top + 10, W - 40, top + 82, BAR)
    P['base'] = (base.resize((1920, 1080), Image.LANCZOS), 0, 0)
    P['_n'], P['_fonts'] = n, fonts
    return P


def number(P, v):
    """The total odds of the video box at one moment of its count, on the box's own colour: (picture, x, y)."""
    _t, right, by, bh, L = P['_num']
    p = Pen(260, bh - 10, P['_fonts'], bg=L['box'])
    p.text(256, -5, bh, f'{v:.2f}', BLK, 45, L['c'], -1, right=True)
    return p.out(), int((right - 256) * 2), int((by + 5) * 2)


def times(n, at=None):
    """When each part comes in (seconds)."""
    b0 = 0.7 + n * 0.3
    return {'box': b0, 'num': b0 + .1, 'flash': b0 + 1.0, 'streak': float(at) if at else b0 + .3 if n > 1 else 1.0}


def seconds(n, streak=False):
    """How long until everything stands still."""
    t = times(n)
    return t['flash'] + .6 if n > 1 else t['streak'] + .45


def still(P):
    """The finished scene."""
    im = P['base'][0].convert('RGB').copy()
    for k in ['plate', 'date', 'pill', 'streak'] + [f'row{i}' for i in range(P['_n'])] + (['box'] if 'box' in P else []):
        a, x, y = P[k]
        im.paste(a, (x, y), a if a.mode == 'RGBA' else None)
    if '_num' in P:
        a, x, y = number(P, P['_num'][0])
        im.paste(a, (x, y))
    return im
