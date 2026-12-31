# -*- coding: utf-8 -*-
"""CLOUD WIN TICKETS (Match Vision 3.8) - runs on GitHub, also when the laptop AND the phone are off.

The laptop puts today's matches in cloud/<date>.json ("wins"). Every few minutes this looks at ESPN's free scoreboard.
When a match is over and ALL 3 predictions won, it draws the win ticket (Philip's old card style) and posts it on the
Telegram channel with his caption. The laptop goes first when it is on (WIN_CLOUD_WAIT minutes after full time); whoever
posts writes "posted", so a ticket never goes out twice. Picks the scoreboard cannot decide (corners, cards) are left
for the laptop. Vision Premium is never in this public file.
"""
import os
import re
import json
import html
import datetime
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, 'fonts')
ESPN = 'https://site.api.espn.com/apis/site/v2/sports/soccer/all/scoreboard?dates={}&limit=1000'


# ------------------------------------------------------------------------------------------------ scores
def day_key(ko):
    """147: ESPN lists a game of 00:00 to 05:59 under the day before: '2026-12-27 night' = look in both days."""
    return ko[:10] + (' night' if '00:00' <= ko[11:16] < '06:00' else '')


# 269: ESPN writes women's, youth and reserve games with the men's names; only its league (or the name) says it
OTHER_TEAMS = re.compile(r'women|vrouwen|femen|femin|reina|\bliga f\b|nwsl|ncaaw|\bwsl\b|premi[e\u00e8]re ligue|(northern|usl) super league|'
                         r'frauen|\bu-?(1[5-9]|2[0-3])s?\b|under.?(1[5-9]|2[0-3])|youth|reserve|primavera|premier league 2', re.I)


def other_team(ev, comp, *names):
    s = f"{comp.get('altGameNote') or ''} {str((ev.get('season') or {}).get('slug') or '').replace('-', ' ')} " + ' '.join(str(n) for n in names)
    return bool(OTHER_TEAMS.search(s))


