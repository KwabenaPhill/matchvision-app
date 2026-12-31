# -*- coding: utf-8 -*-
"""CLOUD POSTER (Sure Stake 707 and Match Vision) - runs on GitHub, not on the laptop.

Every 5 minutes GitHub runs this file (3.8: also the win tickets, cloud_wins.py) (.github/workflows/post.yml runs .github/cloud_post.py). It reads cloud/<today>.json,
written by the laptop bot, and posts every item that is due and not posted yet, CLOUD GRACE minutes after its time
(so the laptop always goes first when it is on). Then it writes "posted": "cloud" into the file, so the laptop never
posts it again. The bot token is a GitHub SECRET called TG_TOKEN: nobody can read it, not even this file's readers.

Nothing to change here. Python 3 only, no extra parts.
"""
import os
import sys
import json
import glob
import datetime
import urllib.request
import urllib.parse
import uuid
import mimetypes
import time
import subprocess
import html
import re
import socket

TOKEN = os.environ.get('TG_TOKEN', '').strip()
BASE = os.environ.get('TG_BASE', 'https://api.telegram.org')
TME = os.environ.get('TME_BASE', 'https://t.me/s')            # the public page of the channel
ROOT = os.environ.get('CLOUD_ROOT') or os.getcwd()          # the repository (GitHub runs it from there)


def tg(method, params, files=None):
    url = f'{BASE}/bot{TOKEN}/{method}'
    params = {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else str(v)) for k, v in params.items()
              if v is not None}
    if files:
        bnd = uuid.uuid4().hex
        body = b''
        for k, v in params.items():
            body += f'--{bnd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode('utf-8')
        for k, path in files.items():
            with open(path, 'rb') as f:
                data = f.read()
            ct = mimetypes.guess_type(path)[0] or 'image/jpeg'
            body += (f'--{bnd}\r\nContent-Disposition: form-data; name="{k}"; filename="{os.path.basename(path)}"\r\n'
                     f'Content-Type: {ct}\r\n\r\n').encode('utf-8') + data + b'\r\n'
        body += f'--{bnd}--\r\n'.encode()
        req = urllib.request.Request(url, data=body, headers={'Content-Type': f'multipart/form-data; boundary={bnd}'})
    else:
        req = urllib.request.Request(url, data=urllib.parse.urlencode(params).encode('utf-8'))
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            j = json.loads(r.read().decode('utf-8'))
    except urllib.error.HTTPError as ex:
        j = json.loads(ex.read().decode('utf-8') or '{}')
    if not j.get('ok'):
        raise RuntimeError(f'Telegram: {j.get("description")}')
    return j['result']


def post(item):
    chat, text, bold = item['chat'], item.get('text') or '', bool(item.get('html'))
    anim = os.path.join(ROOT, item['animation']) if item.get('animation') else ''
    if anim and os.path.isfile(anim):                 # 3.21: the morning GIF (or short video) with its words
        extra = {'parse_mode': 'HTML'} if bold else {}
        if anim.lower().endswith(('.gif', '.mp4')):   # 3.24: a silent mp4 plays like a GIF
            return tg('sendAnimation', {'chat_id': chat, 'caption': text[:1000], **extra}, {'animation': anim})
        return tg('sendVideo', {'chat_id': chat, 'caption': text[:1000], **extra}, {'video': anim})
    pics = [os.path.join(ROOT, p) for p in item.get('images') or []]
    pics = [p for p in pics if os.path.isfile(p)]
    extra = {'parse_mode': 'HTML'} if bold else {}
    if pics and len(text) <= 1000:
        if len(pics) == 1:
            return tg('sendPhoto', {'chat_id': chat, 'caption': text, **extra}, {'photo': pics[0]})
        media = [{'type': 'photo', 'media': f'attach://p{i}', **({'caption': text, **extra} if i == 0 else {})}
                 for i in range(len(pics))]
        return tg('sendMediaGroup', {'chat_id': chat, 'media': media}, {f'p{i}': p for i, p in enumerate(pics)})
    if pics:
        if len(pics) == 1:
            tg('sendPhoto', {'chat_id': chat}, {'photo': pics[0]})
        else:
            tg('sendMediaGroup', {'chat_id': chat, 'media': [{'type': 'photo', 'media': f'attach://p{i}'} for i in range(len(pics))]},
               {f'p{i}': p for i, p in enumerate(pics)})
    return tg('sendMessage', {'chat_id': chat, 'text': text[:4000], 'disable_web_page_preview': 'true', **extra})


