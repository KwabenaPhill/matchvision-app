# -*- coding: utf-8 -*-
"""MATCH VISION 3.25 (Philip, 27 Oct 2026): "it should understand any result ... Benfica -1 ... it shouldn't ask me".

settle(text, gh, ga, home, away, hh=None, ha=None) -> 'won' / 'lost' / 'void' / None (cannot tell: corners, cards,
goal minutes, or words it does not know). Used by the laptop results, the live FULL TIME messages, the cloud poster and
(the same rules in JavaScript) the phone app. No other module is needed, so the cloud can use this file on its own.

Rules (Asian handicap, like SportyBet's "Handicap" with a whole number = money back on the exact line):
  Benfica -1: wins by 2 or more = won, wins by exactly 1 = void, draw or loss = lost.  -1.5: wins by 2 = won.
  Draw no bet: draw = void.   Combos ("Roma to win & over 1.5", "win and BTTS"): every part must win.
"""
import functools
import re
import unicodedata

COMMON = {'fc', 'cf', 'sc', 'ac', 'as', 'afc', 'club', 'de', 'la', 'le', 'the', 'real', 'city', 'united', 'utd',
          'sporting', 'athletic', 'atletico', 'inter', 'cd', 'ud', 'rc', 'sv', 'vfb', 'vfl', 'fk', 'sk', 'if', 'bk',
          'town', 'county', 'rovers', 'wanderers', 'albion', 'hotspur', 'olympique', 'stade', 'saint', 'st', 'san',
          'santa', 'deportivo', 'racing', 'dynamo', 'dinamo', 'young', 'boys', 'and', 'of', 'al', 'el', 'cp', 'ss'}