def espn_day(date_iso):
    if date_iso.endswith(' night'):
        d = date_iso[:10]
        y = (datetime.date.fromisoformat(d) - datetime.timedelta(days=1)).isoformat()
        return espn_day(d) + [g for g in espn_day(y) if str(g.get('at') or '')[:10] == d]
    req = urllib.request.Request(ESPN.format(date_iso.replace('-', '')), headers={'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, timeout=30) as r:
        j = json.loads(r.read().decode('utf-8'))
    out = []
    for ev in j.get('events') or []:
        try:
            comp = (ev.get('competitions') or [{}])[0]
            typ = ((comp.get('status') or ev.get('status') or {}).get('type') or {})
            name = str(typ.get('name', ''))
            done = typ.get('state') == 'post' and not re.search(r'POSTPONED|CANCEL|ABANDON|SUSPEND|DELAYED', name, re.I)
            off = bool(re.search(r'POSTPONED|CANCEL|ABANDON|FORFEIT', name, re.I))   # S14.489 (127)
            cs = {c.get('homeAway'): c for c in comp.get('competitors') or []}
            h, a = cs.get('home') or {}, cs.get('away') or {}
            goals = [x for x in comp.get('details') or [] if x.get('scoringPlay') and not x.get('shootout')]

            def gi(v):
                try:
                    return int(float(v))
                except (TypeError, ValueError):
                    return None

            def by(c, last):                          # S14.313 (audit H1-3): ESPN has no half scores, but the minute of every
                return sum(1 for x in goals if str((x.get('team') or {}).get('id')) == str((c.get('team') or {}).get('id')) and   # goal
                           float((x.get('clock') or {}).get('value') or 0) <= last)   # (45+3 = 2700 seconds, 90+5 = 5400)
            full = all(gi(c.get('score')) is not None and by(c, 1e9) == gi(c.get('score')) for c in (h, a))   # the list is whole

            def fh(c):
                ls = c.get('linescores') or []
                return gi(ls[0].get('value')) if ls and isinstance(ls[0], dict) else by(c, 2700) if full else None

            def ninety(c):                            # 3.68: bets are settled on the 90-minute score
                ls = c.get('linescores') or []
                v = [gi(x.get('value')) if isinstance(x, dict) else None for x in ls[:2]]
                return v[0] + v[1] if len(v) == 2 and None not in v else by(c, 5400) if full else None
            et = bool(re.search(r'AET|PEN|EXTRA|SHOOTOUT', name, re.I)) or \
                any(len(c.get('linescores') or []) > 2 for c in (h, a))
            out.append({'id': str(ev.get('id')), 'at': str(ev.get('date') or comp.get('date') or ''), 'home': (h.get('team') or {}).get('displayName', ''),
                        'away': (a.get('team') or {}).get('displayName', ''), 'done': done and (not et or ninety(h) is not None),
                        'gh': ninety(h) if et else gi(h.get('score')), 'ga': ninety(a) if et else gi(a.get('score')),
                        'hh': fh(h), 'ha': fh(a), 'off': off,
                        'other': other_team(ev, comp, (h.get('team') or {}).get('displayName', ''), (a.get('team') or {}).get('displayName', ''))})
        except Exception:
            continue
    return out


STOP = {'fc', 'cf', 'afc', 'sc', 'ac', 'as', 'ssc', 'club', 'de', 'the', 'cd', 'ud', 'rc', 'sv', 'vfl', 'vfb', 'tsg', '1.',
        'fk', 'sk', 'if', 'bk', 'calcio', 'united', 'city', 'real'}


def _toks(name):
    t = re.sub(r'[^a-z0-9 ]', ' ', str(name).lower().replace('ü', 'u').replace('é', 'e').replace('ö', 'o').replace('ç', 'c')
               .replace('ş', 's').replace('ı', 'i').replace('á', 'a').replace('í', 'i'))
    return {w for w in t.split() if len(w) > 2 and w not in STOP} or set(t.split())


def _same(a, b):
    ta, tb = _toks(a), _toks(b)
    return bool(ta & tb) or a.lower() in b.lower() or b.lower() in a.lower()


def find(games, m):
    if m.get('espn'):
        g = next((x for x in games if x['id'] == str(m['espn'])), None)
        if g:
            return g
    mine = bool(OTHER_TEAMS.search(f"{m.get('home')} {m.get('away')} {m.get('league') or ''}"))
    for g in games:
        if g.get('other') and not mine:               # 269: the women's game of the same two clubs is never our game
            continue
        if _same(m['home'], g['home']) and _same(m['away'], g['away']):
            return g
    return None


def table(rule, gh, ga, hh, ha):
    """S14.489 (126): the laptop's own table of a pick ("x" rule): 'w' / 'l' / 'v', None = it cannot say."""
    if not rule or rule.get('t') != 'x':
        return None
    d = ''.join(c * int(n) for c, n in re.findall(r'([a-z?])(\d+)', str(rule.get('d') or '')))
    if rule.get('k') == 1 and len(d) == 100 and gh < 10 and ga < 10:
        r = d[gh * 10 + ga]
    elif rule.get('k') == 2 and len(d) == 900 and None not in (hh, ha) and hh < 5 and ha < 5 and 0 <= gh - hh < 6 and 0 <= ga - ha < 6:
        r = d[((hh * 5 + ha) * 6 + gh - hh) * 6 + ga - ha]
    else:
        return None
    return r if r in 'wlv' else None


def won(rule, gh, ga, hh, ha):
    """True / False / None (cannot decide here) - the same rules as the app and the laptop."""
    if not rule:
        return None
    t = rule.get('t')
    if t == 'g':
        return gh + ga > rule['v'] if rule['o'] == 'o' else gh + ga < rule['v']
    if t == 'g1':
        if hh is None or ha is None:
            return None
        return hh + ha > rule['v'] if rule['o'] == 'o' else hh + ha < rule['v']
    if t == 'btts':
        return (gh > 0 and ga > 0) == bool(rule.get('y'))
    if t == 'draw':
        return gh == ga
    if t == 'win':
        return gh > ga if rule['s'] == 'h' else ga > gh
    if t == 'dc':
        return gh >= ga if rule['s'] == 'h' else ga >= gh
    if t == 'ts':
        return (gh if rule['s'] == 'h' else ga) > rule.get('v', 0.5)
    if t == 'hc':
        return (gh - ga if rule['s'] == 'h' else ga - gh) + rule['v'] > 0
    x = table(rule, gh, ga, hh, ha)
    return None if x is None else x != 'l'             # money back = the slip goes on, like mv_settle


def wonp(p, m, g):
    """3.25: the pick's small rule first; any other kind ("Benfica -1", "win & over 1.5", draw no bet) is read from its
    words with mv_settle (a VOID counts as won: the slip goes on). None = corners or cards: the laptop decides."""
    r = won(p.get('rule'), g['gh'], g['ga'], g['hh'], g['ha'])
    if r is not None:
        return r
    try:
        import mv_settle
        return mv_settle.won_bool(p.get('text') or '', g['gh'], g['ga'], m.get('home') or '', m.get('away') or '',
                                  g.get('hh'), g.get('ha'))
    except Exception:
        return None


def money_back(p, m, g):
    """S14.489 (126, 127): True = this pick is a refund: the game is off, or the money comes back."""
    if g.get('off'):
        return True
    if table(p.get('rule'), g['gh'], g['ga'], g['hh'], g['ha']) == 'v':
        return True
    import mv_settle
    return mv_settle.settle(p.get('text') or '', g['gh'], g['ga'], m.get('home') or '', m.get('away') or '', g.get('hh'), g.get('ha')) == 'void'


def refunds_last(m, g):
    """S14.12: the same match with its money-back picks marked 'void' and put after the won ones (a copy, never the day file)."""
    try:
        ps = [dict(p, void=money_back(p, m, g)) for p in m['picks']]
        return dict(m, picks=sorted(ps, key=lambda p: p['void']))
    except Exception:
        return m


# ------------------------------------------------------------------------------------------------ caption
def caption(m, gh, ga, cs_won, c):
    n = len(m['picks']) + (1 if cs_won else 0)
    lines = []
    one = str(c.get('cs_line') or '').strip() if cs_won else ''
    if one:                                       # 3.17: one line (Philip, 20 Oct)
        lines.append(one.replace('{HOME}', m['home']).replace('{AWAY}', m['away']).replace('{SCORE}', f'{gh}-{ga}'))
    else:
        if cs_won:
            lines += [(c.get('cs_head') or '*CORRECT SCORE WIN · BIG WIN*').replace('💰', '').strip(), '']
        lines.append(f'✅ {m["home"]} {gh}-{ga} {m["away"]}' if cs_won else f'✅ *{m["home"]} {gh}-{ga} {m["away"]}*')
        if cs_won:
            lines.append(f'🎯 *Correct Score: {gh}-{ga}*')
    lines.append('')
    lines += [f'⚪ {p["text"]} (Refund)' if p.get('void') else f'✔️ {p["text"]}' for p in m['picks']]   # S14.12
    lines += ['', str(c.get('end') or '🔥 *{WON} Of {TOTAL} Won*').replace('{WON}', str(n)).replace('{TOTAL}', str(n))]
    if c.get('extra'):
        lines += ['', c['extra']]
    txt = '\n'.join(lines)
    if c.get('bold', True):
        return re.sub(r'\*([^*\n]+)\*', lambda x: f'<b>{x.group(1)}</b>', html.escape(txt, quote=False)), True
    return txt.replace('*', ''), False


# ------------------------------------------------------------------------------------------------ the picture (old card)
# 3.16.2: the card in 4 colours (Philip: "make 3 more different types"). (accent, footer, top tint, frame, row, row edge)
CARD_STYLES = {'lime': ((223, 251, 81), (142, 163, 52), (16, 20, 10), (110, 125, 45), (20, 22, 18), (70, 80, 35)),
               'gold': ((236, 196, 98), (170, 140, 70), (22, 17, 6), (130, 105, 45), (24, 21, 14), (85, 70, 35)),
               'green': ((34, 197, 94), (30, 140, 70), (6, 20, 11), (35, 120, 65), (15, 24, 18), (30, 85, 50)),
               'white': ((245, 245, 245), (160, 160, 160), (20, 20, 22), (120, 120, 125), (24, 24, 26), (80, 80, 85)),
               'blue': ((0, 200, 255), (40, 130, 180), (4, 14, 30), (30, 100, 150), (14, 20, 30), (30, 70, 110))}


def draw(m, gh, ga, cs_won, root, out, fonts=FONTS, brand='MATCH VISION', style='lime'):
    """Philip's old card (the app's share card), short: MV badge, FULL TIME 1-1, the 3 picks with crests and green ticks,
    "3 OF 3 WON · MATCH VISION" at the bottom."""
    from PIL import Image, ImageDraw
    rows = [p['text'] for p in m['picks']] + ([f'CORRECT SCORE {gh}-{ga}'] if cs_won else [])
    W, rh, gap, top = 1080, 165, 22, 265
    H = min(1350, top + len(rows) * (rh + gap) + 178)
    sl = str(style or '').lower()
    dk = next((k for k in DESIGNS if k in sl), None)
    if dk:                                            # 3.16.3: one of the 5 new designs
        return _draw_design(dk, m, gh, ga, cs_won, root, out, fonts, brand)
    key = next((k for k in CARD_STYLES if k in sl), 'lime')
    A, A2, TT, FR, RF, RE = CARD_STYLES[key]
    im = Image.new('RGB', (W, H), (6, 6, 6))
    d = ImageDraw.Draw(im)
    for y in range(H):
        k = y / (H - 1)
        d.line([(0, y), (W, y)], fill=tuple(int(TT[i] + (6 - TT[i]) * k) for i in range(3)))

    def F(name, px):
        from PIL import ImageFont
        for n in ([name] if isinstance(name, str) else name):
            p = os.path.join(fonts, n)
            if os.path.isfile(p):
                return ImageFont.truetype(p, px)
        return ImageFont.load_default()
    BLK, MED, SEMI = ('InterDisplay-Black.otf', 'Inter-Black.otf'), ('Inter-Medium.otf',), ('Inter-SemiBold.otf', 'Inter-Medium.otf')

    def fit(t, name, px, maxw):
        while px > 14 and d.textlength(t, font=F(name, px)) > maxw:
            px -= 2
        return F(name, px)
    d.rounded_rectangle((30, 30, W - 30, H - 30), radius=46, outline=FR, width=4)
    d.ellipse((100, 105, 188, 193), fill=A)
    f = F(BLK, 38)
    d.text((144 - d.textlength('MV', font=f) / 2, 128), 'MV', font=f, fill=(11, 11, 11))
    title = f'{"BIG WIN" if cs_won else "FULL TIME"} {gh}-{ga}'
    d.text((215, 92), title, font=fit(title, BLK, 66, 760), fill=A)
    sub = f'{m["home"]} vs {m["away"]}' + (f' · {m["league"]}' if m.get('league') else '')
    d.text((217, 172), sub, font=fit(sub, MED, 32, 780), fill=(189, 189, 189))

    def crest(path, cx, cy, s, name):
        p = os.path.join(root, path) if path else ''
        if p and os.path.isfile(p):
            c = Image.open(p).convert('RGBA')
            c.thumbnail((s, s))
            im.paste(c, (int(cx + (s - c.width) / 2), int(cy - c.height / 2)), c)
        else:
            d.ellipse((cx, cy - s / 2, cx + s, cy + s / 2), fill=(38, 38, 38))
            ini = ''.join(w[0] for w in str(name).split()[:2]).upper()
            ff = F(BLK, int(s * 0.34))
            d.text((cx + s / 2 - d.textlength(ini, font=ff) / 2, cy - s * 0.2), ini, font=ff, fill=(221, 221, 221))
    for i, r in enumerate(rows):
        is_cs = cs_won and i == len(rows) - 1
        y, X, Wd = top + i * (rh + gap), 70, W - 140
        cy = y + rh / 2
        d.rounded_rectangle((X, y, X + Wd, y + rh), radius=26, fill=RF, outline=RE, width=2)
        d.rounded_rectangle((X, y, X + 10, y + rh), radius=5, fill=(236, 196, 98) if is_cs else A)
        d.ellipse((X + 32, cy - 30, X + 92, cy + 30), fill=(236, 196, 98) if is_cs else A)
        ff = F(BLK, 32)
        num = '★' if is_cs else str(i + 1)
        d.text((X + 62 - d.textlength(num, font=ff) / 2, cy - 20), num, font=ff, fill=(17, 17, 17))
        cs = 78
        crest(m.get('hc'), X + 112, cy, cs, m['home'])
        crest(m.get('ac'), X + 112 + cs + 12, cy, cs, m['away'])
        tx = X + 112 + cs * 2 + 40
        tw = X + Wd - 90 - tx
        t = r if is_cs else str(r).upper()
        d.text((tx, cy + 1), t, font=fit(t, BLK, 40, tw), fill=(236, 196, 98) if is_cs else (255, 255, 255))   # S14.480 (Philip 29 Dec): the teams on top, the pick under them
        vs = f'{m["home"]} vs {m["away"]}'
        d.text((tx, cy - 43), vs, font=fit(vs, MED, 27, tw), fill=(169, 169, 169))
        t2 = X + Wd - 60
        _vd = i < len(m['picks']) and m['picks'][i].get('void')   # S14.12: a refund = the ash tick
        d.ellipse((t2 - 30, cy - 30, t2 + 30, cy + 30), fill=(142, 142, 147) if _vd else (34, 197, 94))
        d.line([(t2 - 13, cy + 1), (t2 - 3, cy + 11), (t2 + 14, cy - 10)], fill=(255, 255, 255), width=7, joint='curve')
    n = len(rows)
    foot = f'{n} OF {n} WON' + (f' · {brand}' if brand else '')
    ff = F(BLK, 30)
    d.text((W / 2 - d.textlength(foot, font=ff) / 2, H - 82), foot, font=ff, fill=A2)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    im.save(out, quality=92)
    return out


# ------------------------------------------------------------------------------------------------ 3.16.3: 5 new designs
# Philip (20 Oct): "make 5 different types, very good ones". WIN TICKET STYLE 6 to 10 (1 to 5 = the card in 5 colours).
DESIGNS = ('scoreboard', 'banner', 'ticket', 'stamp', 'split')


def _font(fonts, names, px):
    from PIL import ImageFont
    for n in names:
        p = os.path.join(fonts, n)
        if os.path.isfile(p):
            return ImageFont.truetype(p, int(px))
    return ImageFont.load_default()


def _draw_design(kind, m, gh, ga, cs_won, root, out, fonts, brand):
    from PIL import Image, ImageDraw, ImageFilter
    BLK, MED = ('InterDisplay-Black.otf', 'Inter-Black.otf'), ('Inter-SemiBold.otf', 'Inter-Medium.otf')
    LIME, GOLD, GREEN, WHITE, BLACK = (223, 251, 81), (236, 196, 98), (34, 197, 94), (255, 255, 255), (8, 8, 8)
    rows = [str(p['text']).upper() for p in m['picks']] + ([f'CORRECT SCORE {gh}-{ga}'] if cs_won else [])
    n = len(rows)
    W = 1080
    rh, gap = 128, 18
    head = {'scoreboard': 560, 'banner': 520, 'ticket': 470, 'stamp': 560, 'split': 470}[kind]
    H = min(1350, head + n * (rh + gap) + 150)
    im = Image.new('RGB', (W, H), BLACK)
    d = ImageDraw.Draw(im, 'RGBA')

    def F(names, px):
        return _font(fonts, names, px)

    def fit(t, names, px, maxw):
        while px > 14 and d.textlength(t, font=F(names, px)) > maxw:
            px -= 2
        return F(names, px)

    def ct(t, y, names, px, fill, maxw=W - 120, cx=W / 2):
        f = fit(t, names, px, maxw)
        d.text((cx - d.textlength(t, font=f) / 2, y), t, font=f, fill=fill)

    def crest(path, cx, cy, s, name, card=False):
        if card:
            d.ellipse((cx - s * 0.62, cy - s * 0.62, cx + s * 0.62, cy + s * 0.62), fill=(255, 255, 255, 235))
        p = os.path.join(root, path) if path else ''
        if p and os.path.isfile(p):
            c = Image.open(p).convert('RGBA')
            c.thumbnail((int(s), int(s)))
            im.paste(c, (int(cx - c.width / 2), int(cy - c.height / 2)), c)
        else:
            d.ellipse((cx - s / 2, cy - s / 2, cx + s / 2, cy + s / 2), fill=(45, 45, 45))
            ini = ''.join(w[0] for w in str(name).split()[:2]).upper()
            ct(ini, cy - s * 0.2, BLK, s * 0.34, (230, 230, 230), s, cx)

    def tick(cx, cy, r, col=GREEN, mark=WHITE):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)
        d.line([(cx - r * 0.45, cy + r * 0.02), (cx - r * 0.12, cy + r * 0.35), (cx + r * 0.48, cy - r * 0.33)],
               fill=mark, width=max(4, int(r * 0.24)), joint='curve')

    def glow(col, box, a=90, blur=140):
        g = Image.new('L', im.size, 0)
        ImageDraw.Draw(g).ellipse(box, fill=a)
        im.paste(Image.new('RGB', im.size, col), (0, 0), g.filter(ImageFilter.GaussianBlur(blur)))

    def pick_rows(y0, x0=70, x1=W - 70, fill=(22, 24, 20, 255), edge=(255, 255, 255, 30), txt=WHITE, bar=None,
                  tick_col=GREEN, mark=WHITE, sub=(165, 165, 165)):
        dd = ImageDraw.Draw(im, 'RGBA')
        for i, r in enumerate(rows):
            y = y0 + i * (rh + gap)
            cy = y + rh / 2
            is_cs = cs_won and i == n - 1
            dd.rounded_rectangle((x0, y, x1, y + rh), radius=26, fill=fill, outline=edge, width=2)
            if bar:
                dd.rounded_rectangle((x0, y, x0 + 12, y + rh), radius=6, fill=GOLD if is_cs else bar)
            tx = x0 + 44
            tw = x1 - tx - 110
            f = fit(r, BLK, 46, tw)
            dd.text((tx, cy - f.size * 0.62), r, font=f, fill=GOLD if is_cs else txt)
            tick(x1 - 62, cy, 32, GOLD if is_cs else tick_col, mark)

    title = f'{"BIG WIN" if cs_won else "FULL TIME"} {gh}-{ga}'
    match = f'{m["home"]} vs {m["away"]}'
    lg = str(m.get('league') or '')
    won = f'{n}/{n} WON'
    foot = (brand or '').upper()
    if kind == 'scoreboard':                          # 6: a scoreboard: big crests, the score in the middle
        glow(LIME, (W * 0.1, -H * 0.15, W * 0.9, H * 0.35), 60)
        d = ImageDraw.Draw(im, 'RGBA')
        if foot:
            f = F(BLK, 30)
            w_ = d.textlength(foot, font=f)
            d.rounded_rectangle((W / 2 - w_ / 2 - 26, 44, W / 2 + w_ / 2 + 26, 96), radius=26, fill=LIME)
            d.text((W / 2 - w_ / 2, 52), foot, font=f, fill=BLACK)
        crest(m.get('hc'), 220, 250, 190, m['home'])
        crest(m.get('ac'), W - 220, 250, 190, m['away'])
        ct(f'{gh} - {ga}', 175, BLK, 150, WHITE, 360)
        ct('FULL TIME' if not cs_won else 'BIG WIN', 140, BLK, 34, LIME, 300)
        ct(m['home'].upper(), 365, BLK, 32, WHITE, 340, 220)
        ct(m['away'].upper(), 365, BLK, 32, WHITE, 340, W - 220)
        if lg:
            ct(lg, 412, MED, 28, (170, 170, 170))
        f = F(BLK, 44)
        w_ = d.textlength(won, font=f)
        d.rounded_rectangle((W / 2 - w_ / 2 - 40, 462, W / 2 + w_ / 2 + 40, 528), radius=33, fill=GREEN)
        d.text((W / 2 - w_ / 2, 470), won, font=f, fill=WHITE)
        pick_rows(head)
    elif kind == 'banner':                            # 7: a lime banner on top: 3 OF 3 WON
        d.rectangle((0, 0, W, 250), fill=LIME)
        ct(f'{n} OF {n} WON', 40, BLK, 120, BLACK)
        ct(title + (f'  ·  {lg}' if lg else ''), 185, BLK, 36, BLACK)
        crest(m.get('hc'), W / 2 - 150, 375, 150, m['home'])
        crest(m.get('ac'), W / 2 + 150, 375, 150, m['away'])
        ct('VS', 350, BLK, 46, LIME, 120)
        ct(match.upper(), 462, BLK, 30, (200, 200, 200))
        pick_rows(head, bar=LIME)
        if foot:
            ct(foot, H - 92, BLK, 34, LIME)
    elif kind == 'ticket':                            # 8: a paper ticket with a WON stamp
        im.paste((14, 14, 16), (0, 0, W, H))
        d = ImageDraw.Draw(im, 'RGBA')
        d.rounded_rectangle((40, 40, W - 40, H - 40), radius=34, fill=(246, 244, 236))
        for y in (300, H - 130):                      # the notches and the torn line
            d.ellipse((14, y - 26, 66, y + 26), fill=(14, 14, 16))
            d.ellipse((W - 66, y - 26, W - 14, y + 26), fill=(14, 14, 16))
            for x in range(90, W - 90, 34):
                d.line([(x, y), (x + 16, y)], fill=(170, 165, 150), width=4)
        ct('WINNING TICKET', 80, BLK, 40, (120, 115, 100))
        ct(title, 128, BLK, 84, (20, 20, 20))
        ct(match + (f' · {lg}' if lg else ''), 232, MED, 30, (90, 90, 90))
        crest(m.get('hc'), 210, 385, 110, m['home'])
        crest(m.get('ac'), 360, 385, 110, m['away'])
        pick_rows(head, x0=90, x1=W - 90, fill=(255, 255, 255, 255), edge=(0, 0, 0, 40), txt=(20, 20, 20))
        st = Image.new('RGBA', (420, 170), (0, 0, 0, 0))
        sd = ImageDraw.Draw(st)
        sd.rounded_rectangle((6, 6, 414, 164), radius=22, outline=GREEN + (230,), width=10)
        fs = _font(fonts, BLK, 96)
        sd.text((210 - sd.textlength('WON', font=fs) / 2, 26), 'WON', font=fs, fill=GREEN + (230,))
        st = st.rotate(-14, expand=True, resample=Image.BICUBIC)
        im.paste(st, (W - st.width - 90, 312), st)
        d = ImageDraw.Draw(im, 'RGBA')
        if foot:
            ct(f'{won} · {foot}', H - 108, BLK, 34, (60, 60, 60))
    elif kind == 'stamp':                             # 9: deep green, a huge WON with a tick
        for y in range(H):
            k = y / H
            d.line([(0, y), (W, y)], fill=(int(4 + 8 * (1 - k)), int(40 + 40 * (1 - k)), int(18 + 14 * (1 - k))))
        glow(GREEN, (W * 0.15, 0, W * 0.85, H * 0.45), 70)
        d = ImageDraw.Draw(im, 'RGBA')
        tick(W / 2 - 230, 175, 70, WHITE, (12, 90, 40))
        f = F(BLK, 190)
        d.text((W / 2 - 140, 70), 'WON', font=f, fill=WHITE)
        ct(f'{title}  ·  {n}/{n} PREDICTIONS', 300, BLK, 40, (210, 255, 220))
        crest(m.get('hc'), W / 2 - 100, 420, 100, m['home'], card=True)
        crest(m.get('ac'), W / 2 + 100, 420, 100, m['away'], card=True)
        ct(match.upper() + (f'  ·  {lg.upper()}' if lg else ''), 495, BLK, 26, (190, 230, 200))
        pick_rows(head, fill=(0, 0, 0, 120), edge=(255, 255, 255, 50), tick_col=WHITE, mark=(12, 120, 50))
        if foot:
            ct(foot, H - 92, BLK, 34, WHITE)
    else:                                             # 10: split: a lime panel on the left
        d.rectangle((0, 0, 300, H), fill=LIME)
        f = F(BLK, 170)
        t = f'{n}/{n}'
        d.text((150 - d.textlength(t, font=f) / 2, H / 2 - 190), t, font=fit(t, BLK, 170, 270), fill=BLACK)
        ct('WON', H / 2 + 10, BLK, 90, BLACK, 270, 150)
        if foot:
            ct(foot, H - 110, BLK, 26, BLACK, 260, 150)
        cx = 300 + (W - 300) / 2
        ct(title, 70, BLK, 80, LIME, W - 380, cx)
        ct(lg or match, 170, MED, 30, (180, 180, 180), W - 380, cx)
        crest(m.get('hc'), cx - 110, 320, 140, m['home'])
        crest(m.get('ac'), cx + 110, 320, 140, m['away'])
        ct('VS', 296, BLK, 40, WHITE, 100, cx)
        ct(match.upper(), 405, BLK, 26, (200, 200, 200), W - 380, cx)
        pick_rows(head, x0=340, x1=W - 40, bar=LIME)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    im.save(out, quality=92)
    return out


# ------------------------------------------------------------------------------------------------ one day
def run(day, now, root, tg, log=print):
    """Posts the wins that are due. Returns True when the day file changed."""
    wins = day.get('wins') or []
    if not wins or day.get('paused') or day.get('win_tickets', True) is False:   # S14.83: the switch stops only these tickets
        return False
    c = day.get('win_caption') or {}
    wait = datetime.timedelta(minutes=int(day.get('win_cloud_wait', 25)))
    games = {}
    dirty = False
    for m in wins:
        if m.get('posted'):
            continue
        try:
            ko = datetime.datetime.fromisoformat(m['ko'])
        except Exception:
            continue
        if now < ko + datetime.timedelta(minutes=105) + wait:
            continue                                   # not over yet, or the laptop still has its turn
        if now > ko + datetime.timedelta(hours=10):
            m['posted'] = 'missed'
            dirty = True
            continue
        d = day_key(m['ko'])
        if d not in games:
            try:
                games[d] = espn_day(d)
            except Exception as ex:
                log(f'ESPN did not answer ({ex}).')
                games[d] = []
        g = find(games[d], m)
        if not g or not g['done'] or g['gh'] is None or g['ga'] is None:
            continue
        res = [wonp(p, m, g) for p in m['picks']]
        cs_won = bool(m.get('score')) and m['score'] == f'{g["gh"]}-{g["ga"]}'
        if day.get('cs_only') and not cs_won:          # 3.25 (Philip): win posts only for a correct score
            m['posted'] = 'not cs'
            dirty = True
            continue
        if any(r is False for r in res) and not (day.get('cs_only') and cs_won):
            m['posted'] = 'lost'
            dirty = True
            continue
        if not res or (not all(r is True for r in res) and not (day.get('cs_only') and cs_won)):
            continue                                   # corners or cards: the laptop decides
        if not all(r is True for r in res):           # S14.305 (audit Q-2): the correct score won: only the picks that surely won
            m2 = dict(m, picks=[p for p, r in zip(m['picks'], res) if r is True])
        else:
            m2 = m
        mr = refunds_last(m2, g)                      # S14.12
        text, is_html = caption(mr, g['gh'], g['ga'], cs_won, c)
        pic = None
        try:
            out = os.path.join(root, 'cloud', 'wins', f'{d}-{m["n"]}.jpg')
            if cs_won:
                if str(c.get('cs_style', '')).startswith('14'):      # 3.39.4: "14  Banker look" in the cloud too (was the old tall card)
                    pic = draw_cs14(m, g['gh'], g['ga'], root, out, look=c.get('cs_look', '2'))
                elif str(c.get('cs_style', '')).startswith('13'):      # 3.31: the wide card (like the laptop)
                    pic = draw_cs_wide(m, g['gh'], g['ga'], root, out)
                elif str(c.get('cs_style', '')).startswith('12'):      # 3.25.8: the lime correct score card
                    _dd = datetime.date.fromisoformat(str(d)[:10])
                    pic = draw_cs_lime(m, g['gh'], g['ga'], root, out, date_label=f'{DAYS[_dd.weekday()]} · {_dd.day} {MONTHS[_dd.month - 1]}')
                else:
                    pic = draw_cs(m2, g['gh'], g['ga'], root, out, style=c.get('cs_style', 'gold'), brand=c.get('brand', 'MATCH VISION'))
            else:
                pic = draw(mr, g['gh'], g['ga'], cs_won, root, out, brand=c.get('brand', 'MATCH VISION'))
        except Exception as ex:
            log(f'Win ticket picture not drawn ({ex}); the text goes alone.')
        try:
            extra = {'parse_mode': 'HTML'} if is_html else {}
            if pic:
                tg('sendPhoto', {'chat_id': day['win_chat'], 'caption': text[:1024], **extra}, {'photo': pic})
            else:
                tg('sendMessage', {'chat_id': day['win_chat'], 'text': text, **extra})
            m['posted'] = 'cloud'
            m['posted_at'] = now.isoformat(timespec='minutes')
            log(f'{m["home"]} vs {m["away"]}: WIN TICKET POSTED by the cloud.')
        except Exception as ex:
            log(f'{m["home"]} vs {m["away"]}: could not post ({ex}). Next run tries again.')
        dirty = True
    return dirty


# ------------------------------------------------------------------------------------------------ 3.8.1: end of day
DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November',
          'December']