def lost(ex):
    """S14.70 (audit 16): True = Telegram may have the post (only its answer did not come back). A clear "no" from
    Telegram or a connection that was never made is False: that one surely did not go."""
    why = getattr(ex, 'reason', None)
    return not isinstance(ex, RuntimeError) and not isinstance(why or ex, (socket.gaierror, ConnectionRefusedError))


def on_channel(chat, text, since):
    """S14.70: the message number when the public channel shows this post since <since>, 0 = not there, None = cannot be read."""
    plain = lambda s: re.sub(r'[^a-z0-9]+', '', html.unescape(re.sub(r'<[^>]+>', ' ', s)).lower())
    want = plain(re.split(r'https?://', text or '')[0])[:40]
    try:
        req = urllib.request.Request(f'{TME}/{chat.lstrip("@")}', headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=20) as r:
            page = r.read().decode('utf-8', 'replace')
    except Exception as ex:
        print(f'  the channel could not be read ({type(ex).__name__}).')
        return None
    if 'tgme_widget_message_wrap' not in page:
        return None
    for b in page.split('tgme_widget_message_wrap')[1:]:
        t, n = re.search(r'datetime="(\d{4}-\d\d-\d\dT\d\d:\d\d)', b), re.search(r'data-post="[^"/]+/(\d+)"', b)
        if t and n and t.group(1) >= since[:16] and (not want or want in plain(b)):
            return int(n.group(1))
    return 0


def _ids(r):
    """4.51.0 (N2): the message ids Telegram gave a post, so the laptop's results can reply to it."""
    rs = r if isinstance(r, list) else [r]
    return [x['message_id'] for x in rs if isinstance(x, dict) and isinstance(x.get('message_id'), int)]


def unlock(enc):
    """3.25: the Vision Premium post is locked in the public file with the bot key; only this job can open it."""
    import base64
    import hashlib
    import hmac
    data = base64.b64decode(enc)
    nonce, tag, ct = data[:16], data[16:48], data[48:]
    key = hashlib.sha256(('mv-premium|' + TOKEN).encode()).digest()
    if not hmac.compare_digest(tag, hmac.new(key, nonce + ct, hashlib.sha256).digest()):
        raise RuntimeError('the Premium post could not be opened (another bot key?)')
    out = bytearray()
    i = 0
    while len(out) < len(ct):
        out += hashlib.sha256(key + nonce + i.to_bytes(8, 'big')).digest()
        i += 1
    return json.loads(bytes(a ^ b for a, b in zip(ct, out)).decode('utf-8'))


def private_copies(sec, day, r):
    """S14.223: the members who chose Private Message get the VIP post too (their own server sends it; no member is known
    here). Never stops a post."""
    import hashlib
    import hmac
    mid = (_ids(r) or [None])[0]
    if not sec.get('pm_url') or not mid or not (day or {}).get('date'):
        return
    sig = hmac.new(TOKEN.encode(), f'pm|{day["date"]}|{sec["chat"]}|{mid}'.encode(), hashlib.sha256).hexdigest()
    body = json.dumps({'date': day['date'], 'room': str(sec['chat']), 'mid': mid, 'sig': sig}).encode()
    for k in range(2):
        try:
            req = urllib.request.Request(sec['pm_url'], data=body, headers={'Content-Type': 'application/json', 'User-Agent': 'MatchVisionBot/5 (cloud)'})
            with urllib.request.urlopen(req, timeout=60) as x:
                j = json.loads(x.read().decode('utf-8') or '{}')
            print(f'  private messages: {j.get("copied")} sent, {j.get("failed")} not.')
            return
        except Exception as ex:
            print(f'  private messages: no answer ({type(ex).__name__}).')
            time.sleep(5 * (1 - k))


