"""Builds the website from the lists that Jake and Max send. Runs on GitHub; see .github/workflows/website.yml.

  build.py look    says whether someone sent a new list (new=yes in GITHUB_OUTPUT)
  build.py build   makes the website in the folder SITE_OUT, and writes last-refresh.json

Each person has a Google Sheet whose cell A1 holds the list; its link is a secret of this repository. When one person's list or
video can't be read, that album stays as it is online, the other is still brought up to date, and the run ends as failed, so that
GitHub sends an email. The logs of this repository are public: never print a link, an id or what a list says.
"""
import csv, hashlib, io, json, os, re, shutil, subprocess, sys, tempfile, urllib.parse, urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE, NEWEST, MOST = Path(__file__).resolve().parent, 7, 40 * 1024 * 1024
PEOPLE = [('jake', 'Jake', 'JC'), ('max', 'Max', 'MB')]
OUT, MADE = Path(os.environ.get('SITE_OUT', 'out')), Path(os.environ.get('SITE_MADE', 'last-refresh.json'))
ONLINE = os.environ.get('SITE_URL', '')
STORAGE = re.compile(os.environ.get('SITE_STORAGE') or r'https://[0-9a-f-]{36}\.frame\.claudeusercontent\.com/_blob/', re.ASCII)
made = json.loads(MADE.read_text()) if MADE.exists() else {}
class Trouble(Exception): pass

def fetch(url, most, what):
    try:
        # Some hosts turn away Python's own name.
        with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'website-refresh/1.0'}), timeout=120) as r: body = r.read(most + 1)
    except (OSError, ValueError) as e: raise Trouble(f'{what} did not open ({getattr(e, "code", "no answer")})') from None
    if len(body) > most: raise Trouble(f'{what} is larger than expected')
    return body
def read(who):
    """The person's list, checked. None when there is no Sheet or nothing in it yet."""
    link = os.environ.get('SHEET_' + who.upper(), '').strip()
    if not link: return None
    found = re.fullmatch(r'(?:https://docs\.google\.com/spreadsheets/(?:u/\d+/)?d/)?([\w-]{20,})(?:/.*)?', link, re.ASCII)
    if not found and not os.environ.get('SITE_TEST'): raise Trouble('The secret is not the link of a Google Sheet')
    raw = fetch(link if os.environ.get('SITE_TEST') else f'https://docs.google.com/spreadsheets/d/{found[1]}/export?format=csv', 400_000, 'The Sheet')
    rows = list(csv.reader(io.StringIO(raw.decode('utf-8', 'replace'))))
    text = rows[0][0] if rows and rows[0] else ''
    if not text: return None
    try: got = json.loads(text)
    except ValueError: raise Trouble('The Sheet holds no list. Share it as: Anyone with the link, Viewer') from None
    name = lambda x: x is None or (isinstance(x, str) and re.fullmatch(r'[\w-]{1,120}', x, re.ASCII))
    if not (isinstance(got, dict) and re.fullmatch(r'[\dT:.Z-]{20,30}', str(got.get('stamp')), re.ASCII) and all(isinstance(got.get(k), list) and len(got[k]) <= 40 for k in ('entries', 'films'))): raise Trouble('The list does not look right')
    if not STORAGE.fullmatch(str(got.get('files'))): raise Trouble('The list does not say where the videos are')
    for v in got['entries'] + got['films']:
        if not (isinstance(v, dict) and v.get('id') and v.get('videoId') and all(name(v.get(k)) for k in ('id', 'videoId', 'posterId'))): raise Trouble('The list names a file oddly')
    try:
        # A vlog has its own day. Another edit goes by the day it was finished.
        videos = [{**v, 'day': datetime.strptime(v['date'], '%Y-%m-%d').strftime('%Y-%m-%d'), 'order': str(v.get('createdAt') or ''), 'title': ''} for v in got['entries']]
        for v in got['films']:
            at = datetime.fromisoformat(v['approvedAt'].replace('Z', '+00:00')).astimezone(ZoneInfo('America/Los_Angeles'))
            videos.append({**v, 'day': at.strftime('%Y-%m-%d'), 'order': v['approvedAt'], 'title': str(v.get('title') or 'Video')[:120]})
    except (KeyError, TypeError, ValueError, AttributeError): raise Trouble('The list has an odd date') from None
    got['videos'] = sorted(videos, key=lambda v: (v['day'], v['order']))[-NEWEST:]
    return got