def results(day, now, tg, log=print):
    """When every match is over and the laptop did not post the results: one post with every slip that won today."""
    wins = day.get('wins') or []
    if not wins or day.get('paused') or day.get('results_posted') or not day.get('results_on', True):
        return False
    kos = []
    for m in wins:
        try:
            kos.append(datetime.datetime.fromisoformat(m['ko']))
        except Exception:
            pass
    if not kos or now < max(kos) + datetime.timedelta(minutes=105 + int(day.get('results_cloud_wait', 60))):
        return False
    games, won_list, w, n = {}, [], 0, 0
    p23 = [[0, 0], [0, 0]]                               # 5.9.5 #559 (lab look-further, his GO 20 Dec 13:22): Pick 2 / Pick 3
    for m in wins:
        d = day_key(m['ko'])
        if d not in games:
            try:
                games[d] = espn_day(d)
            except Exception as ex:
                log(f'ESPN did not answer ({ex}).')
                return False
        g = find(games[d], m)
        if not g or not g['done'] or g['gh'] is None:
            continue
        res = [wonp(p, m, g) for p in m['picks']]
        for _k in (1, 2):                                # the same Pick 2 / Pick 3 lines as the laptop's results day
            if len(res) > _k and res[_k] is not None:
                p23[_k - 1][1] += 1
                p23[_k - 1][0] += 1 if res[_k] is True else 0
        w += sum(1 for r in res if r is True)
        n += sum(1 for r in res if r is not None)
        if res and all(r is True for r in res):
            won_list.append(f'✅ {m["home"]} {g["gh"]}-{g["ga"]} {m["away"]}')
    bk_line = ''
    bk = day.get('banker') or {}
    if bk.get('games'):                                  # 3.9.1: the 2 odds banker in the results post
        rs = []
        for bg in bk['games']:
            m = next((x for x in wins if x.get('n') == bg.get('n')), None)
            p = next((q for q in (m or {}).get('picks') or [] if q.get('text') == bg.get('text')), None)
            g = find(games.get(m['ko'][:10]) or [], m) if m else None
            rs.append(wonp(p, m, g) if (p and g and g['done']) else None)
        if all(r is True for r in rs) and not str(bk.get('posted') or '').startswith(('cloud', 'laptop')):
            bk_line = f'💰 *{float(bk.get("total") or 0):.2f} Odds Banker WON* ✅'
    if not won_list and not bk_line and not day.get('results_always'):
        day['results_posted'] = 'cloud: no full wins'
        return True
    if not n:
        return False
    dd = datetime.date.fromisoformat(day['date'])
    c = day.get('results_caption') or {}
    head = str(c.get('head') or "🔥 *Today's Winning Slips*")
    end = str(c.get('end') or '📊 *{WON} Of {TOTAL} Predictions Won*').replace('{WON}', str(w)).replace('{TOTAL}', str(n))
    p23_lines = []
    if day.get('p23_on', True) and p23[0][1] and p23[1][1]:   # 5.9.5 #559: when the laptop is off, the cloud's results post
        _w, _n = p23[0][0] + p23[1][0], p23[0][1] + p23[1][1]  # carries the Pick 2 / Pick 3 lines and his slanted line too
        _pc = 100.0 * _w / _n
        _band = 'great' if _pc >= 65 else 'good' if _pc >= 50 else 'tough'
        _opts = (day.get('p23_lines') or {}).get(_band) or []
        p23_lines = ['', f'✔️ {p23[0][0]} Of {p23[0][1]} Pick 2 Won', f'✔️ {p23[1][0]} Of {p23[1][1]} Pick 3 Won']
        if _opts:
            _o = _opts[dd.toordinal() % len(_opts)]
            p23_lines += ['', f'\u00a7I{_o[0]}\u00a7J {_o[1]}']   # slanted (italic) like the laptop
    txt = '\n'.join([head, f'{DAYS[dd.weekday()]} {dd.day} {MONTHS[dd.month - 1]}', ''] + won_list +
                    (['', bk_line] if bk_line else []) + p23_lines + ['', end] +
                    ([f'\n{c["extra"]}'] if c.get('extra') else []))
    try:
        if (day.get('win_caption') or {}).get('bold', True):
            tg('sendMessage', {'chat_id': day['win_chat'], 'parse_mode': 'HTML', 'disable_web_page_preview': 'true',
                               'text': re.sub(r'\*([^*\n]+)\*', lambda x: f'<b>{x.group(1)}</b>', html.escape(txt, quote=False)).replace('\u00a7I', '<i>').replace('\u00a7J', '</i>')})
        else:
            tg('sendMessage', {'chat_id': day['win_chat'], 'text': txt.replace('*', '').replace('\u00a7I', '').replace('\u00a7J', '')})
        day['results_posted'] = 'cloud'
        day['results_posted_at'] = now.isoformat(timespec='minutes')
        log(f'{day["date"]}: END OF DAY RESULTS POSTED by the cloud.')
    except Exception as ex:
        log(f'{day["date"]}: results not posted ({ex}). Next run tries again.')
    return True


# ------------------------------------------------------------------------------------------------ 3.9: correct score win card
CS_STYLES = {'gold': ((236, 196, 98), (29, 22, 7), (7, 6, 5)), 'diamond': ((125, 211, 252), (7, 24, 39), (4, 8, 13)),
             'emerald': ((52, 211, 153), (5, 36, 26), (3, 10, 7)), 'royal': ((192, 132, 252), (26, 12, 43), (7, 4, 12)),
             'fire': ((251, 146, 60), (42, 17, 5), (10, 5, 3))}