def post_locked(item, day=None):
    import base64
    import tempfile
    sec = unlock(item['enc'])
    if day is not None:                               # 3.32: the VISION PREMIUM sticker before every Premium post
        sticker(day, 'premium', sec.get('chat'), tag=item.get('id', ''))
    tmp = None
    if sec.get('img'):
        fd, tmp = tempfile.mkstemp(suffix='.jpg')
        with os.fdopen(fd, 'wb') as f:
            f.write(base64.b64decode(sec['img']))
    tmps = []                                         # 5.25.0 #32: 'imgs' = several cards, ONE album (the VIP SLIPS message)
    for b in sec.get('imgs') or []:
        fd, t_ = tempfile.mkstemp(suffix='.jpg')
        with os.fdopen(fd, 'wb') as f:
            f.write(base64.b64decode(b))
        tmps.append(t_)
    try:
        extra = {'parse_mode': 'HTML'} if sec.get('html') else {}
        anim = os.path.join(ROOT, sec['anim']) if sec.get('anim') else ''   # 3.28: the VIP morning animation
        photo = os.path.join(ROOT, sec['photo']) if sec.get('photo') else ''   # 4.96.0: the VIP App post
        if photo and os.path.isfile(photo):
            kb = {'inline_keyboard': [[{'text': b[0], 'url': b[1]} for b in row] if isinstance(row[0], list)
                                      else [{'text': row[0], 'url': row[1]}] for row in sec.get('button') or []]}
            r = tg('sendPhoto', {'chat_id': sec['chat'], 'caption': (sec.get('text') or '')[:1000], **extra,
                                 **({'reply_markup': kb} if kb['inline_keyboard'] else {})}, {'photo': photo})
            mid = r.get('message_id') if isinstance(r, dict) else None
            if mid and sec.get('pin'):
                try:
                    tg('pinChatMessage', {'chat_id': sec['chat'], 'message_id': mid, 'disable_notification': 'true'})
                except Exception as ex:
                    print(f'  not pinned: {ex}')
            gone = []
            if sec.get('delete_from') and day is not None:   # 4.96.0: the 01:00 VIP App post goes, the new one is last
                it0 = next((x for x in day.get('posts') or [] if x.get('id') == sec['delete_from']), None)
                gone = [i for i in (it0 or {}).get('msg_ids') or [] if isinstance(i, int) and i != mid]
                for i in gone:
                    try:
                        tg('deleteMessage', {'chat_id': sec['chat'], 'message_id': i})
                    except Exception as ex:
                        print(f'  old post not deleted: {ex}')
            for i in sec.get('unpin') or []:          # every older VIP App post unpinned: one pin only
                if isinstance(i, int) and i != mid and i not in gone:
                    try:
                        tg('unpinChatMessage', {'chat_id': sec['chat'], 'message_id': i})
                    except Exception:
                        pass
            return r
        if anim and os.path.isfile(anim):
            return tg('sendAnimation', {'chat_id': sec['chat'], 'caption': (sec.get('text') or '')[:1000], **extra},
                      {'animation': anim})
        if tmps:                                      # the words under the first card, like the laptop's album
            media = [dict({'type': 'photo', 'media': f'attach://p{i}'},
                          **({'caption': (sec.get('text') or '')[:1000], **extra} if i == 0 else {})) for i in range(len(tmps))]
            r = tg('sendMediaGroup', {'chat_id': sec['chat'], 'media': media}, {f'p{i}': t_ for i, t_ in enumerate(tmps)})
            private_copies(sec, day, r)
            return r
        if tmp:
            r = tg('sendPhoto', {'chat_id': sec['chat'], 'caption': (sec.get('text') or '')[:1000], **extra}, {'photo': tmp})
            private_copies(sec, day, r)
            return r
        return tg('sendMessage', {'chat_id': sec['chat'], 'text': sec.get('text') or '', **extra})
    finally:
        for t_ in ([tmp] if tmp else []) + tmps:
            try:
                os.remove(t_)
            except OSError:
                pass


