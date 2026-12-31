# -*- coding: utf-8 -*-
"""S14.438 (Philip 28 Dec 2026 "the live score, it doesn't update when my laptop is off ... It should always update"): while the laptop
is silent this helper (GitHub, always on) reads API-Football and sends the scores to the live server, signed with the bot key. The
laptop sends them itself when it is on: then nothing is asked here. The key is the locked secret AF_KEY: never printed, never in a file."""
import datetime
import hashlib
import hmac
import json
import os
import threading
import time
import urllib.parse
import urllib.request

AF = os.environ.get('AF_BASE', 'https://v3.football.api-sports.io')
API = os.environ.get('LIVE_API', 'https://mv-vip.matchvision707.workers.dev')
KEEP = 800                     # requests left for the laptop (games sheet, results)
GAP, SLOW, SEND = 20, 600, 30  # seconds: asked while our games play / after them / sent to the live server
FINAL = ('FT', 'AET', 'PEN', 'PST', 'CANC', 'ABD', 'AWD', 'WO')
G = {'asked': 0, 'games': {}, 'left': None, 'bad': 0, 'told': '', 'at': 0, 'day': ''}


def _open(req, timeout=15):
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), r.headers


def ours(root, now):
    """Our games of today and yesterday evening that are not in the app's feed as finished: [(kick-off, date)]."""
    with open(os.path.join(root, 'feed.json'), encoding='utf-8') as f:
        feed = json.load(f)
    out = []
    for d in feed.get('days') or []:
        for m in d.get('matches') or []:
            try:
                ko = datetime.datetime.fromisoformat(f"{m.get('date') or d['date']}T{str(m.get('kickoff'))[:5]}")
            except (KeyError, ValueError):
                continue
            if ko - datetime.timedelta(minutes=3) <= now <= ko + datetime.timedelta(hours=14) and \
                    (m.get('live') or {}).get('st') not in ('FT', 'CANC', 'PST'):
                out.append(ko)
    return out


def slim(x):
    f = x.get('fixture') or {}
    st = f.get('status') or {}
    return {'fixture': {'id': f.get('id'), 'date': f.get('date'), 'status': {'short': st.get('short'), 'elapsed': st.get('elapsed')}},
            'teams': {k: {'name': ((x.get('teams') or {}).get(k) or {}).get('name') or ''} for k in ('home', 'away')},
            'goals': x.get('goals') or {}, 'league': {'name': (x.get('league') or {}).get('name') or ''},
            'score': {k: (x.get('score') or {}).get(k) for k in ('halftime', 'fulltime')}}


def ask(date, kos, key):
    """The day's games that kick off within an hour of one of ours and have started."""
    q = urllib.parse.urlencode({'date': date, 'timezone': 'Africa/Accra'})
    body, hd = _open(urllib.request.Request(f'{AF}/fixtures?{q}', headers={'x-apisports-key': key}))
    j = json.loads(body.decode('utf-8'))
    if j.get('errors'):
        raise RuntimeError('API-Football said no')     # its words can hold the account: never printed
    left = str(hd.get('x-ratelimit-requests-remaining') or '')
    G['left'] = int(left) if left.isdigit() else G['left']
    out = []
    for x in j.get('response') or []:
        f = x.get('fixture') or {}
        if ((f.get('status') or {}).get('short') or 'NS') in ('NS', 'TBD'):
            continue
        ko = datetime.datetime.fromisoformat(str(f.get('date'))).replace(tzinfo=None)
        if any(abs((ko - k).total_seconds()) <= 3600 for k in kos):
            out.append(slim(x))
    return out


def send(body, token):
    """Signed with the bot key, like the VIP private copies. Returns the server's answer."""
    raw = json.dumps(dict(body, t=int(time.time() * 1000)), separators=(',', ':')).encode('utf-8')
    sig = hmac.new(token.encode(), b'live|' + hashlib.sha256(raw).hexdigest().encode(), hashlib.sha256).hexdigest()
    ans, _ = _open(urllib.request.Request(API + '/cloud/live', data=raw, method='POST',
                   headers={'Content-Type': 'application/json', 'X-Sig': sig, 'User-Agent': 'mv-cloud'}))
    return json.loads(ans.decode('utf-8'))


def step(root, key, token, tell=None, now=None):
    """One look. Returns the seconds to wait."""
    now = now or datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)   # Ghana time = GMT
    kos = ours(root, now)
    if not kos:
        G['games'] = {}
        return 60
    if send({'peek': 1}, token).get('laptop'):         # the laptop sends them itself
        G['games'], G['bad'] = {}, 0
        return SEND
    playing = any(k <= now + datetime.timedelta(minutes=3) and now <= k + datetime.timedelta(minutes=170) for k in kos)
    if time.time() - G['asked'] >= (GAP if playing else SLOW) and (G['left'] is None or G['left'] > KEEP or G['day'] != now.date().isoformat()):
        G['asked'], G['day'] = time.time(), now.date().isoformat()
        try:
            for d in sorted({k.date().isoformat() for k in kos}):
                G['games'][d] = ask(d, [k for k in kos if k.date().isoformat() == d], key)
            G['at'], G['bad'] = time.time(), 0
        except Exception as ex:
            G['bad'] += 1
            print(f'Live scores: not read ({type(ex).__name__}), try {G["bad"]}.')
            if G['bad'] >= 15 and playing and tell and G['told'] != now.date().isoformat():
                G['told'] = now.date().isoformat()
                tell('⚠️ Live scores: the laptop is off and the cloud cannot read the scores either. I keep trying by myself.')
    games = [x for d in G['games'].values() for x in d]
    if playing and time.time() - G['at'] > 180:        # too old to call live: only the finished ones stay
        games = [x for x in games if x['fixture']['status']['short'] in FINAL]
    if games:
        send({'games': games[:1200], 'left': G['left'], 'age_ms': int(min(60, time.time() - G['at']) * 1000) if playing else 0}, token)
    return GAP if playing else SEND


def loop(root, tell=None):
    key, token = os.environ.get('AF_KEY', '').strip(), os.environ.get('TG_TOKEN', '').strip()
    if not key or not token:
        print('Live scores with the laptop off: no AF_KEY secret yet, nothing is asked.')
        return
    while True:
        try:
            wait = step(root, key, token, tell)
        except Exception as ex:
            print(f'Live scores: {type(ex).__name__}.')   # never the text: it could hold an address with a key
            wait = 30
        time.sleep(wait)


def start(root, tell=None):
    threading.Thread(target=loop, args=(root, tell), daemon=True).start()