def draw_cs(m, gh, ga, root, out, fonts=FONTS, style='gold', brand='MATCH VISION'):
    """CORRECT SCORE WIN - a big VIP-like card: crown, BIG WIN, both crests and the score big, then the picks."""
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    A, B1, B2 = CS_STYLES.get(str(style).split()[-1].lower(), CS_STYLES['gold'])
    picks = [p['text'] for p in m['picks']][:3]
    W = 1080
    H = 640 + len(picks) * 130 + 120
    im = Image.new('RGB', (W, H), B2)
    d = ImageDraw.Draw(im)
    for y in range(H):
        k = y / (H - 1)
        d.line([(0, y), (W, y)], fill=tuple(int(B1[i] + (B2[i] - B1[i]) * k) for i in range(3)))
    glow = Image.new('L', (W, H), 0)
    ImageDraw.Draw(glow).ellipse((W / 2 - 420, 120, W / 2 + 420, 640), fill=90)
    glow = glow.filter(ImageFilter.GaussianBlur(90))
    im.paste(Image.new('RGB', (W, H), A), (0, 0), glow)
    d = ImageDraw.Draw(im)

    def F(names, px):
        for n in names:
            p = os.path.join(fonts, n)
            if os.path.isfile(p):
                return ImageFont.truetype(p, px)
        return ImageFont.load_default()
    BLK, MED = ('InterDisplay-Black.otf', 'Inter-Black.otf'), ('Inter-Medium.otf',)

    def ctext(t, y, f, fill, maxw=W - 160):
        px = f.size if hasattr(f, 'size') else 30
        ff = f
        while px > 14 and d.textlength(t, font=ff) > maxw:
            px -= 2
            ff = F(BLK, px)
        d.text((W / 2 - d.textlength(t, font=ff) / 2, y), t, font=ff, fill=fill)
    d.rounded_rectangle((26, 26, W - 26, H - 26), radius=48, outline=A, width=6)
    d.rounded_rectangle((44, 44, W - 44, H - 44), radius=38, outline=tuple(int(v * .45) for v in A), width=2)
    cx = W / 2
    d.polygon([(cx - 43, 148), (cx - 49, 88), (cx - 21, 116), (cx, 78), (cx + 21, 116), (cx + 49, 88), (cx + 43, 148)], fill=A)
    d.rectangle((cx - 43, 154, cx + 43, 166), fill=A)
    ctext('CORRECT SCORE WIN', 176, F(BLK, 64), A)
    d.rounded_rectangle((cx - 120, 256, cx + 120, 318), radius=31, fill=A)
    ctext('BIG WIN', 266, F(BLK, 36), (17, 17, 17))

    def crest(path, x, name):
        s, cy = 170, 440
        p = os.path.join(root, path) if path else ''
        if p and os.path.isfile(p):
            c = Image.open(p).convert('RGBA')
            c.thumbnail((s, s))
            im.paste(c, (int(x - c.width / 2), int(cy - c.height / 2)), c)
        else:
            d.ellipse((x - s / 2, cy - s / 2, x + s / 2, cy + s / 2), fill=(38, 38, 38))
            ini = ''.join(w[0] for w in str(name).split()[:2]).upper()
            f = F(BLK, 56)
            d.text((x - d.textlength(ini, font=f) / 2, cy - 34), ini, font=f, fill=(221, 221, 221))
        nm = str(name).upper()
        f = F(BLK, 30)
        while d.textlength(nm, font=f) > 280 and f.size > 16:
            f = F(BLK, f.size - 2)
        d.text((x - d.textlength(nm, font=f) / 2, 545), nm, font=f, fill=(255, 255, 255))
    crest(m.get('hc'), 210, m['home'])
    crest(m.get('ac'), W - 210, m['away'])
    sc = f'{gh}-{ga}'
    f = F(BLK, 150)
    d.text((cx - d.textlength(sc, font=f) / 2, 350), sc, font=f, fill=(255, 255, 255))
    f = F(BLK, 24)
    t = 'FULL TIME · PREDICTED RIGHT'
    d.text((cx - d.textlength(t, font=f) / 2, 518), t, font=f, fill=A)
    lg = str(m.get('league') or '')
    if lg:
        f = F(MED, 26)
        d.text((cx - d.textlength(lg, font=f) / 2, 585), lg, font=f, fill=(189, 189, 189))
    for i, pk in enumerate(picks):
        y, X, Wd, rh = 630 + i * 130, 80, W - 160, 112
        cy = y + rh / 2
        d.rounded_rectangle((X, y, X + Wd, y + rh), radius=24, fill=tuple(int(v * .55) + 10 for v in B1),
                            outline=tuple(int(v * .5) for v in A), width=2)
        d.ellipse((X + 24, cy - 26, X + 76, cy + 26), fill=A)
        f = F(BLK, 28)
        d.text((X + 50 - d.textlength(str(i + 1), font=f) / 2, cy - 18), str(i + 1), font=f, fill=(17, 17, 17))
        t = pk.upper()
        f = F(BLK, 36)
        while d.textlength(t, font=f) > Wd - 200 and f.size > 16:
            f = F(BLK, f.size - 2)
        d.text((X + 100, cy - 22), t, font=f, fill=(255, 255, 255))
        t2 = X + Wd - 50
        d.ellipse((t2 - 26, cy - 26, t2 + 26, cy + 26), fill=(34, 197, 94))
        d.line([(t2 - 11, cy + 1), (t2 - 2, cy + 10), (t2 + 12, cy - 9)], fill=(255, 255, 255), width=6, joint='curve')
    n = len(picks) + 1
    foot = f'{n} OF {n} WON' + (f' · {brand}' if brand else '')
    f = F(BLK, 32)
    d.text((cx - d.textlength(foot, font=f) / 2, H - 100), foot, font=f, fill=A)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    im.save(out, quality=92)
    return out


# ------------------------------------------------------------------------------------------------ 3.9.3: banker win at once
def names_team(text, home, away):
    """S14.18: does this pick name one of the two teams?"""
    t = set(re.findall(r'\w+', str(text).lower()))
    return bool(t & (set(re.findall(r'\w{3,}', f'{home} {away}'.lower())) - {'the', 'and', 'over', 'under', 'goals', 'both', 'teams', 'win'}))


def banker_caption(legs, total, c=None):
    """legs: [{home, away, gh, ga, text, odds}]. Bold only the WON line and the total."""
    c = c or {}
    T = f'{float(total or 0):.2f}'
    n = str(len(legs))
    head = str(c.get('banker_head') or '✅ *{ODDS} Odds Banker Won*').replace('{ODDS}', T)
    if '💰' in head and 'BANKER WON' in head:          # 3.17.4: the old head -> Philip's simple style (option 1)
        head = f'✅ *{T} Odds Banker Won*'
    lines = [head, '']
    for g in legs:                                    # 3.17.4 (Philip, 20 Oct): only the picks, simple and clean
        w = g['text']
        if c.get('with_match', True) and g.get('home') and g.get('away') and not names_team(w, g['home'], g['away']):
            w += f' ({g["home"]} vs {g["away"]})'     # S14.18
        lines.append(f'⚪ {w} (Refund)' if g.get('void') else f'✔️ {w}')   # S3.6: refund = ⚪
    end = str(c.get('banker_end') or '🔥 *{WON} Of {TOTAL} Won · Total Odds {ODDS}*')
    if end.strip() == '🔥 *Total Odds {ODDS}*':
        end = '🔥 *{WON} Of {TOTAL} Won · Total Odds {ODDS}*'
    lines += ['', end.replace('{ODDS}', T).replace('{WON}', n).replace('{TOTAL}', n)]
    return '\n'.join(lines)


def to_html(txt):
    return re.sub(r'\*([^*\n]+)\*', lambda x: f'<b>{x.group(1)}</b>', html.escape(txt, quote=False))


def draw_banker(legs, total, date_label, root, out, fonts=FONTS, brand='MATCH VISION'):
    """The old card for the banker: MV badge, 2.00 ODDS BANKER WON, each leg with crests, score and a green tick."""
    from PIL import Image, ImageDraw, ImageFont
    W, rh, gap, top = 1080, 165, 22, 265
    H = min(1350, top + len(legs) * (rh + gap) + 178)
    A, A2 = (236, 196, 98), (156, 130, 64)
    im = Image.new('RGB', (W, H), (6, 6, 6))
    d = ImageDraw.Draw(im)
    for y in range(H):
        k = y / (H - 1)
        d.line([(0, y), (W, y)], fill=(int(21 + (6 - 21) * k), int(18 + (6 - 18) * k), int(10 + (6 - 10) * k)))

    def F(names, px):
        for n in names:
            p = os.path.join(fonts, n)
            if os.path.isfile(p):
                return ImageFont.truetype(p, px)
        return ImageFont.load_default()
    BLK, MED = ('InterDisplay-Black.otf', 'Inter-Black.otf'), ('Inter-Medium.otf',)

    def fit(t, names, px, maxw):
        while px > 14 and d.textlength(t, font=F(names, px)) > maxw:
            px -= 2
        return F(names, px)
    d.rounded_rectangle((30, 30, W - 30, H - 30), radius=46, outline=A, width=4)
    d.ellipse((100, 105, 188, 193), fill=A)
    f = F(BLK, 38)
    d.text((144 - d.textlength('MV', font=f) / 2, 128), 'MV', font=f, fill=(11, 11, 11))
    title = f'{float(total or 0):.2f} ODDS BANKER WON'
    d.text((215, 92), title, font=fit(title, BLK, 62, 780), fill=A)
    d.text((217, 172), date_label, font=fit(date_label, MED, 32, 780), fill=(189, 189, 189))

    def crest(path, cx, cy, s, name):
        p = os.path.join(root, path) if path else ''
        if p and os.path.isfile(p):
            cc = Image.open(p).convert('RGBA')
            cc.thumbnail((s, s))
            im.paste(cc, (int(cx + (s - cc.width) / 2), int(cy - cc.height / 2)), cc)
        else:
            d.ellipse((cx, cy - s / 2, cx + s, cy + s / 2), fill=(38, 38, 38))
    for i, g in enumerate(legs):
        y, X, Wd = top + i * (rh + gap), 70, W - 140
        cy = y + rh / 2
        d.rounded_rectangle((X, y, X + Wd, y + rh), radius=26, fill=(22, 20, 14), outline=(90, 76, 40), width=2)
        d.rounded_rectangle((X, y, X + 10, y + rh), radius=5, fill=A)
        d.ellipse((X + 32, cy - 30, X + 92, cy + 30), fill=A)
        ff = F(BLK, 32)
        d.text((X + 62 - d.textlength(str(i + 1), font=ff) / 2, cy - 20), str(i + 1), font=ff, fill=(17, 17, 17))
        cs = 78
        crest(g.get('hc'), X + 112, cy, cs, g['home'])
        crest(g.get('ac'), X + 112 + cs + 12, cy, cs, g['away'])
        tx = X + 112 + cs * 2 + 40
        tw = X + Wd - 200 - tx
        t = str(g['text']).upper()
        d.text((tx, cy + 1), t, font=fit(t, BLK, 40, tw), fill=(255, 255, 255))   # S14.480
        vs = f'{g["home"]} {g["gh"]}-{g["ga"]} {g["away"]}'
        d.text((tx, cy - 43), vs, font=fit(vs, MED, 27, tw), fill=(169, 169, 169))
        if g.get('odds'):
            o = f'{float(g["odds"]):.2f}'
            fo = F(BLK, 40)
            d.text((X + Wd - 110 - d.textlength(o, font=fo), cy - 24), o, font=fo, fill=A)
        t2 = X + Wd - 50
        d.ellipse((t2 - 28, cy - 28, t2 + 28, cy + 28), fill=(34, 197, 94))
        d.line([(t2 - 12, cy + 1), (t2 - 3, cy + 10), (t2 + 13, cy - 9)], fill=(255, 255, 255), width=7, joint='curve')
    foot = f'TOTAL ODDS {float(total or 0):.2f}' + (f' · {brand}' if brand else '')
    ff = F(BLK, 30)
    d.text((W / 2 - d.textlength(foot, font=ff) / 2, H - 82), foot, font=ff, fill=A2)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    im.save(out, quality=92)
    return out


def draw_banker_ticket(legs, total, date_label, root, out, fonts=FONTS, brand='MATCH VISION'):
    """3.21 (Philip, 22 Oct): the banker win in the SAME look as the normal FULL TIME win card (wide, lime edge, the
    picks on the left, "3/3 WON" on the right) with smaller words than the old gold card."""
    from PIL import Image, ImageDraw, ImageFont
    LIME, WHITE, GREY, GREEN = (223, 251, 81), (255, 255, 255), (170, 170, 178), (34, 197, 94)
    K = 2
    WW, LW, rh, gap, top = 1280, 880, 112, 14, 150
    n = len(legs)
    h = max(470, top + n * (rh + gap) + 20)
    im = Image.new('RGB', (WW * K, h * K), (6, 6, 6))
    d = ImageDraw.Draw(im)
    for y in range(h * K):
        k = y / max(1, h * K - 1)
        d.line([(0, y), (WW * K, y)], fill=(int(16 + (6 - 16) * k), int(20 + (6 - 20) * k), int(10 + (6 - 10) * k)))

    def F(names, px):
        return _font(fonts, names, int(px * K))
    BLK, MED = ('InterDisplay-Black.otf', 'Inter-Black.otf'), ('Inter-Medium.otf', 'Inter-SemiBold.otf')

    def fit(t, names, px, maxw):
        while px > 12 and d.textlength(t, font=F(names, px)) > maxw * K:
            px -= 1
        return F(names, px)

    def ct(t, cx, y, f, fill):
        d.text((cx * K - d.textlength(t, font=f) / 2, y * K), t, font=f, fill=fill)

    def crest(path, cx, cy, s, name):
        p = os.path.join(root, path) if path else ''
        if p and os.path.isfile(p):
            c = Image.open(p).convert('RGBA')
            c.thumbnail((int(s * K), int(s * K)))
            im.paste(c, (int(cx * K - c.width / 2), int(cy * K - c.height / 2)), c)
        else:
            d.ellipse(((cx - s / 2) * K, (cy - s / 2) * K, (cx + s / 2) * K, (cy + s / 2) * K), fill=(45, 45, 48))
            ini = ''.join(w[0] for w in str(name).split()[:2]).upper()
            f = F(BLK, s * 0.32)
            ct(ini, cx, cy - s * 0.2, f, (230, 230, 230))
    d.rounded_rectangle((16 * K, 16 * K, (WW - 16) * K, (h - 16) * K), radius=34 * K, outline=LIME, width=3 * K)
    T = f'{float(total or 0):.2f}'
    title = f'{T} ODDS BANKER WON'
    d.text((56 * K, 40 * K), title, font=fit(title, BLK, 50, LW - 100), fill=LIME)
    d.text((58 * K, 104 * K), date_label, font=fit(date_label, MED, 24, LW - 100), fill=GREY)
    for i, g in enumerate(legs):
        y = top + i * (rh + gap)
        cy = y + rh / 2
        d.rounded_rectangle((40 * K, y * K, LW * K, (y + rh) * K), radius=22 * K, fill=(22, 24, 22), outline=(60, 60, 64),
                            width=2 * K)
        d.rectangle((40 * K, (y + 16) * K, 48 * K, (y + rh - 16) * K), fill=LIME)
        d.ellipse((68 * K, (cy - 22) * K, 112 * K, (cy + 22) * K), fill=LIME)
        ct(str(i + 1), 90, cy - 16, F(BLK, 24), (0, 0, 0))
        crest(g.get('hc'), 160, cy, 54, g['home'])
        crest(g.get('ac'), 214, cy, 54, g['away'])
        d = ImageDraw.Draw(im)
        t = str(g['text']).upper()
        tx = 262
        right = LW - 190
        d.text((tx * K, (y + 59) * K), t, font=fit(t, BLK, 30, right - tx), fill=WHITE)   # S14.480
        vs = f'{g["home"]} {g["gh"]}-{g["ga"]} {g["away"]}'
        d.text(((tx + 1) * K, (y + 24) * K), vs, font=fit(vs, MED, 21, right - tx), fill=GREY)
        if g.get('odds'):
            o = f'{float(g["odds"]):.2f}'
            fo = F(BLK, 30)
            d.text(((LW - 100) * K - d.textlength(o, font=fo), (cy - 19) * K), o, font=fo, fill=LIME)
        tx2 = LW - 56
        d.ellipse(((tx2 - 24) * K, (cy - 24) * K, (tx2 + 24) * K, (cy + 24) * K), fill=GREEN)
        d.line([((tx2 - 10) * K, (cy + 1) * K), ((tx2 - 2) * K, (cy + 9) * K), ((tx2 + 11) * K, (cy - 8) * K)],
               fill=WHITE, width=6 * K, joint='curve')
    rx = LW + (WW - LW) / 2
    pw = WW - LW - 60
    if brand:
        ct(brand, rx, h / 2 - 118, fit(brand, BLK, 32, pw), LIME)
    ct(f'{n}/{n}', rx, h / 2 - 76, F(BLK, 100), WHITE)
    d.rounded_rectangle(((rx - 100) * K, (h / 2 + 50) * K, (rx + 100) * K, (h / 2 + 106) * K), radius=28 * K, fill=LIME)
    ct('WON', rx, h / 2 + 58, F(BLK, 32), (10, 10, 10))
    tt = f'TOTAL ODDS {T}'
    ct(tt, rx, h / 2 + 124, fit(tt, BLK, 22, pw), GREY)
    im = im.resize((WW, h), Image.LANCZOS)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    im.save(out, quality=92)
    return out