def wide_photo(full):
    """3.32 (Philip, 1 Nov: "the sticker is small, make it as long as today's picks"): the sticker as a WIDE picture,
    1280 wide like the posts (a Telegram sticker is never wider than 512)."""
    try:
        from PIL import Image
        sk = Image.open(full).convert('RGBA')
        k = 1280 / sk.width
        sk = sk.resize((1280, max(1, int(sk.height * k))), Image.LANCZOS)
        pad = 6 if sk.height <= 140 else 20
        bg = Image.new('RGB', (1280, sk.height + 2 * pad), (11, 12, 14))
        bg.paste(sk, (0, pad), sk)
        out = os.path.join(ROOT, '.github', '_sticker_wide.jpg')
        bg.save(out, quality=92)
        return out
    except Exception as ex:
        print(f'Wide sticker not made ({ex}): the small sticker goes.')
        return None


def sticker(day, kind, chat, tag=''):
    """3.20.1: the TODAY'S GAMES / NEW VIDEO / RESULTS sticker just before that post, once a day (laptop off too).
    3.32: VISION PREMIUM before every Premium post (tag = which post)."""
    path = (day.get('stickers') or {}).get(kind)
    sent = day.setdefault('stickers_sent', [])
    key = f'{kind} {tag}'.strip()
    if not path or key in sent or not chat:
        return
    full = os.path.join(ROOT, path)
    if not os.path.isfile(full):
        return
    try:
        wide = wide_photo(full) if day.get('sticker_photo', False) else None
        if not wide:                                  # 3.33.2 (Philip): a real sticker, 512 wide at most
            try:
                from PIL import Image
                sk = Image.open(full).convert('RGBA')
                if sk.width > 512:
                    sk = sk.resize((512, max(1, int(sk.height * 512 / sk.width))), Image.LANCZOS)
                    full = os.path.join(ROOT, '.github', '_sticker_512.webp')
                    sk.save(full, 'WEBP', lossless=True)
            except Exception:
                pass
        if wide:
            tg('sendPhoto', {'chat_id': chat}, {'photo': wide})
        else:
            tg('sendSticker', {'chat_id': chat}, {'sticker': full})
        sent.append(key)
        print(f'{day.get("date")}: {kind} sticker sent by the cloud.')
    except Exception as ex:
        print(f'{day.get("date")}: {kind} sticker not sent ({ex}).')


def gap_wait(day, chat, now):
    """3.25 (Philip): never two channel posts closer than POST GAP minutes (10)."""
    last = (day.get('last_post') or {}).get(str(chat))
    if not last:
        return False
    try:
        return now < datetime.datetime.fromisoformat(last) + datetime.timedelta(minutes=int(day.get('post_gap', 0) or 0))
    except ValueError:
        return False


def gap_mark(day, chat, now):
    day.setdefault('last_post', {})[str(chat)] = now.isoformat(timespec='seconds')


def _waits(day, it, ignore=None):
    """4.96.0: True while a post this one comes after ('after': an id or a list of ids) is not out yet."""
    deps = it.get('after') or []
    deps = [deps] if isinstance(deps, str) else list(deps)
    for d in deps:
        if d == ignore:
            continue
        dep = next((x for x in day.get('posts') or [] if x.get('id') == d), None)
        if dep is not None and not dep.get('posted'):
            return True
        mins = int(it.get('after_minutes') or 0)       # 5.0.0 (#506, Philip 18 Dec 01:16 "post it like 10 minutes after,
        if dep is not None and mins and dep.get('posted_at'):   # so that the games will be able to load"): the VIP
            try:                                        # App post waits N minutes after TODAY'S GAMES went out
                t0 = datetime.datetime.fromisoformat(str(dep['posted_at']))
                if datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) < t0 + datetime.timedelta(minutes=mins):
                    return True
            except ValueError:
                print(f'{it.get("id")}: the time of {d} could not be read ({dep.get("posted_at")}), no wait.')
        elif dep is not None and mins:                  # S14.10: posted, but nobody knows when = the minutes count from its own time
            if datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None) < \
                    datetime.datetime.fromisoformat(it['at']) + datetime.timedelta(minutes=mins):
                return True
    return False


