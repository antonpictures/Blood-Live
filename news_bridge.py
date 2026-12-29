#!/usr/bin/env python3
"""News bridge for Blood Live — gives the cast real headlines (Susan is the news lady).

Reads public RSS feeds (no API key, no cost) and writes:
  /tmp/blood-live-news.txt        latest top headlines (source + headline), refreshed every 5 min
  /tmp/blood-live-news-topic.txt  on-topic headlines for whatever was just discussed
                                    (Blood Live writes the spoken text to /tmp/blood-live-news-ask.txt)

Blood Live reads these files into every host prompt with strict rules: cite the source
by name, never read URLs, never invent facts, say "can't confirm yet" when it is not there.
Feeds: Google News Top Stories, BBC News, BBC World, NPR News (all public RSS).
"""
import argparse
import html
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NEWS_FILE = os.environ.get('BLOOD_LIVE_NEWS_FILE', '/tmp/blood-live-news.txt')
TOPIC_FILE = os.environ.get('BLOOD_LIVE_NEWS_TOPIC_FILE', '/tmp/blood-live-news-topic.txt')
ASK_FILE = os.environ.get('BLOOD_LIVE_NEWS_ASK_FILE', '/tmp/blood-live-news-ask.txt')
LOG_PATH = os.environ.get('BLOOD_LIVE_NEWS_LOG', '/tmp/blood-live-news.log')
USER_AGENT = 'Mozilla/5.0 (Macintosh; Intel Mac OS X) BloodLiveNews/1.0'

TOP_FEEDS = [
    ('https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en', 'Google News'),
    ('https://feeds.bbci.co.uk/news/rss.xml', 'BBC News'),
    ('https://feeds.bbci.co.uk/news/world/rss.xml', 'BBC World'),
    ('https://feeds.npr.org/1001/rss.xml', 'NPR News'),
]

GOOGLE_SEARCH = 'https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en'

# Words that are conversation filler, not a news topic.
STOP = {
    'hey', 'hi', 'hello', 'the', 'a', 'an', 'and', 'or', 'but', 'is', 'are', 'was', 'were',
    'be', 'been', 'being', 'do', 'does', 'did', 'have', 'has', 'had', 'can', 'could',
    'would', 'should', 'will', 'shall', 'may', 'might', 'must', 'to', 'of', 'in', 'on',
    'at', 'by', 'for', 'with', 'from', 'about', 'as', 'into', 'like', 'that', 'this',
    'these', 'those', 'it', 'its', 'you', 'your', 'we', 'us', 'our', 'they', 'them',
    'their', 'he', 'she', 'his', 'her', 'i', 'me', 'my', 'what', 'whats', "what's",
    'who', 'whom', 'whose', 'where', 'when', 'why', 'how', 'which', 'there', 'here',
    'not', 'no', 'yes', 'ok', 'okay', 'so', 'well', 'now', 'just', 'very', 'really',
    'please', 'thanks', 'thank', 'man', 'bro', 'dude', 'guys', 'everybody', 'everyone',
    'say', 'tell', 'talk', 'speak', 'ask', 'check', 'update', 'latest', 'news', 'headlines',
    'show', 'live', 'right', 'going', 'gonna', 'want', 'know', 'think', 'read', 'give',
    'get', 'got', 'let', 'lets', "let's", 'out', 'up', 'down', 'back', 'one', 'two',
    'ice', 'iceman', 'susan', 'benji', 'dario', 'muse', 'bishop', 'george', 'everybody',
    'stop', 'start', 'hear', 'heard', 'good', 'morning', 'afternoon', 'evening', 'night',
    'welcome', 'thanks', 'congratulations', 'scene', 'scenes', 'intro', 'again', 'next',
    'random', 'auto', 'list', 'restart', 'happened', 'happening', 'things', 'thing',
    'play', 'replay', 'start', 'stop', 'muse', 'musesay', 'say', 'something', 'else', 'anything',
    'need', 'needs', 'connect', 'help', "doesn't", 'dont', "don't", 'quote', 'remember',
    'read', 'transfer', 'drop', 'speak', 'version', 'talk', 'give', 'gimme', 'come', 'ready',
}