def in_a_row(bk, root):
    """S14.288 (Philip 26 Dec 18:14 "Where is the 2 in a row?"): this win + the wins in a row before it, counted by the laptop
    (bk['row']). The day before had no result yet when the laptop wrote this: its own cloud file knows. Not known = no box."""
    n = bk.get('row')
    if n is None:
        return 0
    if bk.get('row_wait'):
        try:
            with open(os.path.join(root, 'cloud', f'{bk["row_wait"]}.json'), encoding='utf-8') as f:
                p = str((json.load(f).get('banker') or {}).get('posted') or '')
        except Exception:
            p = ''
        if p not in ('cloud', 'lost'):
            return 0
        n = n + 1 if p == 'cloud' else 0
    return n + 1 if n else 0


def _maybe(it, now, chat, look, log, what):
    """S14.489 (142): Telegram's answer was lost last time: look on the channel first. 'wait' / 'there' / 'gone' ('' = no question open)."""
    if not it.get('maybe'):
        return ''
    n = look(chat, it.get('maybe_text'), it['maybe']) if look else None
    if n is None and now <= datetime.datetime.fromisoformat(it['maybe']) + datetime.timedelta(minutes=15):
        log(f'{what}: may be on the channel, waits until the channel can be read.')
        return 'wait'
    it.pop('maybe')
    it.pop('maybe_text', None)
    log(f'{what}: ' + ('is NOT on the channel: posted now.' if n == 0 else 'IS on the channel (only the answer was lost).'))
    return 'gone' if n == 0 else 'there'


def banker(day, now, root, tg, log=print, lost=None, look=None):
    """The banker win on the channel as soon as its last game is over and every leg won (when the laptop did not)."""
    bk = day.get('banker') or {}
    if not bk.get('games') or bk.get('posted') or day.get('paused') or not day.get('banker_on', True):
        return False
    was = _maybe(bk, now, day.get('win_chat') or '', look, log, 'Banker win')
    if was in ('wait', 'there'):
        if was == 'there':
            bk['posted'] = 'cloud'
        return was == 'there'
    wins = day.get('wins') or []
    legs, kos = [], []
    for bg in bk['games']:
        m = next((x for x in wins if x.get('n') == bg.get('n')), None)
        if not m:
            return False
        kos.append(datetime.datetime.fromisoformat(m['ko']))
        legs.append((m, next((q for q in m.get('picks') or [] if q.get('text') == bg.get('text')), None), bg))
    wait = datetime.timedelta(minutes=int(day.get('win_cloud_wait', 25)))
    if now < max(kos) + datetime.timedelta(minutes=105) + wait:
        return False
    if now > max(kos) + datetime.timedelta(hours=10):
        bk['posted'] = 'missed'
        return True
    games, out = {}, []
    for m, p, bg in legs:
        dd = day_key(m['ko'])
        if dd not in games:
            try:
                games[dd] = espn_day(dd)
            except Exception:
                return False
        g = find(games[dd], m)
        if not g or not (g['done'] or g.get('off')) or not p:
            return False
        r = True if g.get('off') else wonp(p, m, g)    # S14.489 (127): postponed = a refund, it counts as won
        if r is False:
            bk['posted'] = 'lost'
            return True
        if r is not True:
            return False
        out.append({'home': m['home'], 'away': m['away'], 'gh': g['gh'], 'ga': g['ga'], 'text': p['text'],
                    'odds': bg.get('odds'), 'hc': m.get('hc'), 'ac': m.get('ac')})
        try:                                          # S3.6 FIX-REFUND-ASH: money back = refund (ash tick, the total as posted: S14.21)
            out[-1]['void'] = money_back(p, m, g)
        except Exception:
            out[-1]['void'] = False
    if all(o.get('void') for o in out):               # S14.489 (127): every game off = nothing was won: no post
        bk['posted'] = 'void'
        return True
    out.sort(key=lambda o: bool(o.get('void')))       # S13.34: a refunded leg under the wins
    _tot = bk.get('total')                            # the day file keeps its morning total (bk is not changed)
    c = day.get('win_caption') or {}
    txt = banker_caption(out, _tot, c)
    dd = datetime.date.fromisoformat(day['date'])
    pic = None
    try:
        if str(c.get('won_style', '')).strip()[:1] in ('4', '5'):   # 28 Dec: 5 = his card with the new rows (one_card.py); 27 Dec: his new winning card, the laptop's own drawing
            try:
                pic = draw_won_new(out, _tot, root, os.path.join(root, 'cloud', 'wins', f'{day["date"]}-banker.jpg'), c,
                                   str(c.get('banker_title') or 'BANKER WON'), in_a_row(bk, root),
                                   f'{DAYS[dd.weekday()]} · {dd.day} {MONTHS[dd.month - 1]}'.upper())
            except Exception as ex:
                log(f'New WON card not drawn, the 9 Dec card instead ({ex}).')
        if pic:
            pass
        elif str(c.get('won_style', '')).strip()[:1] in ('3', '4', '5'):   # 4.84.2 (Philip 9 Dec): HIS approved BANKER WON card
            pic = draw_banker_won9(out, _tot, root, os.path.join(root, 'cloud', 'wins', f'{day["date"]}-banker.jpg'),
                                   c, title=str(c.get('banker_title') or 'BANKER WON'), streak=in_a_row(bk, root),
                                   date_label=f'{DAYS[dd.weekday()]} · {dd.day} {MONTHS[dd.month - 1]}'.upper())
        elif str(c.get('banker_pic', '')).strip().startswith('6'):   # 3.60 (Philip): his style 6 when the laptop is off
            pic = draw_banker_wide6(out, bk.get('total'), root, os.path.join(root, 'cloud', 'wins', f'{day["date"]}-banker.jpg'), c)
        else:
          pic = (draw_banker_lime if str(c.get('banker_card', '')).startswith('Lime') else
               draw_banker if str(c.get('banker_card', '')).startswith('Old') else draw_banker_ticket)(
            out, bk.get('total'), f'{DAYS[dd.weekday()]} {dd.day} {MONTHS[dd.month - 1]}', root,
                          os.path.join(root, 'cloud', 'wins', f'{day["date"]}-banker.jpg'), brand=c.get('brand', 'MATCH VISION'))
    except Exception as ex:
        log(f'Banker picture not drawn ({ex}).')
    try:
        bold = c.get('bold', True)
        body = to_html(txt) if bold else txt.replace('*', '')
        extra = {'parse_mode': 'HTML'} if bold else {}
        if pic:
            tg('sendPhoto', {'chat_id': day['win_chat'], 'caption': body[:1024], **extra}, {'photo': pic})
        else:
            tg('sendMessage', {'chat_id': day['win_chat'], 'text': body, **extra})
        bk['posted'] = 'cloud'
        log(f'{day["date"]}: BANKER WIN POSTED by the cloud.')
    except Exception as ex:
        if lost and lost(ex) and str(day.get('win_chat') or '').startswith('@'):
            bk.update(maybe=now.isoformat(timespec='minutes'), maybe_text=body)
        log(f'Banker win not posted ({ex}). Next run ' + ('looks on the channel.' if bk.get('maybe') else 'tries again.'))
    return True


# ------------------------------------------------------------------------------------------------ 3.10: weekly recap
WEEK_STYLES = ['1  Classic', '2  Scoreboard', '3  Percent', '4  Short', '5  Big wins']


def _pc(w, n):
    return f'{round(w * 100 / n)}%' if n else '-'


def weekly_text(st, style='1', link='', vip=False, vip_name='Vision Premium'):
    """The weekly recap words. st: {week, all_w, all_n, safe_w, safe_n, cs, bw, bn, pw, pn}. *stars* = bold.
    3.10.2 (Philip): every line with the same black tick ✔️, nothing else."""
    s = str(style or '1').strip()[:1]
    wk = st.get('week', '')
    if vip:
        rows = [f'✔️ Premium Picks: *{st.get("pw", 0)} Of {st.get("pn", 0)} Won*',
                f'✔️ Win Rate: *{_pc(st.get("pw", 0), st.get("pn", 0))}*']
        return '\n'.join([f"👑 *{vip_name} · This Week's Results*", wk, ''] + rows)
    cs = f'✔️ Correct Scores: *{st.get("cs", 0)}*' if st.get('cs') else ''
    pr = f'✔️ Predictions: *{st.get("all_w", 0)} Of {st.get("all_n", 0)} Won*'
    sf = f'✔️ Safest Picks: *{st.get("safe_w", 0)} Of {st.get("safe_n", 0)} Won*'
    bk = f'✔️ Bankers: *{st.get("bw", 0)} Of {st.get("bn", 0)} Won*' if st.get('bn') else ''
    end = ['', "👇 Get Tomorrow's Games:", link] if link else []
    if s == '2':
        body = ['🏆 *WEEKLY SCOREBOARD*', wk, ''] + [x for x in (cs, pr, sf, bk) if x]
    elif s == '3':
        body = ['📈 *This Week In Numbers*', wk, '',
                f'✔️ Predictions: *{_pc(st.get("all_w", 0), st.get("all_n", 0))}* ({st.get("all_w", 0)}/{st.get("all_n", 0)})',
                f'✔️ Safest Picks: *{_pc(st.get("safe_w", 0), st.get("safe_n", 0))}* ({st.get("safe_w", 0)}/{st.get("safe_n", 0)})']
        if st.get('cs'):
            body.append(f'✔️ Correct Scores: *{st["cs"]}*')
        if st.get('bn'):
            body.append(f'✔️ Bankers: *{st["bw"]}/{st["bn"]}*')
    elif s == '4':
        body = [f'📊 *Week {wk}*', '', f'✔️ *{st.get("all_w", 0)}/{st.get("all_n", 0)}* Predictions', f'✔️ *{st.get("safe_w", 0)}/{st.get("safe_n", 0)}* Safest'] + \
               ([f'✔️ *{st["cs"]}* Correct Scores'] if st.get('cs') else []) + ([f'✔️ *{st["bw"]}/{st["bn"]}* Bankers'] if st.get('bn') else [])
    elif s == '5':
        body = ['🔥 *ANOTHER WINNING WEEK* 🔥', wk, ''] + [x for x in (cs, bk, pr, sf) if x]
    else:
        body = ["📊 *This Week's Results*", wk, ''] + [x for x in (cs, pr, sf, bk) if x]
    return '\n'.join(body + end).strip()


def day_stats(day, now):
    """Once every match of a day is over: its numbers for the weekly recap (stored in the day file)."""
    wins = day.get('wins') or []
    if not wins or day.get('stats'):
        return False
    try:
        last = max(datetime.datetime.fromisoformat(m['ko']) for m in wins)
    except Exception:
        return False
    if now < last + datetime.timedelta(minutes=150):
        return False
    games = {}
    st = {'all_w': 0, 'all_n': 0, 'safe_w': 0, 'safe_n': 0, 'cs': 0, 'bw': 0, 'bn': 0}
    for m in wins:
        d = day_key(m['ko'])
        if d not in games:
            try:
                games[d] = espn_day(d)
            except Exception:
                return False
        g = find(games[d], m)
        if not g or not (g.get('off') or g['done'] and g['gh'] is not None):
            continue
        for i, p in enumerate(m.get('picks') or []):
            r = True if g.get('off') else wonp(p, m, g)   # S14.489 (127): as the laptop counts it
            if r is None:
                continue
            st['all_n'] += 1
            st['all_w'] += 1 if r else 0
            if i == 0:
                st['safe_n'] += 1
                st['safe_w'] += 1 if r else 0
        if m.get('score') and m['score'] == f'{g["gh"]}-{g["ga"]}':
            st['cs'] += 1
    bk = day.get('banker') or {}
    if bk.get('posted') in ('cloud', 'laptop', 'lost'):
        st['bn'] = 1
        st['bw'] = 0 if bk['posted'] == 'lost' else 1
    elif bk.get('games'):                                # S14.83: "laptop (end order)" does not say won or lost: judged here
        rs = []
        for bg in bk['games']:
            m = next((x for x in wins if x.get('n') == bg.get('n')), None)
            p = next((q for q in (m or {}).get('picks') or [] if q.get('text') == bg.get('text')), None)
            g = find(games.get(m['ko'][:10]) or [], m) if m else None
            rs.append(True if (p and g and g.get('off')) else wonp(p, m, g) if (p and g and g['done'] and g['gh'] is not None) else None)
        if False in rs or all(r is True for r in rs):
            st['bn'] = 1
            st['bw'] = 0 if False in rs else 1
    day['stats'] = st
    return True