def look():
    new, bad = False, False
    for who, name, _ in PEOPLE:
        try: got = read(who)
        except Trouble as e: print(f'{name}: {e}'); bad = True; continue
        fresh = bool(got) and got['stamp'] != made.get(who)
        print(f'{name}: ' + ('new list' if fresh else 'nothing new' if got else 'no list yet')); new |= fresh
    # A website that has gone missing is built again from the lists.
    if ONLINE and not new:
        try: fetch(ONLINE + 'data.json', 1_000_000, 'The website')
        except Trouble as e: print(e); new = True
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as f: f.write(f"new={'yes' if new else 'no'}\n")
    if bad and not new: sys.exit(1)

def ffmpeg(*args):
    if subprocess.run(['ffmpeg', '-v', 'quiet', '-y', *args]).returncode: raise Trouble('A video could not be read')
def build():
    media = OUT / 'media'; shutil.rmtree(OUT, ignore_errors=True); shutil.copytree(HERE.parent / 'site', OUT); media.mkdir()
    (OUT / '.nojekyll').touch()
    try: site = json.loads(fetch(ONLINE + 'data.json', 1_000_000, 'The website')) if ONLINE else {}; before = {p['id']: p for p in site['people']} if site else {}
    except (Trouble, ValueError, KeyError, TypeError): site, before = {}, {}
    def online(v):
        for k in ('videoId', 'lightId', 'posterId'):
            if v.get(k):
                if not re.fullmatch(r'[\w.-]{1,160}', v[k], re.ASCII): raise Trouble('The website names a file oddly')
                (media / v[k]).write_bytes(fetch(ONLINE + 'media/' + v[k], MOST * 2, 'A video on the website'))
        return v
    tag = lambda b: hashlib.sha256(b).hexdigest()
    def make(who, got, v, t):
        of = tag((v['videoId'] + str(v.get('posterId'))).encode())[:20]
        # Only these fields are public. No journal text, notes or addresses.
        row = {'id': v['id'], 'date': v['day'], 'createdAt': v['order'], 'title': v['title'], 'duration': v.get('duration') if isinstance(v.get('duration'), (int, float)) else None, 'of': of}
        for old in before.get(who, {}).get('videos', []):
            if old.get('of') == of:
                try: return {**online(old), **row}
                except Trouble: break
        body = fetch(got['files'] + v['videoId'], MOST, 'A video'); src = t / 'video'; src.write_bytes(body); base = f'{who}-{v["day"]}-{tag(body)[:8]}'
        ffmpeg('-i', src, '-map_metadata', '-1', '-map_chapters', '-1', '-c', 'copy', '-movflags', '+faststart', media / f'{base}.mp4')
        ffmpeg('-i', src, '-map_metadata', '-1', '-map_chapters', '-1', '-vf', 'scale=720:-2', '-c:v', 'libx264', '-preset', 'medium', '-crf', '23', '-maxrate', '3500k', '-bufsize', '7000k', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', media / f'{base}-light.mp4')
        row.update(videoId=f'{base}.mp4', lightId=f'{base}-light.mp4', posterId=None)
        if v.get('posterId'):
            (t / 'poster').write_bytes(fetch(got['files'] + v['posterId'], MOST, 'A cover')); ffmpeg('-i', t / 'poster', '-map_metadata', '-1', '-q:v', '2', '-frames:v', '1', media / f'{base}.jpg'); row['posterId'] = f'{base}.jpg'
        return row

    people, bad, look_of = [], False, {}
    for who, name, mark in PEOPLE:
        was = before.get(who) or {'videos': []}
        try:
            got = read(who)
            with tempfile.TemporaryDirectory() as t: videos = [make(who, got, v, Path(t)) for v in got['videos']] if got else []
            cover = (got or {}).get('covers') or {}; cover = {k: str(c)[:20] for k, c in (cover.get('journal') or {}).items() if k in ('color', 'pattern')}
            if got: made[who] = got['stamp']; look_of[who] = got
        except Trouble as e:
            print(f'{name}: {e}. This album stays as it was.'); bad = True
            videos, cover = [online(v) for v in was['videos']], was.get('cover') or {}
        people.append({'id': who, 'name': name, 'mark': mark, 'cover': cover, 'videos': videos})
        print(f'{name}: {len(videos)} videos')
    theme = look_of.get('jake') or site
    (OUT / 'data.json').write_text(json.dumps({'theme': str(theme.get('theme') or 'navy')[:20], 'emblem': str(theme.get('emblem') or 'camera')[:20], 'people': people}, ensure_ascii=False, separators=(',', ':')))
    MADE.write_text(json.dumps(made, indent=1) + '\n')
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a') as f: f.write(f"trouble={'yes' if bad else 'no'}\n")

# Without either link there is nothing to show. Stopping here keeps the website as it is.
if not any(os.environ.get('SHEET_' + who.upper(), '').strip() for who, _, _ in PEOPLE): sys.exit('Neither list is connected. Add the secret SHEET_JAKE or SHEET_MAX.')
{'look': look, 'build': build}[sys.argv[1]]()
