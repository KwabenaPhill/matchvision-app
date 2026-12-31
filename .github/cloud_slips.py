# -*- coding: utf-8 -*-
"""S14.443 (Philip 28 Dec 2026, approved): the result of a VIP slip (SAFE 3 / SOLID 5) with the laptop off. When the last game of a slip
is over and the laptop did not take it (it writes 'laptop' in the day file first), this helper posts the same card and words in the VIP
room; a WON slip then goes to the channel, a lost one never. The slip is locked in the public file with the bot key. This log is public:
no pick, no team and no score is ever printed here."""
import datetime
import os
import tempfile

import cloud_live
import cloud_wins as W

OVER, OFF = ('FT', 'AET', 'PEN'), ('PST', 'CANC', 'ABD')


def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else None


def af_game(leg, games):
    """This leg in the API-Football list: both names and the kick-off (75 minutes) must fit, and only one game may fit."""
    ko, hit = datetime.datetime.fromisoformat(leg['ko']), []
    for x in games:
        try:
            t = datetime.datetime.fromisoformat(str(x['fixture']['date'])).replace(tzinfo=None)
            h, a = x['teams']['home']['name'], x['teams']['away']['name']
        except (KeyError, TypeError, ValueError):
            continue
        if h and a and abs((t - ko).total_seconds()) <= 4500 and W._same(leg['home'], h) and W._same(leg['away'], a):
            hit.append((h.lower() == leg['home'].lower() and a.lower() == leg['away'].lower(), x))
    best = [x for exact, x in hit if exact] or [x for _e, x in hit]
    return best[0] if len(best) == 1 else None


def leg_result(leg, games, espn, sec):
    """'won' / 'lost' / 'void', or None: it still plays, or only the laptop can say (corners, cards)."""
    x = af_game(leg, games)
    if x is not None:
        st = str((x['fixture'].get('status') or {}).get('short') or '')
        if st in OFF:
            return 'void' if sec.get('void_won', True) else None
        if st not in OVER:
            return None
        sc = x.get('score') or {}
        ft, ht = sc.get('fulltime') or {}, sc.get('halftime') or {}
        if st == 'FT' and _int(ft.get('home')) is None:
            ft = x.get('goals') or {}
        g = {'gh': _int(ft.get('home')), 'ga': _int(ft.get('away')), 'hh': _int(ht.get('home')), 'ha': _int(ht.get('away'))}
    else:
        g = W.find(espn(W.day_key(leg['ko'])), leg)
        if g and g.get('off'):                         # S14.489 (127)
            return 'void' if sec.get('void_won', True) else None
        if not g or not g['done']:
            return None
    if g['gh'] is None or g['ga'] is None:
        return None
    r = W.wonp(leg, leg, g)
    if r is None:
        return None
    if r and sec.get('moneyback', True):
        if W.money_back(leg, leg, g):
            return 'void'
    return 'won' if r else 'lost'


def card(sec, res, root, fonts=None):
    """The same picture as on the laptop (one_card.vip_won): the won games first, then a refund, then the lost ones."""
    import one_card
    from PIL import Image
    pics = {}
    for leg in sec['legs']:
        for n, p in ((leg['h'], leg.get('hc')), (leg['a'], leg.get('ac'))):
            p = os.path.join(root, p) if p else ''
            pics[n] = Image.open(p).convert('RGBA') if p and os.path.isfile(p) else None
    order = {'won': 0, 'void': 1, 'lost': 2}
    two = sorted(zip(sec['legs'], res), key=lambda q: order[q[1]])
    rows = [(leg['h'], leg['a'], leg['pick'], leg['odds'], {'won': True}.get(r, r)) for leg, r in two]
    n, won = len(res), len(res) - res.count('lost')
    im = one_card.vip_won(sec['title'], sec['day'], rows, pics.get, fonts or W.FONTS, 'WON' if won == n else f'{won}/{n} WON',
                          ('TOTAL ODDS', sec['total']) if won == n else ('GAMES WON', f'{won} OF {n}'))
    fd, out = tempfile.mkstemp(suffix='.jpg')
    os.close(fd)
    im.convert('RGB').save(out, quality=94)
    return out


def _photo(tg, chat, pic, words, reply=None):
    p = {'chat_id': chat, 'caption': words[:1024], 'parse_mode': 'HTML'}
    if reply:
        p.update(reply_to_message_id=reply, allow_sending_without_reply='true')
    return tg('sendPhoto', p, {'photo': pic})['message_id']


def _in_room(day, it):
    """The slip itself is in the room (posted by the laptop or by the cloud): only then it gets a result."""
    p = next((x for x in day.get('posts') or [] if x.get('id') == it['id']), {})
    return bool(it.get('in_room') or p.get('posted') in ('cloud', 'laptop')), (p.get('msg_ids') or [None])[0]