def weekly(root, now, tg, log=print, lost=None, look=None):
    """Sunday, after the day's games: the weekly recap on the channel when the laptop did not post it."""
    day0 = (now - datetime.timedelta(hours=6)).date()      # S14.257: Sunday, also until 06:00 on Monday (late results)
    if day0.weekday() != 6:
        return False
    sunday = day0.isoformat()
    mark = os.path.join(root, 'cloud', f'week-{sunday}.json')
    mk = {}
    if os.path.isfile(mark):
        try:
            with open(mark, encoding='utf-8') as f:
                mk = json.load(f)
        except Exception:
            return False
        if not mk.get('maybe'):
            return False
    p = os.path.join(root, 'cloud', f'{sunday}.json')
    try:
        with open(p, encoding='utf-8') as f:
            today = json.load(f)
    except Exception:
        return False
    if mk:                                             # S14.489 (142)
        was = _maybe(mk, now, today.get('win_chat') or '', look, log, 'Weekly recap')
        if was == 'wait':
            return False
        if was == 'there':
            with open(mark, 'w', encoding='utf-8') as f:
                json.dump({'posted': 'cloud', 'at': now.isoformat(timespec='minutes')}, f)
            return True
        os.remove(mark)
    cfg = today.get('weekly') or {}
    if not cfg.get('on', True) or not today.get('lap'):    # S14.257 (audit H1-4, L-6): only the laptop's own finished numbers
        return False                                       # (the cloud reads about half of the games: 342 of 458 was 545 of 749)
    rp = str(today.get('results_posted') or '')          # 3.25 (Philip): the day's results FIRST, then the week
    if cfg.get('after_results') is not None:
        if not rp:
            return False
        try:                                               # S14.257: an hour after them, so the laptop always goes first
            if now < datetime.datetime.fromisoformat(str(today.get('results_posted_at') or '')) + \
                    datetime.timedelta(minutes=max(60, int(cfg.get('after_results') or 30))):
                return False
        except ValueError:
            return False                                   # the time is not known: the laptop posts the week
    try:
        hh, mm = (int(x) for x in str(cfg.get('time', '21:00')).split(':'))
    except Exception:
        hh, mm = 21, 0
    if now < datetime.datetime.combine(day0, datetime.time(hh, mm)) + datetime.timedelta(minutes=int(cfg.get('wait', 30))):
        return False
    mon = day0 - datetime.timedelta(days=6)
    tot = {'all_w': 0, 'all_n': 0, 'safe_w': 0, 'safe_n': 0, 'cs': 0, 'bw': 0, 'bn': 0}
    for i in range(7):
        q = os.path.join(root, 'cloud', f'{(mon + datetime.timedelta(days=i)).isoformat()}.json')
        if not os.path.isfile(q):
            continue
        try:
            with open(q, encoding='utf-8') as f:
                s = json.load(f).get('lap')
        except Exception:
            s = None
        if not s:                                      # S14.83: a day without its numbers = never a week with wrong totals
            return False                               # (the laptop posts the week when it is back)
        for k in tot:
            tot[k] += int(s.get(k) or 0)
    if not tot['all_n']:
        return False
    tot['week'] = f'{mon.day} {MONTHS[mon.month - 1][:3]} - {day0.day} {MONTHS[day0.month - 1][:3]}'
    txt = weekly_text(tot, cfg.get('style', '1'), cfg.get('link', ''))
    try:
        tg('sendMessage', {'chat_id': today['win_chat'], 'parse_mode': 'HTML', 'disable_web_page_preview': 'true',
                           'text': to_html(txt)})
        with open(mark, 'w', encoding='utf-8') as f:
            json.dump({'posted': 'cloud', 'at': now.isoformat(timespec='minutes')}, f)
        log('WEEKLY RECAP POSTED by the cloud.')
    except Exception as ex:
        log(f'Weekly recap not posted ({ex}).')
        if lost and lost(ex) and str(today.get('win_chat') or '').startswith('@'):
            with open(mark, 'w', encoding='utf-8') as f:
                json.dump({'maybe': now.isoformat(timespec='minutes'), 'maybe_text': to_html(txt)}, f)
    return True


# ---- 3.25.8 (Philip, 27 Oct): the LIME banker card (Banker C) and the LIME correct score card (Score 3) ----
def draw_banker_lime(legs, total, date_label, root, out, fonts=FONTS, brand='MATCH VISION'):
    """Lime header "2.00 ODDS BANKER WON" (no date), one row per pick: crests, pick, score, odds, tick; TOTAL ODDS big."""
    from PIL import Image, ImageDraw
    LIME, WH, GR, GREEN, DK = (223, 251, 81), (255, 255, 255), (150, 155, 165), (34, 197, 94), (10, 10, 12)
    BLK, SEMI = ('Inter-Black.otf', 'InterDisplay-Black.otf'), ('Inter-SemiBold.otf', 'Inter-Medium.otf')
    n = max(1, len(legs))
    rh = 150
    W, H = 1600, max(900, 230 + n * rh + 160)
    im = Image.new('RGB', (W, H), (10, 10, 12))
    d = ImageDraw.Draw(im)
    for y in range(H):
        k = y / (H - 1)
        d.line([(0, y), (W, y)], fill=(int(16 - 10 * k), int(17 - 11 * k), int(20 - 12 * k)))

    def F(names, px):
        return _font(fonts, names, px)

    def fit(t, names, px, maxw):
        while px > 14 and d.textlength(t, font=F(names, px)) > maxw:
            px -= 2
        return F(names, px)

    def tick(cx, cy, r, col=GREEN, fg=WH):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)
        d.line([(cx - r * .45, cy), (cx - r * .1, cy + r * .38), (cx + r * .5, cy - r * .35)], fill=fg, width=max(3, int(r * .22)), joint='curve')

    def crest(path, cx, cy, s, name):
        p = os.path.join(root, path) if path else ''
        if p and os.path.isfile(p):
            c = Image.open(p).convert('RGBA')
            c.thumbnail((s, s))
            im.paste(c, (int(cx - c.width / 2), int(cy - c.height / 2)), c)
        else:
            d.ellipse((cx - s / 2, cy - s / 2, cx + s / 2, cy + s / 2), fill=(45, 45, 48))
    T = f'{float(total or 0):.2f}'
    d.rounded_rectangle((60, 50, W - 60, 190), radius=28, fill=LIME)
    title = f'{T} ODDS BANKER WON'
    d.text((100, 78), title, font=fit(title, BLK, 70, W - 330), fill=DK)
    tick(W - 140, 120, 44, DK, LIME)
    for i, g in enumerate(legs):
        y = 230 + i * rh
        cy = y + (rh - 20) / 2
        d.rounded_rectangle((60, y, W - 60, y + rh - 20), radius=24, fill=(24, 26, 30))
        crest(g.get('hc'), 150, cy, 92, g.get('home', ''))
        crest(g.get('ac'), 265, cy, 92, g.get('away', ''))
        pick = str(g.get('text', '')).upper()
        d.text((345, cy - 28), pick, font=fit(pick, BLK, 46, 640), fill=WH)
        if g.get('gh') is not None and g.get('ga') is not None:
            s = f'{g["gh"]}-{g["ga"]}'
            f = F(BLK, 46)
            d.text((1050 - d.textlength(s, font=f), cy - 28), s, font=f, fill=GR)
        o = g.get('odds')
        if o:
            o = f'{float(o):.2f}'
            f = F(BLK, 54)
            d.text((W - 200 - d.textlength(o, font=f), cy - 34), o, font=f, fill=LIME)
        tick(W - 130, cy, 36)
    y = 230 + n * rh + 20
    d.rounded_rectangle((60, y, W - 60, y + 100), radius=24, fill=(24, 26, 30))
    f1, f2 = F(BLK, 60), F(BLK, 76)
    w = d.textlength('TOTAL ODDS  ', font=f1) + d.textlength(T, font=f2)
    x = W / 2 - w / 2
    d.text((x, y + 18), 'TOTAL ODDS  ', font=f1, fill=WH)
    d.text((x + d.textlength('TOTAL ODDS  ', font=f1), y + 6), T, font=f2, fill=LIME)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    im.save(out, quality=92)
    return out


def draw_banker_green(legs, total, date_label, root, out, fonts=FONTS, brand='MATCH VISION', variant='1'):
    """3.50 (Philip, 7 Nov 2026): the lime banker card with a GREEN header and the total shown once.
    variant 1 = header "BANKER WON" big, TOTAL ODDS bar at the bottom. variant 2 = header "2.04 ODDS BANKER WON",
    no bottom bar, bigger rows. variant 3 = variant 1 in the lime colours (lime header, dark words, lime total). variant 4 = variant 3 with every
    lime part green (header, odds, total). variant 5 = like the results picture: the soft green glow background,
    green header with WHITE words, rows with a green line, green odds and total. variant 6 = like the correct score
    picture: olive glow, lime header with black words, lime lines and numbers. variant 7 = variant 5 with a WHITE header
    and green words. 1600 x 900 like the correct score post. BANKER_WIN_CARD "Green 1" / "Green 2"."""
    from PIL import Image, ImageDraw
    LIME, WH, GR, GREEN = (223, 251, 81), (255, 255, 255), (150, 155, 165), (34, 197, 94)
    BLK = ('Inter-Black.otf', 'InterDisplay-Black.otf')
    n = max(1, len(legs))
    two = str(variant).startswith('2')
    lime = str(variant).startswith('3')
    allg = str(variant).startswith('4')
    v6 = str(variant).startswith('6')
    v7 = str(variant).startswith('7')
    v5 = str(variant).startswith('5') or v7
    v8 = str(variant).startswith('8')
    HEAD, HTXT = (LIME, (10, 10, 12)) if lime else (GREEN, (10, 10, 12)) if allg else (GREEN, WH)
    if v5:
        HEAD, HTXT = (WH, GREEN) if v7 else (GREEN, WH)
    if v6:
        HEAD, HTXT = LIME, (10, 10, 12)
    ODD = GREEN if (allg or v5 or v8) else LIME
    LINE = (30, 120, 60) if v5 else (150, 170, 60) if v6 else None
    TOTC = LIME if (lime or v6) else GREEN
    W, H = 1600, 900
    hb = 150                                          # header height
    bar = 0 if two else 120                           # bottom TOTAL ODDS bar
    gap = 20
    top = 50 + hb + 36
    space = H - 50 - bar - (gap if bar else 0) - top
    rh = min(190 if two else 160, (space - (n - 1) * gap) / n)
    im = Image.new('RGB', (W, H), (10, 10, 12))
    d = ImageDraw.Draw(im)
    for y in range(H):
        k = y / (H - 1)
        d.line([(0, y), (W, y)], fill=(int(16 - 10 * k), int(17 - 11 * k), int(20 - 12 * k)))
    if v5 or v6:                                      # the results / correct score background: black with a soft glow
        from PIL import ImageFilter, ImageChops
        im = Image.new('RGB', (W, H), (6, 6, 8))
        gl = Image.new('RGB', (W, H), (0, 0, 0))
        ImageDraw.Draw(gl).ellipse((W / 2 - 620, H * .42 - 330, W / 2 + 620, H * .42 + 330), fill=(52, 59, 11) if v6 else (28, 70, 32))
        im = ImageChops.add(im, gl.filter(ImageFilter.GaussianBlur(180)))
        d = ImageDraw.Draw(im)

    def F(names, px):
        return _font(fonts, names, px)

    def fit(t, names, px, maxw):
        while px > 14 and d.textlength(t, font=F(names, px)) > maxw:
            px -= 2
        return F(names, px)

    def tick(cx, cy, r, col=GREEN, fg=WH):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=col)
        d.line([(cx - r * .45, cy), (cx - r * .1, cy + r * .38), (cx + r * .5, cy - r * .35)], fill=fg,
               width=max(3, int(r * .22)), joint='curve')

    def crest(path, cx, cy, s):
        p = os.path.join(root, path) if path else ''
        if p and os.path.isfile(p):
            c = Image.open(p).convert('RGBA')
            c.thumbnail((int(s), int(s)))
            im.paste(c, (int(cx - c.width / 2), int(cy - c.height / 2)), c)
        else:
            d.ellipse((cx - s / 2, cy - s / 2, cx + s / 2, cy + s / 2), fill=(45, 45, 48))
    T = f'{float(total or 0):.2f}'
    d.rounded_rectangle((60, 50, W - 60, 50 + hb), radius=30, fill=HEAD)
    title = f'{T} ODDS BANKER WON' if two else 'BANKER WON'
    d.text((100, 50 + hb / 2), title, font=fit(title, BLK, 76 if two else 96, W - 330), fill=HTXT, anchor='lm')
    tick(W - 140, 50 + hb / 2, 48, HTXT, HEAD)
    y = top
    for g in legs:
        cy = y + rh / 2
        d.rounded_rectangle((60, y, W - 60, y + rh), radius=26, fill=(24, 26, 30),
                            outline=LINE, width=3 if LINE else 0)
        cs = min(110, rh * 0.62)
        crest(g.get('hc'), 150, cy, cs)
        crest(g.get('ac'), 150 + cs + 22, cy, cs)
        tx = 150 + cs * 1.5 + 60
        pick = str(g.get('text', '')).upper()
        d.text((tx, cy), pick, font=fit(pick, BLK, 54 if two else 48, 960 - tx), fill=WH, anchor='lm')
        if g.get('gh') is not None and g.get('ga') is not None:
            sc = f'{g["gh"]}-{g["ga"]}'
            d.text((1100, cy), sc, font=F(BLK, 52 if two else 46), fill=GR, anchor='rm')
        o = g.get('odds')
        if o:
            d.text((W - 200, cy), f'{float(o):.2f}', font=F(BLK, 62 if two else 56), fill=ODD, anchor='rm')
        tick(W - 130, cy, 40 if two else 36)
        y += rh + gap
    if not two:
        yb = H - 50 - bar
        d.rounded_rectangle((60, yb, W - 60, yb + bar), radius=26, fill=(24, 26, 30),
                            outline=(LIME if v6 else GREEN) if LINE else None, width=3 if LINE else 0)
        f1, f2 = F(BLK, 62), F(BLK, 84)
        w = d.textlength('TOTAL ODDS  ', font=f1) + d.textlength(T, font=f2)
        x = W / 2 - w / 2
        d.text((x, yb + bar / 2), 'TOTAL ODDS  ', font=f1, fill=WH, anchor='lm')
        d.text((x + d.textlength('TOTAL ODDS  ', font=f1), yb + bar / 2), T, font=f2, fill=TOTC, anchor='lm')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    im.save(out, quality=92)
    return out