def app_shows(date_iso):
    """S14.10 (Philip 22 Dec "when the person go, everything will be available there"): the LIVE app already has this day."""
    try:
        import time
        import urllib.request
        with urllib.request.urlopen('https://kwabenaphill.github.io/matchvision-app/feed.json?t=%d' % time.time(), timeout=20) as r:
            j = json.loads(r.read().decode('utf-8'))
    except Exception as ex:                             # the page could not be read: the copy in the repository decides
        print(f'live app not read ({ex}): the copy here is used.')
        with open(os.path.join(ROOT, 'feed.json'), encoding='utf-8') as f:
            j = json.load(f)
    return any(isinstance(d, dict) and d.get('date') == date_iso for d in j.get('days') or [])


def main():
    if not TOKEN:
        print('No TG_TOKEN secret: nothing posted (see GUIDE.txt, one-time setup).')
        return 0
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)   # Ghana time = GMT
    changed = []
    for path in sorted(glob.glob(os.path.join(ROOT, 'cloud', '*.json'))):
        name = os.path.basename(path)[:10]
        if name not in (now.date().isoformat(), (now - datetime.timedelta(hours=6)).date().isoformat()):
            continue
        with open(path, encoding='utf-8') as f:
            day = json.load(f)
        if day.get('paused'):
            print(f'{name}: paused, nothing posted.')
            continue
        grace = datetime.timedelta(minutes=int(day.get('grace_minutes', 10)))
        dirty = False
        for it in day.get('posts') or []:
            if it.get('posted'):
                continue
            at = datetime.datetime.fromisoformat(it['at'])
            latest = datetime.datetime.fromisoformat(it['latest']) if it.get('latest') else None
            if now < at + grace:
                continue
            if latest and now > latest:
                print(f'{name} {it["id"]}: too late (after {it["latest"]}), not posted.')
                it['posted'] = 'missed'
                dirty = True
                continue
            if _waits(day, it):                        # 4.96.0: the VIP App post waits for TODAY'S GAMES / the VIP picks
                continue
            sk = next((x for x in day.get('posts') or [] if it.get('skip_if_due') and x.get('id') == it['skip_if_due']), None)
            if sk and (sk.get('posted') or (now >= datetime.datetime.fromisoformat(sk['at']) + grace and
                                            not _waits(day, sk, ignore=it.get('id')))):   # S14.10: out already counts too
                it['posted'] = 'skipped'               # 4.96.0: POST 2 is due already: POST 1 is not sent (never twice)
                it.pop('enc', None)
                dirty = True
                print(f'{name} {it["id"]}: not sent, {sk["id"]} goes now instead.')
                continue
            if gap_wait(day, it.get('chat'), now):
                continue                               # 3.25: 10 minutes after the last post on this channel
            try:
                if it.get('need_day') and not app_shows(it['need_day']):
                    print(f'{name} {it["id"]}: waits, the live app does not show {it["need_day"]} yet.')
                    continue
            except Exception as ex:
                print(f'{name} {it["id"]}: waits, the app could not be checked ({ex}).')
                continue
            if it.get('maybe'):                        # S14.70: its answer was lost: look on the channel, never guess
                there = on_channel(it.get('chat') or '', it.get('text'), it['maybe'])
                late = now > datetime.datetime.fromisoformat(it['maybe']) + datetime.timedelta(minutes=15)
                if there is None and not late:
                    print(f'{name} {it["id"]}: may be on the channel, waits until the channel can be read.')
                    continue
                if there != 0:
                    it.update(posted='cloud', posted_at=it.pop('maybe'), msg_ids=[there] if there else [])
                    gap_mark(day, it.get('chat'), now)
                    dirty = True
                    print(f'{name} {it["id"]}: IS on the channel (only the answer was lost).')
                    continue
                it.pop('maybe')
                print(f'{name} {it["id"]}: is NOT on the channel: posted now.')
            try:
                if it.get('enc'):                      # 3.25: Vision Premium (locked)
                    r = post_locked(it, day)
                else:
                    if it.get('id') in ('games', 'video'):
                        sticker(day, it['id'], it.get('chat'))
                    r = post(it)
                    gap_mark(day, it.get('chat'), now)
                it['msg_ids'] = _ids(r)                # 4.51.0 N2: results reply to this post
                it.pop('enc', None)                    # opened and posted: the locked words leave the file
                it['posted'] = 'cloud'
                it['posted_at'] = now.isoformat(timespec='minutes')
                print(f'{name} {it["id"]}: POSTED by the cloud.')
            except Exception as ex:
                if lost(ex) and str(it.get('chat') or '').startswith('@') and not it.get('enc'):
                    it['maybe'] = now.isoformat(timespec='minutes')
                print(f'{name} {it["id"]}: could not post ({ex}). Next run ' + ('looks on the channel.' if it.get('maybe') else 'tries again.'))
            dirty = True
        if day.get('morning_sent') is None and any(x.get('id') == 'morning' and x.get('posted') for x in day.get('posts') or []):
            day['morning_sent'] = True
            dirty = True
        if os.environ.get('CLOUD_WINS', '1') == '0':
            if dirty:
                with open(path, 'w', encoding='utf-8') as f:
                    json.dump(day, f, ensure_ascii=False, indent=1, sort_keys=True)
                changed.append(path)
            continue
        try:                                           # 3.8: win tickets when a match is over (laptop off too)
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import cloud_wins
            chat_w = day.get('win_chat') or ''

            def tg_r(method, params, files=None):      # 3.20.1: the RESULTS sticker before the first result
                if method in ('sendPhoto', 'sendMediaGroup', 'sendMessage') and str(params.get('chat_id')) == str(chat_w):
                    if gap_wait(day, chat_w, now):         # 3.25: the gap: the next round posts it
                        raise RuntimeError('waiting for the gap between posts')
                    sticker(day, 'results', chat_w)
                    _g = (day.get('reply_video', True) and next((x for x in day.get('posts') or [] if x.get('id') == 'video'
                                                                 and x.get('msg_ids')), None)) or \
                        next((x for x in day.get('posts') or [] if x.get('id') == 'games' and x.get('msg_ids')), None)   # 10-3: the video first
                    if _g and day.get('reply_results', True) and 'reply_to_message_id' not in params:
                        params = dict(params, reply_to_message_id=_g['msg_ids'][0],   # 4.51.0 N2: a reply to the
                                      allow_sending_without_reply='true')              # day's games post
                    r = tg(method, params, files)
                    gap_mark(day, chat_w, now)
                    return r
                return tg(method, params, files)
            tg_w = tg_r
            if cloud_wins.run(day, now, ROOT, tg_w, print):
                dirty = True
            if cloud_wins.banker(day, now, ROOT, tg_w, print, lost, on_channel):  # 3.9.3: the banker win at once
                dirty = True
            if cloud_wins.results(day, now, tg_w, print):     # 3.8.1: the end-of-day results too
                dirty = True
            if cloud_wins.day_stats(day, now):               # 3.10: numbers for the weekly recap
                dirty = True
        except Exception as ex:
            print(f'{name}: win tickets problem ({ex}).')
        try:                                           # S14.443: the VIP slip results (laptop off): the room, a WON one on the channel
            import cloud_slips
            if cloud_slips.run(day, now, ROOT, tg, unlock, lost, lambda chat: gap_wait(day, chat, now)):
                dirty = True
        except Exception as ex:
            print(f'{name}: slip results problem ({type(ex).__name__}).')
        if dirty:
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(day, f, ensure_ascii=False, indent=1, sort_keys=True)
            changed.append(path)
    try:                                               # 3.10: Sunday weekly recap (laptop off)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import cloud_wins
        if cloud_wins.weekly(ROOT, now, tg, print, lost, on_channel):
            changed.append('weekly')
    except Exception as ex:
        print(f'Weekly recap problem ({ex}).')
    print('Changed:', changed or 'nothing')
    return 0