def _plain(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    return re.sub(r'\s+', ' ', s).strip()


# words that belong to a market, never to a team's name (S14.68)
MARKET = set('home away to or draw over under win wins winning won not no yes nil clean sheet by with without and either both half '
             'halves 1st 2nd first second ht ft dnb btts gg ng team teams score scores goal goals corner corners card cards booking '
             'bookings handicap asian european hcap ah total double chance in the match any at least exactly more most less fewer than '
             'lead leads leading concede qualify advance keep odd even early late minute minutes range correct result time full'.split())


def _drop_extra(q, caps):
    """S14.68 (audit 14, 25 Nov Bayern): "Bayern M\u00fcnchen" for "Bayern Munich", "Club Brugge KV" for "Club Brugge": the words
    of the name that are left beside the tag go, so the market is read as written. Only words with a capital letter in the
    pick (or a year like 04 / 1860; any word when the caller made the pick small letters), never a market word."""
    def ok(ws):
        return all((w in caps or re.fullmatch(r'\d{2,4}', w)) and w not in MARKET for w in ws.split())
    q = re.sub(r'\b(home|away)((?: [a-z0-9]+){1,3}?)(?= (?:to|or|over|under|draw|dnb|wins?|clean|[+-]\d)|$)',
               lambda m: m.group(1) if ok(m.group(2)) else m.group(0), q)
    return re.sub(r'(^|\b(?:half|and|or) |[&|:;,] ?)((?:[a-z0-9]+ ){1,3}?)(home|away)\b',
                  lambda m: m.group(1) + m.group(3) if ok(m.group(2)) else m.group(0), q)


def _tag_teams(q, home, away, caps=()):
    """Team names (full or one telling word, "Roma" for "AS Roma") become 'home' / 'away'."""
    h, a = _plain(home), _plain(away)
    names = [(h, 'home'), (a, 'away')]
    hw = [w for w in re.findall(r'[a-z0-9]+', h) if len(w) >= 3 and w not in COMMON]
    aw = [w for w in re.findall(r'[a-z0-9]+', a) if len(w) >= 3 and w not in COMMON]
    names += [(w, 'home') for w in hw if w not in aw] + [(w, 'away') for w in aw if w not in hw]
    for name, tag in sorted(names, key=lambda x: -len(x[0])):
        if len(name) >= 3:
            q = re.sub(r'(?<![a-z0-9])' + re.escape(name) + r'(?![a-z0-9])', tag, q)
    q = re.sub(r'\b(home|away)( (home|away))+\b', lambda m: m.group(1), q)      # "as home" leftovers
    return _drop_extra(re.sub(r'\b(?:as|fc|ac|sc|cf|afc)\s+(home|away)\b', r'\1', q), caps)


def _clean(text, home, away):
    q = _plain(text)
    q = re.sub(r'@\s*\d+(?:\.\d+)?', ' ', q)                     # "@1.62"
    q = re.sub(r'\(\s*\d+\.\d+\s*\)', ' ', q)                    # "(1.62)" odds, never "(-1)"
    q = q.replace('(', ' ').replace(')', ' ')
    q = _tag_teams(q, home, away, set(re.findall(r'[a-z0-9]+', _plain(' '.join(w for w in str(text or '').split() if w[:1].isupper() or str(text).islower())))))
    # 3.70 (Philip 14 Nov, all the bookmaker markets): multigoals "2-3" / "2 or 3 goals", highest scoring half, HT/FT
    q = re.sub(r'\bmulti ?goals?\s*(\d+)\s*(?:-|to|or)\s*(\d+)\b', r' range \1 \2 ', q)
    q = re.sub(r'\b(\d+)\s*(?:-|to|or)\s*(\d+)\s+goals\b', r' range \1 \2 ', q)
    q = re.sub(r'\bhighest scoring half\b', ' hsh ', q)
    q = re.sub(r'\b(?:ht\s*/\s*ft|half ?time\s*/\s*full ?time)\b', ' htft ', q)
    q = re.sub(r'\b(asian handicap|european handicap|handicap|hcap|ah)\b', ' ', q)
    q = re.sub(r'\b(goals?|full ?time|ft|match result|1x2|total|the match|in the match)\b', ' ', q)
    q = re.sub(r'\bboth teams to score\b|\bboth teams score\b|\bgg\b', ' btts ', q)
    q = re.sub(r'\bbtts\s*[-:]?\s*yes\b', 'btts', q)
    q = re.sub(r'\bbtts\s*[-:]?\s*no\b|\bng\b|\bno goal goal\b', 'btts_no', q)
    q = re.sub(r'\b(home|away) team\b', r'\1', q)
    q = re.sub(r'\bto win\b|\bwins?\b|\bvictory\b', ' win ', q)
    q = re.sub(r'\bdraw no bet\b|\bdnb\b', ' dnb ', q)
    q = re.sub(r'\b(home|away) & (?:(?!(?:' + '|'.join(MARKET) + r'|btts_no)\b)[a-z]+ ?)+', r'\1 ', q)   # S14.489 (126): "Brighton & Hove Albion"
    q = re.sub(r'[|:;,]', ' ', q)
    return re.sub(r'\s+', ' ', q).strip()


def _ah(margin, line):
    def one(l):
        v = margin + l
        return 'won' if v > 0 else ('lost' if v < 0 else 'void')
    if abs((line * 4) % 2 - 1) < 1e-9:                          # quarter lines -0.25, -0.75: half on each side
        x, y = one(line - 0.25), one(line + 0.25)
        if x == y:
            return x
        return 'won' if 'won' in (x, y) else 'lost'
    return one(line)


def _one(q, gh, ga, hh, ha):
    """One condition. 'home' / 'away' are already in place of the team names."""
    tot = gh + ga
    q = q.strip()
    if not q:
        return None
    if re.search(r'corner|card|booking|offside|shot|foul|throw', q):
        return None
    # --- 3.70: the new markets that need both halves (before the 1st / 2nd half rules)
    m = re.search(r'\brange (\d+) (\d+)\b', q)
    if m:
        lo_, hi_ = sorted((int(m.group(1)), int(m.group(2))))
        return 'won' if lo_ <= tot <= hi_ else 'lost'
    if re.search(r'\bhsh\b', q):
        if hh is None or ha is None:
            return None
        h1, h2 = hh + ha, tot - hh - ha
        if re.search(r'\b(1st|first)\b', q):
            return 'won' if h1 > h2 else 'lost'
        if re.search(r'\b(2nd|second)\b', q):
            return 'won' if h2 > h1 else 'lost'
        if re.search(r'\b(equal|draw|tie|same|x)\b', q):
            return 'won' if h1 == h2 else 'lost'
        return None
    m = re.search(r'\bhtft\s*(home|away|draw|x|1|2)\s*/\s*(home|away|draw|x|1|2)\b', q)
    if m:
        if hh is None or ha is None:
            return None
        def res(a, b):
            return 'home' if a > b else ('away' if b > a else 'draw')
        w = {'1': 'home', '2': 'away', 'x': 'draw'}
        want1, want2 = w.get(m.group(1), m.group(1)), w.get(m.group(2), m.group(2))
        return 'won' if res(hh, ha) == want1 and res(gh, ga) == want2 else 'lost'
    m = re.search(r'\b(home|away)\s*(?:to )?score in both halves\b', q)
    if m:
        if hh is None or ha is None:
            return None
        a1, a2 = (hh, gh - hh) if m.group(1) == 'home' else (ha, ga - ha)
        return 'won' if a1 > 0 and a2 > 0 else 'lost'
    if re.search(r'\bin both halves\b', q) and not re.search(r'\b(home|away|btts)\b', q):
        if hh is None or ha is None:
            return None
        return 'won' if hh + ha > 0 and tot - hh - ha > 0 else 'lost'
    # --- 2nd half / 1st half: judge the same words on that half's score
    if re.search(r'\b(2nd half|second half|2h)\b', q):
        if hh is None or ha is None:
            return None
        r = re.sub(r'\b(2nd half|second half|2h)\b', ' ', q)
        return _one(r, gh - hh, ga - ha, None, None)
    if re.search(r'\b(1st half|first half|half ?time|ht|1h)\b', q) and not re.search(r'\bht ?/ ?ft\b|half ?time ?/ ?full', q):
        if hh is None or ha is None:
            return None
        r = re.sub(r'\b(1st half|first half|half ?time|ht|1h)\b', ' ', q)
        return _one(r, hh, ha, None, None)
    # --- correct score
    m = re.search(r'(?:correct score\s*)?\b(\d{1,2})\s*[-:]\s*(\d{1,2})\b', q)
    if m and not re.search(r'[+-]\d', q.replace(m.group(0), '')):
        if 'correct score' in q or re.fullmatch(r'\s*(?:correct score\s*)?\d{1,2}\s*[-:]\s*\d{1,2}\s*', q):
            return 'won' if (gh, ga) == (int(m.group(1)), int(m.group(2))) else 'lost'
    # --- draw no bet
    m = re.search(r'\b(home|away)\s*dnb\b|\bdnb\s*(home|away)\b', q)
    if m:
        side = m.group(1) or m.group(2)
        if gh == ga:
            return 'void'
        return 'won' if (gh > ga) == (side == 'home') else 'lost'
    # --- handicap: "home -1", "away +1.5", "-1 home"
    m = re.search(r'\b(home|away)\s*([+-]\s*\d+(?:\.\d+)?)', q) or re.search(r'([+-]\s*\d+(?:\.\d+)?)\s*(home|away)\b', q)
    if m:
        side, line = (m.group(1), m.group(2)) if m.group(1) in ('home', 'away') else (m.group(2), m.group(1))
        line = float(line.replace(' ', ''))
        margin = gh - ga if side == 'home' else ga - gh
        return _ah(margin, line)
    # --- win to nil / clean sheet / to score / team over-under
    m = re.search(r'\b(home|away)\s*win to nil\b', q)
    if m:
        a, b = (gh, ga) if m.group(1) == 'home' else (ga, gh)
        return 'won' if a > b and b == 0 else 'lost'
    m = re.search(r'\b(home|away)\s*clean sheet\b', q)
    if m:
        return 'won' if (ga if m.group(1) == 'home' else gh) == 0 else 'lost'
    m = re.search(r'\b(home|away)\s*(?:to )?score\b', q)
    if m and 'not' not in q:
        return 'won' if (gh if m.group(1) == 'home' else ga) > 0 else 'lost'
    m = re.search(r'\b(home|away)\s*(?:not to score|no score)\b', q)
    if m:
        return 'won' if (gh if m.group(1) == 'home' else ga) == 0 else 'lost'
    m = re.search(r'\b(home|away)\s*(over|under)\s*(\d+(?:\.\d+)?)', q)
    if m:
        tg = gh if m.group(1) == 'home' else ga
        L = float(m.group(3))
        return _ah(tg, -L) if m.group(2) == 'over' else _ah(-tg, L)   # 5.10.4 FIX-WHOLE-LINE: whole line (Over 1.0) = refund at the line
    m = re.search(r'\b(home|away)\s*win (?:either|any) half\b', q)
    if m:
        if hh is None:
            return None
        s1 = (hh - ha) if m.group(1) == 'home' else (ha - hh)
        s2 = ((gh - hh) - (ga - ha)) if m.group(1) == 'home' else ((ga - ha) - (gh - hh))
        return 'won' if s1 > 0 or s2 > 0 else 'lost'
    m = re.search(r'\b(home|away)\s*win both halves\b', q)
    if m:
        if hh is None:
            return None
        s1 = (hh - ha) if m.group(1) == 'home' else (ha - hh)
        s2 = ((gh - hh) - (ga - ha)) if m.group(1) == 'home' else ((ga - ha) - (gh - hh))
        return 'won' if s1 > 0 and s2 > 0 else 'lost'
    m = re.search(r'\bwin by (\d+)\b', q)
    if m and re.search(r'\b(home|away)\b', q):
        side = re.search(r'\b(home|away)\b', q).group(1)
        mg = gh - ga if side == 'home' else ga - gh
        return 'won' if mg >= int(m.group(1)) else 'lost'
    # --- total goals
    m = re.search(r'\b(over|under)\s*(\d+(?:\.\d+)?)', q)
    if m:
        L = float(m.group(2))
        return _ah(tot, -L) if m.group(1) == 'over' else _ah(-tot, L)   # 5.10.4 FIX-WHOLE-LINE: Under 3.0 at 3 goals = refund
    m = re.search(r'\bexactly (\d+)\b|\bexact (\d+)\b', q)
    if m:
        return 'won' if tot == int(m.group(1) or m.group(2)) else 'lost'
    if re.search(r'\bodd\b', q):
        return 'won' if tot % 2 == 1 else 'lost'
    if re.search(r'\beven\b', q):
        return 'won' if tot % 2 == 0 else 'lost'
    if 'btts_no' in q:
        return 'lost' if gh > 0 and ga > 0 else 'won'
    if re.search(r'\bbtts\b', q):
        return 'won' if gh > 0 and ga > 0 else 'lost'
    if re.search(r'\bno goals?\b|^0\s*-\s*0$', q):
        return 'won' if tot == 0 else 'lost'
    # --- double chance and 1X2
    if re.search(r'\b(1x|home or draw|draw or home|home x)\b', q):
        return 'won' if gh >= ga else 'lost'
    if re.search(r'\b(x2|draw or away|away or draw)\b', q):
        return 'won' if ga >= gh else 'lost'
    if re.search(r'\b(12|home or away|away or home|no draw|either team win)\b', q):
        return 'won' if gh != ga else 'lost'
    if re.fullmatch(r'(draw|x)', q) or re.fullmatch(r'draw\s*', q):
        return 'won' if gh == ga else 'lost'
    if re.fullmatch(r'(home|1)( win)?', q) or (re.search(r'\bhome\b', q) and re.search(r'\bwin\b', q)):
        return 'won' if gh > ga else 'lost'
    if re.fullmatch(r'(away|2)( win)?', q) or (re.search(r'\baway\b', q) and re.search(r'\bwin\b', q)):
        return 'won' if ga > gh else 'lost'
    if re.fullmatch(r'home', q):
        return 'won' if gh > ga else 'lost'
    if re.fullmatch(r'away', q):
        return 'won' if ga > gh else 'lost'
    return None


_H = r'(?:(?:1st|2nd|first|second) half|half ?time|ht|1h|2h)'
_N = r'\d+(?:\.\d+)?'
_BASE = (r'(?:s win|s|draw|x|1|2|[12] win|1x|x2|12|s or draw|draw or s|s or s|s x|x s|no draw|either s win|s dnb|dnb s|s ?[+-] ?N|[+-] ?N s|s N|'
         r'(?:s )?(?:over|under) N|btts|btts_no|s (?:to )?score|s (?:not to|no) score|s clean sheet|odd|even|exact(?:ly)? N|\d+ ?- ?\d+)').replace('N', _N)
_KNOWN = re.compile(r'(?:' + _BASE + '|' + _BASE + ' ' + _H + '|' + _H + ' ' + _BASE + r'|s win to nil|s win (?:either|any) half|s win both halves|'
                    r's (?:to )?score in both halves|(?:over 0\.5 |score )?in both halves|range \d+ \d+|correct score \d+ ?[-:] ?\d+|'
                    r'hsh (?:' + _H + r'|1st|2nd|first|second|equal|draw|tie|same|x)|htft ?(?:s|draw|x|1|2) ?/ ?(?:s|draw|x|1|2)|s to qualify)')


@functools.lru_cache(4096)
def known(text, home, away):
    """S14.489 (131): True = these words are a kind of pick the rules fully know; False = he is asked, never a guess from a part of
    the words. Any name that is left beside the team (or instead of it) is taken as a team."""
    q = re.sub(r'\bdouble chance\b', ' ', _clean(text, home, away))
    if re.search(r'\btotal\b.*\d ?- ?\d', _plain(text)) or ('both halves' in q and re.search(r'\bwin\b.*(?:&|\band\b|\+ |\bwith\b)', q)):
        return False                                   # "Total goals 2-4"; "to win both halves & ..."
    if re.search(r'corner|card|booking', q):
        return True                                    # numbers of the match statistics: judged elsewhere
    q = re.sub(r'\b[a-z]{1,3}-(home|away)\b', r'\1', q)   # "Al-Nassr"
    out = []
    for w in q.split():
        team = w in ('home', 'away') or (re.fullmatch(r"[a-z][a-z.'-]*", w) and w not in MARKET and w not in ('btts_no', 'range', 'hsh', 'htft', 'x', '&', 'h'))
        if not team:
            out.append(re.sub(r'\b(?:home|away)\b', 's', w))
        elif not out or out[-1] != 's':
            out.append('s')
    parts = [p.strip() for p in re.split(r'\s(?:&|and|\+|with)\s', ' ' + ' '.join(out) + ' ') if p.strip()]
    return bool(parts) and all(_KNOWN.fullmatch(p) for p in parts)


def settle(text, gh, ga, home, away, hh=None, ha=None):
    """'won' / 'lost' / 'void' / None for a FINISHED match (gh, ga = full time goals; hh, ha = half time)."""
    try:
        gh, ga = int(gh), int(ga)
    except (TypeError, ValueError):
        return None
    try:
        hh = int(hh) if hh is not None else None
        ha = int(ha) if ha is not None else None
    except (TypeError, ValueError):
        hh = ha = None
    q = _clean(text, home, away)
    if not q or not known(text, home, away):           # S14.489 (131): words it does not fully know are never guessed
        return None
    mq = re.match(r'^(home|away) to qualify$', q)    # 4.99.2 (Philip 15 Dec 23:48, Predictor 14.8 "<team> to qualify
    if mq:                                            # (knockouts only)"): a win in the 90 minutes = through; level
        if gh == ga:                                  # after 90 = decided by extra time or penalties, so not judged
            return None                               # here (asked)
        return 'won' if (gh > ga) == (mq.group(1) == 'home') else 'lost'
    # combos: every part must win ("home win & over 1.5", "win and btts", "home or draw + under 3.5")
    parts = [p.strip() for p in re.split(r'\s(?:&|and|\+|with)\s', ' ' + q + ' ') if p.strip()]
    if len(parts) > 1 and not re.search(r'\bwin both halves\b', q):
        rs = [_one(p, gh, ga, hh, ha) for p in parts]
        if any(r == 'lost' for r in rs):
            return 'lost'
        if any(r is None for r in rs):
            return None
        return 'void' if any(r == 'void' for r in rs) else 'won'
    # "or" between two different picks (not a double chance): one of them is enough
    if re.search(r'\bor\b', q) and not re.search(r'(home or draw|draw or home|draw or away|away or draw|home or away|away or home)', q):
        rs = [_one(p, gh, ga, hh, ha) for p in re.split(r'\bor\b', q) if p.strip()]
        if 'won' in rs:
            return 'won'
        if rs and all(r == 'lost' for r in rs):
            return 'lost'
        return None
    return _one(q, gh, ga, hh, ha)


def won_bool(text, gh, ga, home, away, hh=None, ha=None):
    """True / False / None for the old callers. A VOID (money back) counts as won: the slip goes on."""
    r = settle(text, gh, ga, home, away, hh, ha)
    return {'won': True, 'void': True, 'lost': False}.get(r)