def draw_cs_lime(m, gh, ga, root, out, fonts=FONTS, style='', brand='MATCH VISION', date_label='', odds=None):
    """Like the Vision Premium WON card, in lime: tick, CORRECT SCORE, big WON, date, crests + score, lime bar."""
    from PIL import Image, ImageDraw
    LIME, WH, DK = (223, 251, 81), (255, 255, 255), (10, 10, 12)
    BLK = ('Inter-Black.otf', 'InterDisplay-Black.otf')
    W = H = 1080
    im = Image.new('RGB', (W, H), (6, 6, 8))
    d = ImageDraw.Draw(im)

    def F(px):
        return _font(fonts, BLK, px)

    def ct(t, cx, y, f, fill):
        d.text((cx - d.textlength(t, font=f) / 2, y), t, font=f, fill=fill)

    def fit(t, px, maxw):
        while px > 14 and d.textlength(t, font=F(px)) > maxw:
            px -= 2
        return F(px)

    def crest(path, cx, cy, s):
        p = os.path.join(root, path) if path else ''
        if p and os.path.isfile(p):
            c = Image.open(p).convert('RGBA')
            c.thumbnail((s, s))
            im.paste(c, (int(cx - c.width / 2), int(cy - c.height / 2)), c)
        else:
            d.ellipse((cx - s / 2, cy - s / 2, cx + s / 2, cy + s / 2), fill=(45, 45, 48))
    d.rounded_rectangle((24, 24, W - 24, H - 24), radius=40, outline=LIME, width=6, fill=(10, 11, 14))
    d.ellipse((W / 2 - 50, 70, W / 2 + 50, 170), fill=LIME)
    d.line([(W / 2 - 22, 120), (W / 2 - 5, 140), (W / 2 + 26, 102)], fill=DK, width=11)
    ct('CORRECT SCORE', W / 2, 200, F(64), WH)
    ct('WON', W / 2, 270, F(150), LIME)
    if not date_label:
        dd = datetime.date.today()
        date_label = f'{DAYS[dd.weekday()]} · {dd.day} {MONTHS[dd.month - 1]}'
    ct(str(date_label).upper(), W / 2, 445, F(34), LIME)
    y = 530
    d.rounded_rectangle((80, y, W - 80, y + 260), radius=26, fill=(20, 22, 26), outline=LIME, width=3)
    crest(m.get('hc'), 230, y + 110, 150)
    crest(m.get('ac'), W - 230, y + 110, 150)
    ct(f'{gh} - {ga}', W / 2, y + 60, F(120), WH)
    for nm, cx in ((m.get('home', ''), 230), (m.get('away', ''), W - 230)):
        t = str(nm).upper()
        ct(t, cx, y + 200, fit(t, 30, 300), WH)
    bar = f'CORRECT SCORE {gh}-{ga}' + (f'  @ {float(odds):.2f}' if odds else '')
    d.rounded_rectangle((80, y + 300, W - 80, y + 400), radius=14, fill=LIME)
    ct(bar, W / 2, y + 318, fit(bar, 48, W - 220), DK)
    f = _font(fonts, ('InterDisplay-BlackItalic.otf', 'Inter-Black.otf'), 48)
    d.text((W / 2 - 50, H - 110), 'MV', font=f, fill=LIME)
    d.ellipse((W / 2 + 30, H - 78, W / 2 + 44, H - 64), fill=WH)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    im.save(out, quality=92)
    return out


def draw_cs_wide(m, gh, ga, root, out, fonts=FONTS):
    """3.31 (Philip, 31 Oct 2026): CORRECT SCORE WON, wide 1400 x 580, like the app minimal card (same as mv_cs13.py)."""
    from PIL import Image, ImageDraw
    LIME, YEL, GRN, WH, DK = (214, 245, 72), (255, 201, 40), (34, 197, 94), (255, 255, 255), (10, 10, 10)
    W, H = 1400, 580
    im = Image.new('RGB', (W, H))
    d = ImageDraw.Draw(im)
    for y in range(0, H, 2):
        for x in range(0, W, 4):
            dx = (x - W / 2) / (W / 2); dy = (y - H * .3) / H
            v = int(44 - 34 * min(1, dx * dx * .55 + dy * dy * 2))
            d.rectangle((x, y, x + 3, y + 1), fill=(v, v, v))

    def F(px):
        return _font(fonts, ('Inter-Black.otf', 'InterDisplay-Black.otf'), px)

    def tick(cx, cy, r):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=GRN)
        d.line([(cx - r * .45, cy), (cx - r * .12, cy + r * .36), (cx + r * .5, cy - r * .36)], fill=WH, width=max(5, int(r * .24)))

    def crest(path, cx, cy, s):
        p = os.path.join(root, path) if path else ''
        if p and os.path.isfile(p):
            c = Image.open(p).convert('RGBA')
            c.thumbnail((s, s))
            im.paste(c, (int(cx - c.width / 2), int(cy - c.height / 2)), c)

    f = F(44)
    d.text((44, 30), 'CORRECT SCORE ', font=f, fill=WH)
    w = d.textlength('CORRECT SCORE ', font=f)
    d.text((44 + w, 30), 'WON', font=f, fill=LIME)
    tick(44 + w + d.textlength('WON', font=f) + 36, 56, 26)
    crest(m.get('hc'), 330, 205, 140)
    crest(m.get('ac'), W - 330, 205, 140)
    for cx, t in ((330, m.get('home', '')), (W - 330, m.get('away', ''))):
        t = str(t).upper(); px = 32
        while px > 20 and d.textlength(t, font=F(px)) > 440:
            px -= 2
        d.text((cx - d.textlength(t, font=F(px)) / 2, 292), t, font=F(px), fill=WH)
    sc = f'{gh} - {ga}'
    d.text((W / 2 - d.textlength(sc, font=F(150)) / 2, 120), sc, font=F(150), fill=YEL)
    x0, x1, y0, y1 = 50, W - 50, 400, 530
    cy = (y0 + y1) / 2
    d.rounded_rectangle((x0, y0, x1, y1), 20, fill=(16, 16, 18), outline=GRN, width=3)
    d.ellipse((x0 + 30, cy - 28, x0 + 86, cy + 28), fill=GRN)
    d.text((x0 + 50, cy - 20), '1', font=F(30), fill=DK)
    d.text((x0 + 112, cy - 40), 'CORRECT SCORE', font=F(25), fill=GRN)
    win = m.get('home') if (gh or 0) > (ga or 0) else m.get('away') if (ga or 0) > (gh or 0) else 'DRAW'
    line = f'{gh}-{ga} {str(win).upper()}'
    px = 46
    while px > 26 and d.textlength(line, font=F(px)) > 900:
        px -= 2
    d.text((x0 + 112, cy - 6), line, font=F(px), fill=WH)
    d.text((x1 - 100 - d.textlength('WON', font=F(42)), cy - 24), 'WON', font=F(42), fill=WH)
    tick(x1 - 58, cy, 28)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    im.save(out, quality=92)
    return out


# ------------------------------------------------------------------------------------------------ 3.39.4: CS win "14  Banker look"
def draw_cs14(m, gh, ga, root, out, fonts=FONTS, look='2'):
    """The same card as the laptop's mv_cs14.py (wide 1600 x 640, crests, CORRECT SCORE WON), drawn in the cloud."""
    from PIL import Image, ImageDraw, ImageFilter, ImageChops
    GRN = (34, 197, 94); YEL = (250, 204, 21); WH = (255, 255, 255); LIME = (223, 251, 81)
    LOOKS = {1: ((52, 59, 11), WH, None, YEL, False, (60, 60, 66), GRN),
             2: ((52, 59, 11), (10, 10, 10), LIME, WH, False, LIME, LIME),
             3: ((14, 24, 60), (240, 196, 80), None, WH, True, (240, 196, 80), (240, 196, 80)),
             4: ((60, 12, 12), WH, (34, 197, 94), WH, True, (34, 197, 94), YEL),
             5: ((20, 60, 30), WH, GRN, WH, False, GRN, GRN),
             6: ((52, 59, 11), WH, GRN, WH, False, GRN, GRN)}     # 3.51 (Philip): green pill, white words, dark background
    try:
        look = int(str(look or '2').split()[0])
    except Exception:
        look = 2
    glow, tcol, bar, scol, box, rowl, lab = LOOKS.get(look, LOOKS[2])
    W, H = 1600, 640

    def F(px, bold=True):
        return _font(fonts, ('InterDisplay-Black.otf', 'Inter-Black.otf') if bold else ('Inter-Bold.otf', 'Inter-Medium.otf',
                                                                                         'InterDisplay-Black.otf'), px)

    def fit(d, t, px, maxw):
        while px > 20 and d.textlength(t, font=F(px)) > maxw:
            px -= 2
        return F(px)

    img = Image.new('RGB', (W, H), (4, 4, 6))
    gl = Image.new('RGB', img.size, (0, 0, 0))
    ImageDraw.Draw(gl).ellipse((W / 2 - 520, H * .40 - 250, W / 2 + 520, H * .40 + 250), fill=glow)
    img = ImageChops.add(img, gl.filter(ImageFilter.GaussianBlur(170)))
    d = ImageDraw.Draw(img)
    tf = F(60)
    if bar:
        w = d.textlength('CORRECT SCORE WON', font=tf) + 90
        d.rounded_rectangle((W / 2 - w / 2, 22, W / 2 + w / 2, 106), 42, fill=bar)
    d.text((W / 2, 64), 'CORRECT SCORE WON', font=tf, fill=tcol, anchor='mm')
    cy = 255
    for cx, key, t in ((300, 'hc', m.get('home', '')), (W - 300, 'ac', m.get('away', ''))):
        p = os.path.join(root, m[key]) if m.get(key) else ''
        if p and os.path.isfile(p):
            c = Image.open(p).convert('RGBA')
            c.thumbnail((190, 190), Image.LANCZOS)
            img.paste(c, (int(cx - c.width / 2), int(cy - 15 - c.height / 2)), c)
        else:
            r = 190 * 0.45
            d.ellipse((cx - r, cy - 15 - r, cx + r, cy - 15 + r), fill=(34, 34, 40), outline=(90, 90, 96), width=4)
            ini = ''.join(w[0] for w in str(t).split()[:3]).upper()
            d.text((cx, cy - 15), ini, font=F(r * 0.8), fill=WH, anchor='mm')
    d = ImageDraw.Draw(img)
    for cx, t in ((300, m.get('home', '')), (W - 300, m.get('away', ''))):
        t = str(t).upper()
        d.text((cx, cy + 115), t, font=fit(d, t, 36, 480), fill=WH, anchor='mm')
    if box:
        d.rounded_rectangle((W / 2 - 230, cy - 120, W / 2 + 230, cy + 90), 30, fill=(18, 18, 24), outline=rowl, width=4)
        d.text((W / 2, cy - 15), f'{gh} - {ga}', font=F(170), fill=scol, anchor='mm')
    else:
        d.text((W / 2, cy - 10), f'{gh}-{ga}', font=F(220), fill=scol, anchor='mm', stroke_width=3, stroke_fill=(0, 0, 0))
    d.text((W / 2, cy + 125), 'FULL TIME', font=F(34), fill=(200, 200, 206), anchor='mm')
    x0, x1, y0, y1 = 60, W - 60, 450, 580
    yc = (y0 + y1) / 2
    d.rounded_rectangle((x0, y0, x1, y1), 26, fill=(22, 22, 28), outline=rowl, width=3)
    win = m.get('home') if (gh or 0) > (ga or 0) else m.get('away') if (ga or 0) > (gh or 0) else 'DRAW'
    line = f'{gh}-{ga} ' + ('DRAW' if win == 'DRAW' else str(win).upper() + ' WIN')
    d.text((x0 + 44, yc - 26), 'CORRECT SCORE', font=F(28, False), fill=lab, anchor='lm')
    d.text((x0 + 44, yc + 20), line, font=fit(d, line, 56, 1100), fill=WH, anchor='lm')
    r = 38
    cx = x1 - 62
    d.ellipse((cx - r, yc - r, cx + r, yc + r), fill=GRN)
    d.line([(cx - r * .45, yc), (cx - r * .12, yc + r * .36), (cx + r * .5, yc - r * .36)], fill=WH, width=9, joint='curve')
    d.text((x1 - 124, yc), 'WON', font=F(56), fill=WH, anchor='rm')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    img.save(out, quality=94)
    return out