def _git(*args):
    return subprocess.run(['git'] + list(args), cwd=ROOT, capture_output=True, text=True)


def _code():
    """S14.434 (28 Dec 05:00: the VIP SLIPS went out as words only): what the poster's own files look like on the disk."""
    out = {}
    for n in ('cloud_post.py', 'cloud_wins.py', 'cloud_alive.py', 'won_new.py', 'one_card.py', 'cloud_live.py', 'cloud_slips.py', 'mv_settle.py'):
        try:
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), n), 'rb') as f:
                out[n] = f.read()
        except OSError:
            out[n] = b''
    return out


def _new_code(was, end):
    """S14.434: this job stays awake for almost 6 hours, so a new version of its files was used hours late. When they
    changed (and are whole), the job starts again with them, after the posts of this minute, for the time it has left."""
    now = _code()
    left = (end - time.time()) / 60
    if now == was or left < 1:
        return
    try:
        for n, b in now.items():
            compile(b, n, 'exec')
        if not now['cloud_post.py'].strip():
            return
    except (SyntaxError, ValueError) as ex:
        print(f'New poster files are not whole ({type(ex).__name__}): the old ones go on.')
        return
    print('New poster files: this job goes on with them now.')
    sys.stdout.flush()
    os.execv(sys.executable, [sys.executable, os.path.abspath(__file__), '--wait', f'{left:.2f}'])


