#!/usr/bin/env python3
"""Refresh stats/tiktok-sound.json from the Chartex API. Run once a day by .github/workflows/site.yml.

Needs two repository secrets: CHARTEX_APP_ID and CHARTEX_APP_TOKEN (Chartex > API Dashboard).
Totals only ever go up: if Chartex sends back a smaller or missing value, the old one is kept,
so the site can never show a wrong drop. It also keeps the day-by-day history Chartex sends
(for the growth chart on the site). Uses 2 requests a day (~730 a year)."""
import datetime, json, os, sys, urllib.error, urllib.request

SOUND = '7579063896506501943'                      # original sound - THE1
BASE = 'https://api.chartex.com/external/v1/tiktok-sounds/'
FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'stats', 'tiktok-sound.json')
KEEP_DAYS = 120                                    # how much history the site keeps
# Chartex's own totals on Dec 17, 2026 (its dashboard). From here on, each day's new views and likes are added on top.
SEED = {'date': '2026-12-17', 'views': 2752255, 'likes': 572776}
SETTLED_AFTER = 30                                 # days; older daily numbers no longer change, so they fold into the base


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


def numbers_only(row):
    """A row's date plus its plain number fields (drops nested data such as countries)."""
    out = {'date': str(row.get('date', ''))[:10]}
    for k, v in row.items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out[k] = int(v)
    return out


def merge(old_rows, new_rows):
    """Merge two day-by-day lists by date; newer data wins; keep the latest KEEP_DAYS days."""
    by_date = {r['date']: r for r in (old_rows or []) if r.get('date')}
    for r in new_rows:
        if r.get('date'):
            by_date[r['date']] = {**by_date.get(r['date'], {}), **r}
    return [by_date[d] for d in sorted(by_date)][-KEEP_DAYS:]


def main():
    data = json.load(open(FILE))
    old = json.loads(json.dumps(data))

    if not data.get('tracked'):                     # one time: ask Chartex to track the sound (needed for video metrics)
        try:
            print('track:', call(BASE + 'track/', {'identifier': SOUND, 'scopes': ['track']}).get('data'))
            data['tracked'] = True
        except urllib.error.HTTPError as e:
            print('track failed:', e.code, e.read()[:300])

    try:                                            # running totals (creates, and views when Chartex has them)
        rows = [numbers_only(r) for r in call(BASE + SOUND + '/stats/?mode=total').get('data', {}).get('statistics', [])]
        print('total rows:', len(rows), 'first:', rows[:1], 'last 3:', rows[-3:])
        creates, views = last_value(rows, ['tiktok-creates']), last_value(rows, ['tiktok-video-views'])
        if creates: data['creates'] = max(creates, data.get('creates', 0))
        if views: data['views'] = max(views, data.get('views', 0))
        data['history'] = merge(data.get('history'), rows)
    except urllib.error.HTTPError as e:
        print('totals failed:', e.code, e.read()[:300])

    try:                                            # daily video metrics of the tracked sound (views, likes, shares, saves, comments)
        rows = [numbers_only(r) for r in call(BASE + SOUND + '/stats/?mode=daily&video_metrics=true&limit_by_latest_days=90').get('data', {}).get('statistics', [])]
        print('daily rows:', len(rows), 'last 3:', rows[-3:])
        data['daily'] = merge(data.get('daily'), rows)
        # Chartex's daily figures are per-day counts. Total = the Dec 17 base + every day after it.
        # Days older than SETTLED_AFTER fold into the base, so the total never depends on trimmed history.
        base = data.setdefault('base', dict(SEED))
        if data['daily']:
            newest = datetime.date.fromisoformat(data['daily'][-1]['date'])
            cutoff = (newest - datetime.timedelta(days=SETTLED_AFTER)).isoformat()
            for r in data['daily']:
                if base['date'] < r['date'] <= cutoff:
                    base['views'] += r.get('tiktok-video-views', 0)
                    base['likes'] += r.get('tiktok-video-likes', 0)
                    base['date'] = r['date']
            after = [r for r in data['daily'] if r['date'] > base['date']]
            for key, field in (('views', 'tiktok-video-views'), ('likes', 'tiktok-video-likes')):
                data[key] = max(base[key] + sum(r.get(field, 0) for r in after), data.get(key, 0))
    except urllib.error.HTTPError as e:
        print('daily failed:', e.code, e.read()[:300])

    if data != old:
        data['updated'] = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d')
        with open(FILE, 'w') as f:
            json.dump(data, f, indent=1, separators=(',', ':'))
            f.write('\n')
    print('now:', {k: data.get(k) for k in ('views', 'likes', 'creates', 'updated')}, 'base:', data.get('base'),
          'history days:', len(data.get('history', [])), 'daily days:', len(data.get('daily', [])))


if __name__ == '__main__':
    sys.exit(main())