# ---- 3.60 (Philip, 9 Nov 2026): the BANKER WON picture in his style 6 ("Big total wide", like mv_banker6._won_short)
def _short_pick(text, c):
    out = str(text or '')
    for part in str(c.get('short_words', '') or '').split(';'):
        if '=' in part:
            a, b = (x.strip() for x in part.split('=', 1))
            if a:
                out = re.sub(re.escape(a), b, out, flags=re.I)
    out = re.sub(r'\s{2,}', ' ', out).strip()
    if len(out) > 18:
        table = sorted(((a.strip(), b.strip()) for a, b in (x.split('=', 1) for x in str(c.get('short_names', '') or '').split(';')
                                                            if '=' in x)), key=lambda x: -len(x[0]))
        low = out.lower()
        for full, short in table:
            i = low.find(full.lower())
            if full and i >= 0:
                out = out[:i] + short + out[i + len(full):]
                break
    if c.get('one_name'):                             # S14.236: the same words as the laptop's cards (PORTO, never FC PORTO)
        out = re.sub(r'\s{2,}', ' ', re.sub(r'(?<![\w.])(?:FC|AFC|CF|SC|AC|FK|SK|CD|SD|UD|SV|1\.)(?![\w])\s*', '', out, flags=re.I)).strip() or out
    return out.upper()


def draw_banker_wide6(legs, total, root, out, c=None, fonts=FONTS):
    """BANKER WON (green), the big total (green, or yellow with BANKER_WON_TOP 2), TOTAL ODDS (yellow), one dark row per
    pick: two crests, the pick, yellow odds, green tick. Wide (BANKER_WON_WIDTH, 1640), no date, no MV, no streak."""
    from PIL import Image, ImageDraw, ImageFilter, ImageChops
    c = c or {}
    GRN, YEL, WH = (34, 197, 94), (250, 204, 21), (255, 255, 255)
    BLK = ('InterDisplay-Black.otf', 'Inter-Black.otf')
    W2 = int(c.get('banker_wide') or 1640)
    n = max(1, len(legs))
    rh, gap, top = 104, 14, 418
    H2 = top + n * rh + (n - 1) * gap + 34
    im = Image.new('RGB', (W2, H2), (4, 4, 6))
    gl = Image.new('RGB', im.size, (0, 0, 0))
    ImageDraw.Draw(gl).ellipse((W2 / 2 - 520, 50, W2 / 2 + 520, 420), fill=(52, 59, 11))
    im = ImageChops.add(im, gl.filter(ImageFilter.GaussianBlur(150)))
    d = ImageDraw.Draw(im)

    def F(px):
        return _font(fonts, BLK, px)

    def fit(t, px, maxw):
        while px > 20 and d.textlength(t, font=F(px)) > maxw:
            px -= 2
        return F(px)

    def crest(path, name, cx, cy, s):
        p = os.path.join(root, path) if path else ''
        if p and os.path.isfile(p):
            cr = Image.open(p).convert('RGBA')
            cr.thumbnail((int(s), int(s)), Image.LANCZOS)
            im.paste(cr, (int(cx - cr.width / 2), int(cy - cr.height / 2)), cr)
            return
        r = s * 0.45
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(34, 34, 40), outline=(90, 90, 96), width=4)
        ini = ''.join(w[0] for w in str(name or '?').split()[:3]).upper()
        d.text((cx, cy), ini, font=F(r * 0.8), fill=WH, anchor='mm')

    def tick(cx, cy, r):
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=GRN)
        d.line([(cx - r * .45, cy), (cx - r * .12, cy + r * .36), (cx + r * .5, cy - r * .36)], fill=WH,
               width=max(5, int(r * .24)), joint='curve')

    yellow_total = str(c.get('banker_top', '1')).strip().startswith('2')
    d.text((W2 / 2, 66), 'BANKER WON', font=F(80), fill=GRN, anchor='mm')
    d.text((W2 / 2, 228), f'{float(total or 0):.2f}', font=F(215), fill=YEL if yellow_total else GRN, anchor='mm',
           stroke_width=3, stroke_fill=(0, 0, 0))
    d.text((W2 / 2, 360), 'TOTAL ODDS', font=F(54), fill=WH if yellow_total else YEL, anchor='mm')
    y = top
    for g in legs:
        d.rounded_rectangle((60, y, W2 - 60, y + rh), 24, fill=(22, 22, 28), outline=(60, 60, 66), width=2)
        cs = rh * 0.64
        crest(g.get('hc'), g.get('home'), 130, y + rh / 2, cs)
        crest(g.get('ac'), g.get('away'), 130 + cs + 18, y + rh / 2, cs)
        tx = 130 + cs * 1.5 + 46
        pick = _short_pick(g.get('text', ''), c)
        d.text((tx, y + rh / 2), pick, font=fit(pick, 64, W2 - 330 - tx), fill=WH, anchor='lm')
        o = g.get('odds')
        if o:
            d.text((W2 - 160, y + rh / 2), f'{float(o):.2f}', font=F(70), fill=YEL, anchor='rm')
        tick(W2 - 108, y + rh / 2, 34)
        y += rh + gap
    os.makedirs(os.path.dirname(out), exist_ok=True)
    im.save(out, quality=94)
    return out


# ---- 4.84.2 (Philip 9 Dec 2026, his approved WON card, laptop mv_won9.tg / job743): the BANKER WON when the laptop is off
def draw_won_new(legs, total, root, out, c, title, streak, date_label, fonts=None):
    """27 Dec: the new winning card (won_new.py, the same file as on the laptop), with the final score of every game."""
    from PIL import Image
    import won_new
    pics = {}
    for g in legs:
        for t, p in ((g.get('home'), g.get('hc')), (g.get('away'), g.get('ac'))):
            p = os.path.join(root, p) if p else ''
            pics[str(t or '')] = Image.open(p).convert('RGBA') if p and os.path.isfile(p) else None
    rows = []
    for g in legs:
        s = '' if g.get('void') or g.get('gh') is None or g.get('ga') is None else f"{g['gh']}-{g['ga']}"
        o = g.get('odds')
        rows.append((str(g.get('home') or ''), str(g.get('away') or ''), _short_pick(g.get('text', ''), c).upper(),
                     f'{float(o):.2f}' if o else '', 'void' if g.get('void') else True, s))
    if str((c or {}).get('won_style', '')).strip().startswith('5'):   # 28 Dec: no scores, his card with the new rows
        import one_card
        im = one_card.won([r[:5] for r in rows], title, total, pics.get, fonts or FONTS, streak=int(streak or 0), date=date_label,
                          mark=one_card.mark_of(os.path.join(HERE, 'mv_mark.png'), os.path.join(HERE, '..', 'Assets', 'MV mark.png')))
    else:
        im = won_new.card(rows, title, total, pics.get, fonts or FONTS, streak=int(streak or 0), date=date_label)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    im.save(out, quality=94)
    return out


def draw_banker_won9(legs, total, root, out, c=None, fonts=FONTS, title='BANKER WON', streak=0, date_label=''):
    """His Telegram card exactly: green bar with the title and WON in a white pill, big green WON, '<total> TOTAL ODDS'
    in yellow, a dark row per game ('Home vs Away' grey over the pick, yellow odds, green tick, green bar on the left),
    the MV mark under the rows. 1080 wide, as tall as its rows. S14.288: the day and the IN A ROW box, like the laptop's."""
    from PIL import Image, ImageDraw, ImageFilter, ImageChops
    c = c or {}
    GRN, G1, YEL, WH, GRY, CARD = (34, 197, 94), (22, 163, 74), (250, 204, 21), (255, 255, 255), (150, 150, 158), (22, 22, 27)
    BLK, SEMI = ('InterDisplay-Black.otf', 'Inter-Black.otf'), ('Inter-SemiBold.otf', 'Inter-Medium.otf')
    W = 1080
    n = max(1, len(legs))
    hb, rh, gap = 118, 150, 20
    top = 476 if n > 1 else 486
    H = int(top + n * rh + (n - 1) * gap + (100 if n > 1 else 160))
    im = Image.new('RGB', (W, H), (4, 4, 6))
    gl = Image.new('RGB', im.size, (0, 0, 0))
    ImageDraw.Draw(gl).ellipse((W / 2 - min(470, W * 0.44), 60, W / 2 + min(470, W * 0.44), 520), fill=(52, 59, 11))
    im = ImageChops.add(im, gl.filter(ImageFilter.GaussianBlur(150)))
    d = ImageDraw.Draw(im)

    def F(px, names=BLK):
        return _font(fonts, names, int(px))

    def fit(t, names, px, maxw, low=12):
        while px > low and d.textlength(t, font=F(px, names)) > maxw:
            px -= 2
        return F(px, names)

    def crest(path, name, cx, cy, s):
        p = os.path.join(root, path) if path else ''
        if p and os.path.isfile(p):
            cr = Image.open(p).convert('RGBA')
            cr.thumbnail((int(s), int(s)), Image.LANCZOS)
            im.paste(cr, (int(cx - cr.width / 2), int(cy - cr.height / 2)), cr)
            return
        r = s * 0.45
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(34, 34, 40), outline=(90, 90, 96), width=4)
        ini = ''.join(w[0] for w in str(name or '?').split()[:3]).upper()
        d.text((cx, cy), ini, font=F(r * 0.8), fill=WH, anchor='mm')

    d.rectangle((0, 0, W, hb), fill=G1)
    d.text((56, hb / 2), title, font=fit(title, BLK, 58, 700, 22), fill=WH, anchor='lm')
    twn = d.textlength('WON', font=F(50))
    d.rounded_rectangle((W - 56 - twn - 60, 24, W - 56, hb - 24), radius=int((hb - 48) / 2), fill=WH)
    d.text((W - 56 - 30 - twn / 2, hb / 2), 'WON', font=F(50), fill=G1, anchor='mm')
    hx = W / 2 - (120 if streak >= 2 else 0)
    d.text((hx, hb + 30), date_label, font=F(24), fill=GRY, anchor='mm')
    d.text((hx, 262), 'WON', font=F(205), fill=GRN, anchor='mm')
    d.text((hx, 412), f'{float(total or 0):.2f} {"ODDS" if n == 1 else "TOTAL ODDS"}', font=F(46), fill=YEL, anchor='mm')
    m_ = 60
    for i, g in enumerate(legs):
        y = top + i * (rh + gap)
        d.rounded_rectangle((m_, y, W - m_, y + rh), radius=24, fill=CARD, outline=(45, 45, 52), width=2)
        d.rounded_rectangle((m_, y, m_ + 12, y + rh), radius=6, fill=GRN)
        cx, cs = m_ + 46, int(min(70, rh * 0.5))
        crest(g.get('hc'), g.get('home'), cx + cs / 2, y + rh / 2, cs)
        crest(g.get('ac'), g.get('away'), cx + 82 + cs / 2, y + rh / 2, cs)
        rr = 30
        tcx, tcy = W - m_ - 46 - rr, y + rh / 2
        d.ellipse((tcx - rr, tcy - rr, tcx + rr, tcy + rr), fill=(142, 142, 147) if g.get('void') else GRN)   # S3.6 ash
        d.line([(tcx - rr * .45, tcy + rr * .02), (tcx - rr * .1, tcy + rr * .38), (tcx + rr * .5, tcy - rr * .35)],
               fill=WH, width=max(4, int(rr * .22)), joint='curve')
        o = g.get('odds')
        odds = f'{float(o):.2f}' if o else ''
        ox = tcx - rr - 34
        d.text((ox, tcy), odds, font=F(50), fill=YEL, anchor='rm')
        tx = cx + 180
        maxw = ox - d.textlength(odds, font=F(50)) - tx - 40
        mt = f"{g.get('home', '')} vs {g.get('away', '')}"
        d.text((tx, y + rh * 0.34), mt, font=fit(mt, SEMI, 26, int(maxw * 0.9)), fill=GRY, anchor='lm')
        pick = _short_pick(g.get('text', ''), c).upper()
        d.text((tx, y + rh * 0.67), pick, font=fit(pick, BLK, int(c.get('pick_max') or 40), int(maxw), 14), fill=WH, anchor='lm')
    mk = os.path.join(HERE, 'mv_mark.png')
    if os.path.isfile(mk):
        m = Image.open(mk).convert('RGBA')
        m.thumbnail((78, 78), Image.LANCZOS)
        im.paste(m, (int(W / 2 - m.width / 2), int(H - (88 if n > 1 else 118))), m)
    if streak >= 2:                                   # the same box as mv_won9._tray
        x0, y0 = W - 56 - 236, 262 - 78
        lime = (201, 222, 64)
        glow = Image.new('RGBA', im.size, (0, 0, 0, 0))
        ImageDraw.Draw(glow).rounded_rectangle((x0, y0, x0 + 236, y0 + 156), radius=34, fill=lime + (120,))
        im = im.convert('RGBA')
        im.alpha_composite(glow.filter(ImageFilter.GaussianBlur(20)))
        im = im.convert('RGB')
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((x0, y0, x0 + 236, y0 + 156), radius=34, fill=lime)
        d.text((x0 + 118, y0 + 60), str(streak), font=F(86), fill=(0, 0, 0), anchor='mm')
        d.text((x0 + 118, y0 + 122), 'IN A ROW', font=F(31), fill=(0, 0, 0), anchor='mm')
    os.makedirs(os.path.dirname(out), exist_ok=True)
    im.save(out, quality=94)
    return out