def _channel(day, it, sec, pic, now, tg, lost):
    """A WON slip goes from the room to the channel, then 'Not A Member Yet?' once, under the newest win."""
    chan, mid = sec['chan'], (it.get('msg_ids') or [None])[0]
    it['fwd'] = 'cloud'                                # said before it is sent: never twice
    new = None
    try:
        if mid:
            new = tg('forwardMessage', {'chat_id': chan, 'from_chat_id': sec['room'], 'message_id': mid})['message_id']
    except Exception as ex:
        if lost(ex):
            return
    if not new:
        try:
            new = _photo(tg, chan, pic(), sec['words'][-1])
        except Exception as ex:
            if not lost(ex):
                it['fwd'] = 'due'                      # not sent: the next round tries again
            return
    it['fwd_ids'] = [new]
    day.setdefault('last_post', {})[str(chan)] = now.isoformat(timespec='seconds')
    if not sec.get('join'):
        return
    for old in day.get('slip_join') or sec.get('join_old') or []:
        try:
            tg('deleteMessage', {'chat_id': chan, 'message_id': old})
        except Exception:
            pass                                       # already gone
    try:
        it['join_ids'] = day['slip_join'] = [tg('sendMessage', {'chat_id': chan, 'text': sec['join'], 'parse_mode': 'HTML', 'reply_to_message_id': new,
                                               'allow_sending_without_reply': 'true', 'disable_web_page_preview': 'true'})['message_id']]
    except Exception as ex:
        print(f'  join words under the slip not sent ({type(ex).__name__}).')


def run(day, now, root, tg, unlock, lost=lambda ex: False, wait_channel=lambda chat: False, fonts=None):
    """One look at every slip of the day. True = the day file changed."""
    changed, cache = False, {}

    def espn(d):
        if d not in cache:
            try:
                cache[d] = W.espn_day(d)
            except Exception:
                cache[d] = []
        return cache[d]
    for it in day.get('slip_results') or []:
        if not it.get('enc') or (it.get('posted') and it.get('fwd') != 'due'):
            continue
        here, reply = _in_room(day, it)
        if not here:
            continue
        pic = None
        try:
            sec = unlock(it['enc'])
            last = max(datetime.datetime.fromisoformat(leg['ko']) for leg in sec['legs'])
            end = max(last, datetime.datetime.fromisoformat(sec['last_all'])) if sec.get('last_all') else last
            if not last + datetime.timedelta(minutes=95) <= now <= end + datetime.timedelta(hours=12):
                continue
            games = [x for d in list(cloud_live.G['games'].values()) for x in d]
            res = [leg_result(leg, games, espn, sec) for leg in sec['legs']] if not it.get('posted') else ['won'] * len(sec['legs'])
            if None in res:
                continue
            won = len(res) - res.count('lost')
            if not it.get('posted'):
                if sec.get('last_all'):                # S14.507: a win at once; the rest after the last VIP game of the day, some minutes apart
                    if won < len(res) and now < end + datetime.timedelta(minutes=150):
                        continue
                    if any(x.get('posted') == 'cloud' and x.get('posted_at') and now < datetime.datetime.fromisoformat(x['posted_at']) + datetime.timedelta(minutes=int(sec.get('gap') or 0))
                           for x in day.get('slip_results') or []):
                        continue
                if not it.get('seen'):                 # the laptop goes first: it has 'wait' minutes to take it
                    it['seen'] = now.isoformat(timespec='minutes')
                    changed = True
                if now < datetime.datetime.fromisoformat(it['seen']) + datetime.timedelta(minutes=int(sec.get('wait', 20))):
                    continue
                pic = card(sec, res, root, fonts)
                try:
                    it['msg_ids'] = [_photo(tg, sec['room'], pic, sec['words'][won], sec.get('reply') or reply)]
                except Exception as ex:
                    if not lost(ex):
                        raise
                    it['msg_ids'] = []                 # the answer was lost: it may be there, so never a second time
                it.update(posted='cloud', posted_at=now.isoformat(timespec='minutes'))
                if won == len(res) and sec.get('forward'):
                    it['fwd'] = 'due'
                else:
                    it.pop('enc')
                changed = True
                print(f'{day.get("date")} {it["id"]}: its result was posted by the cloud.')
            if it.get('fwd') == 'due' and not wait_channel(sec['chan']):
                _channel(day, it, sec, lambda: pic or card(sec, res, root, fonts), now, tg, lost)
                changed = True
                if it['fwd'] != 'due':
                    it.pop('enc', None)
        except Exception as ex:
            print(f'{day.get("date")} {it.get("id")}: slip result not posted ({type(ex).__name__}), tried again.')
        finally:
            if pic:
                try:
                    os.remove(pic)
                except OSError:
                    pass
    return changed
