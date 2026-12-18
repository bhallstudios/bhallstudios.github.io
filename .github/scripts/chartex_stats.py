#!/usr/bin/env python3
"""Refresh stats/tiktok-sound.json from the Chartex API. Run once a day by .github/workflows/site.yml.

Needs two repository secrets: CHARTEX_APP_ID and CHARTEX_APP_TOKEN (Chartex > API Dashboard).
Numbers only ever go up: if Chartex sends back a smaller or missing value, the old one is kept,
so the site can never show a wrong drop. Uses about 2 requests a day (~730 a year)."""
import datetime, json, os, sys, urllib.error, urllib.request

SOUND = '7579063896506501943'                      # original sound - THE1
BASE = 'https://api.chartex.com/external/v1/tiktok-sounds/'
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'stats', 'tiktok-sound.json')


def call(url, body=None):
    req = urllib.request.Request(url, method='POST' if body is not None else 'GET',
        data=json.dumps(body).encode() if body is not None else None,
        headers={'X-APP-ID': os.environ['CHARTEX_APP_ID'], 'X-APP-TOKEN': os.environ['CHARTEX_APP_TOKEN'],
                 'Accept': 'application/json', 'Content-Type': 'application/json', 'User-Agent': 'bhallstudios-site'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def last_value(rows, keys):
    """Newest non-empty number among the given keys."""
    for row in reversed(rows or []):
        for k in keys:
            v = row.get(k)
            if isinstance(v, (int, float)) and v > 0:
                return int(v)
    return None


def main():
    data = json.load(open(FILE))
    old = dict(data)

    if not data.get('tracked'):                     # one time: ask Chartex to track the sound (needed for likes)
        try:
            print('track:', call(BASE + 'track/', {'identifier': SOUND, 'scopes': ['track']}).get('data'))
            data['tracked'] = True
        except urllib.error.HTTPError as e:
            print('track failed:', e.code, e.read()[:300])

    try:                                            # running totals for creates and views
        rows = call(BASE + SOUND + '/stats/?mode=total').get('data', {}).get('statistics', [])
        print('total rows:', len(rows), 'last:', {k: v for k, v in (rows[-1] if rows else {}).items() if k != 'countries'})
        creates, views = last_value(rows, ['tiktok-creates']), last_value(rows, ['tiktok-video-views'])
        if creates: data['creates'] = max(creates, data.get('creates', 0))
        if views: data['views'] = max(views, data.get('views', 0))
    except urllib.error.HTTPError as e:
        print('totals failed:', e.code, e.read()[:300])

    try:                                            # likes come with the daily video metrics of tracked sounds
        rows = call(BASE + SOUND + '/stats/?mode=daily&video_metrics=true&limit_by_latest_days=3').get('data', {}).get('statistics', [])
        last = rows[-1] if rows else {}
        print('daily keys:', sorted(last.keys()))
        like_keys = [k for k in last if 'like' in k.lower()]
        likes = last_value(rows, like_keys)
        if likes: data['likes'] = max(likes, data.get('likes', 0))
    except urllib.error.HTTPError as e:
        print('likes failed:', e.code, e.read()[:300])

    if any(data.get(k) != old.get(k) for k in ('views', 'likes', 'creates', 'tracked')):
        data['updated'] = datetime.datetime.utcnow().strftime('%Y-%m-%d')
        json.dump(data, open(FILE, 'w'), indent=2)
        open(FILE, 'a').write('\n')
    print('now:', {k: data.get(k) for k in ('views', 'likes', 'creates', 'updated')})


if __name__ == '__main__':
    sys.exit(main())