def log(msg):
    try:
        with open(LOG_PATH, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def clean(text, maxlen=180):
    text = html.unescape(str(text or ''))
    text = re.sub(r'<[^>]+>', ' ', text)
    text = ' '.join(text.split())
    return text[:maxlen].strip()


def fetch_rss(url, timeout=12):
    req = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept': 'application/rss+xml, application/xml, text/xml, */*'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    root = ET.fromstring(raw)
    items = []
    for it in root.findall('.//item'):
        title = clean(it.findtext('title') or '')
        if not title:
            continue
        src = clean(it.findtext('source') or '')
        items.append({'title': title, 'source': src})
    return items



def strip_source_suffix(title, src):
    """Google News titles end with " - Source"; drop it when it repeats the source."""
    t = title.strip()
    if ' - ' in t:
        head, _, tail = t.rpartition(' - ')
        if tail.strip():
            if not src or tail.strip().lower() == src.lower():
                t = head.strip()
                src = src or tail.strip()
    return t, src

def fetch_top(limit=6):
    out = []
    seen = set()
    for url, default_src in TOP_FEEDS:
        try:
            items = fetch_rss(url)
        except Exception as e:
            log(f"top feed err {url[:50]}: {type(e).__name__} {str(e)[:100]}")
            continue
        for it in items[:4]:
            key = re.sub(r'[^a-z0-9 ]', '', it['title'].lower())[:80]
            if key in seen:
                continue
            seen.add(key)
            src = it['source'] or default_src
            ttl, src = strip_source_suffix(it['title'], src)
            out.append({'title': ttl, 'source': src})
            if len(out) >= limit:
                return out
    return out


def topic_query(text):
    """Turn a spoken line into a short news search query (empty if nothing topic-like)."""
    words = re.findall(r"[A-Za-z][A-Za-z'\-]+", str(text or ''))
    keep = []
    for w in words:
        lw = w.lower().strip("'")
        if len(lw) < 3 or lw in STOP:
            continue
        if lw in keep:
            continue
        keep.append(lw)
        if len(keep) >= 5:
            break
    return ' '.join(keep)


def fetch_topic(query, limit=6):
    items = []
    urls = [
        GOOGLE_SEARCH.format(q=urllib.parse.quote_plus(query)),
        f"https://www.bing.com/news/search?q={urllib.parse.quote_plus(query)}&format=RSS",
    ]
    for attempt, url in enumerate(urls):
        try:
            items = fetch_rss(url)
        except Exception as e:
            log(f"topic feed err [{attempt}] {query!r}: {type(e).__name__} {str(e)[:100]}")
            items = []
        if items:
            break
        time.sleep(1.0)
    out = []
    seen = set()
    for it in items:
        if len(out) >= limit:
            break
        key = re.sub(r'[^a-z0-9 ]', '', it['title'].lower())[:80]
        if key in seen:
            continue
        seen.add(key)
        title, src = strip_source_suffix(it['title'], it['source'])
        out.append({'title': title, 'source': src or 'Google News'})
    return out


def format_block(header, items):
    lines = [header]
    if not items:
        lines.append('(no headlines available)')
    for it in items:
        lines.append(f"- {it['source']}: {it['title']}")
    return '\n'.join(lines) + '\n'


def atomic_write(path, text):
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, 'w') as f:
        f.write(text)
    os.replace(tmp, path)


def refresh_top():
    items = fetch_top(6)
    stamp = time.strftime('%Y-%m-%d %H:%M')
    if items:
        block = format_block(f"updated={stamp}", items)
        atomic_write(NEWS_FILE, block)
        log(f"top news updated: {len(items)} headlines")
    else:
        log("top news: no items (keeping previous file)")
    return items


def refresh_topic(text):
    query = query_for_ask(text)
    if not query:
        # Just "what's the news" — use the top stories as the on-topic block.
        try:
            top = Path(NEWS_FILE).read_text(errors='replace').strip()
        except Exception:
            top = ''
        if top:
            atomic_write(TOPIC_FILE, 'query=top stories\n' + top + '\n')
            log("topic: top stories requested")
        return []
    items = fetch_topic(query, 6)
    stamp = time.strftime('%Y-%m-%d %H:%M')
    block = format_block(f"query={query}\nupdated={stamp}", items)
    atomic_write(TOPIC_FILE, block)
    log(f"topic news updated: {query!r} -> {len(items)} headlines")
    return items


def query_for_ask(text):
    """Raw text may be a full sentence; returns the cleaned query."""
    low = str(text or '').lower()
    if 'facebook' in low or re.search(r'\bmeta\b', low):
        return 'Meta Facebook'
    if 'tiktok' in low:
        return 'TikTok'
    q = topic_query(text)
    if not q:
        return ''
    # If the ask is just generic "news" phrasing, treat as top stories.
    if q in ('top stories', 'breaking', 'world'):
        return ''
    return q


def watch_ask(processed, ttl_s):
    try:
        if not os.path.exists(ASK_FILE):
            return processed
        txt = Path(ASK_FILE).read_text(errors='replace').strip()
        if not txt:
            return processed
        if txt == processed:
            return processed
        refresh_topic(txt)
        return txt
    except Exception as e:
        log(f"ask err {type(e).__name__} {str(e)[:100]}")
        return processed


def expire_topic(expires_at):
    if expires_at and time.time() >= expires_at:
        try:
            if os.path.exists(TOPIC_FILE):
                os.remove(TOPIC_FILE)
        except Exception:
            pass
        return 0.0
    return expires_at


def main():
    ap = argparse.ArgumentParser(description='Blood Live news bridge (RSS headlines for the cast)')
    ap.add_argument('--once', action='store_true', help='fetch top headlines once, print, exit')
    ap.add_argument('--topic', default='', help='fetch on-topic headlines once, print, exit')
    ap.add_argument('--interval', type=float, default=300.0, help='top news refresh seconds')
    ap.add_argument('--topic-ttl', type=float, default=300.0, help='topic headlines lifetime seconds')
    args = ap.parse_args()

    if args.once:
        items = refresh_top()
        print(Path(NEWS_FILE).read_text(errors='replace'))
        return 0 if items else 1
    if args.topic:
        items = fetch_topic(topic_query(args.topic) or args.topic, 6)
        print(format_block(f"query={args.topic}", items))
        return 0 if items else 1

    log("=== news bridge start ===")
    running = True
    import signal

    def stop(*_):
        nonlocal running
        running = False

    try:
        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
    except Exception:
        pass
    last_top = 0.0
    processed = ''
    topic_expires = 0.0
    while running:
        now = time.time()
        if now - last_top >= args.interval:
            try:
                refresh_top()
            except Exception as e:
                log(f"refresh err {type(e).__name__} {str(e)[:100]}")
            last_top = now
        if os.path.exists(ASK_FILE):
            try:
                txt = Path(ASK_FILE).read_text(errors='replace').strip()
            except Exception:
                txt = ''
            if txt and txt != processed:
                try:
                    refresh_topic(txt)
                    topic_expires = time.time() + args.topic_ttl
                except Exception as e:
                    log(f"topic err {type(e).__name__} {str(e)[:100]}")
                processed = txt
            else:
                topic_expires = expire_topic(topic_expires)
        else:
            topic_expires = expire_topic(topic_expires)
            processed = ''
        time.sleep(1.0)
    return 0


if __name__ == '__main__':
    sys.exit(main())