def wait_loop(minutes):
    """3.21 (Philip: "it posted at 8:40, it should be 7:00"): GitHub starts timed jobs late (often 30 to 60 minutes), so
    ONE job now stays awake for hours and looks every minute: every post goes out on its minute. The next job starts
    as soon as this one ends (one at a time, never two posting together)."""
    end = time.time() + minutes * 60
    was = _code()                                     # S14.434
    _git('config', 'user.name', 'cloud-poster')
    _git('config', 'user.email', 'cloud-poster@users.noreply.github.com')
    try:                                              # S14.438: live scores while the laptop is silent, next to the posts
        import cloud_live
        cloud_live.start(ROOT, lambda t: tg('sendMessage', {'chat_id': os.environ.get('TG_CHAT', ''), 'text': t}))
    except Exception as ex:
        print(f'Live scores not started: {type(ex).__name__}')
    loops = 0
    while True:
        # 3.32 (Philip: "05:00 exactly, not even 1 second more"): get the newest file a few seconds BEFORE the minute,
        # then wait for second 0 and post at once
        wait = 60 - time.time() % 60
        if wait > 8:
            time.sleep(wait - 8)
        _git('pull', '--rebase', '-X', 'theirs', '-q')
        time.sleep(max(0.0, 60 - time.time() % 60) if time.time() % 60 > 30 else 0)
        os.environ['CLOUD_WINS'] = '1' if loops % 3 == 0 else '0'    # the scoreboards every 3 minutes
        try:
            main()
        except Exception as ex:
            print(f'Round problem: {ex}')
        if loops % 5 == 0:                            # 5.13 S5.20 (BOT-03-19): the "laptop bot is down" check every 5
            try:                                      # minutes, here in the job that always runs (GitHub skips most
                import cloud_alive                    # timed runs of alive.yml; it stays as a spare). cloud_alive
                cloud_alive.main()                    # keeps its state in cloud/alive-state.json: ONE down message
            except Exception as ex:                   # and ONE back message, whichever job sees it first
                print(f'Alive check problem: {type(ex).__name__}')
        new = _git('status', '--porcelain', 'cloud').stdout.strip()
        if new:
            _git('add', 'cloud')
            _git('commit', '-q', '-m', 'cloud: posted')
        if new or _git('rev-list', '@{u}..HEAD').stdout.strip():   # S14.489 (141): a save GitHub refused goes again every minute
            for _i in range(5):
                if _git('push', '-q').returncode == 0:
                    break
                _git('pull', '--rebase', '-X', 'theirs', '-q')
                time.sleep(4)
        loops += 1
        if time.time() > end:
            break
        _new_code(was, end)                           # S14.434: never hours on an old version again


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == '--wait':
        wait_loop(float(sys.argv[2]))
        sys.exit(0)
    sys.exit(main())
