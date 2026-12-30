#!/usr/bin/env python3
"""susan_research.py — Susan's live web research desk (only Susan uses this).

Reads /tmp/blood-live-susan-query.txt:
  first line: what was just asked/said (the query focus)
  remaining lines: recent on-air transcript context
Searches the live web (Google News RSS + Bing News/Web RSS, no API key), fetches
the top article pages for real details, and writes a concise, source-labelled
research brief to /tmp/blood-live-susan-research.txt.
"""
import html
import logging
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

QUERY_PATH = '/tmp/blood-live-susan-query.txt'
OUT_PATH = '/tmp/blood-live-susan-research.txt'
LOG_PATH = '/tmp/blood-live-susan-research.log'
UA = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'

STOP = {
    'susan', 'george', 'hey', 'ok', 'okay', 'so', 'yeah', 'well', 'um', 'uh', 'like',
    'what', 'whats', "what's", 'do', 'does', 'did', 'you', 'your', 'know', 'about',
    'tell', 'me', 'us', 'more', 'the', 'a', 'an', 'this', 'that', 'these', 'those',
    'news', 'latest', 'please', 'can', 'could', 'would', 'should', 'find', 'dig',
    'details', 'detail', 'really', 'true', 'is', 'are', 'was', 'were', 'it', 'its',
    "it's", 'on', 'in', 'of', 'to', 'for', 'and', 'or', 'but', 'with', 'from', 'at',
    'by', 'as', 'be', 'been', 'being', 'have', 'has', 'had', 'she', 'he', 'they',
    'her', 'his', 'their', 'them', 'we', 'our', 'i', 'my', 'if', 'then', 'than',
    'there', 'here', 'when', 'where', 'why', 'how', 'who', 'which', 'just', 'now',
    'today', 'tonight', 'update', 'updates', 'report', 'reports', 'research',
    'look', 'lookup', 'search', 'internet', 'online', 'right', 'current', 'recent',
    'talk', 'think', 'say', 'said', 'says', 'getting', 'got', 'get', 'one', 'some',
    'any', 'all', 'not', 'no', 'yes', 'maybe', 'again', 'also', 'very', 'much',
    'found', 'find', 'way', 'ways', 'better', 'best', 'else', 'ask', 'asked',
    'asking', 'give', 'gives', 'gave', 'give', 'need', 'needs', 'want', 'wants',
    'because', 'cause', 'gonna', 'wanna', 'gotta', 'here', 'there', 'then', 'than',
    'really', 'actually', 'basically', 'thing', 'things', 'stuff', 'something',
    'message', 'messages', 'coding', 'code', 'room', 'desk', 'desk:', 'from', 'via',
    'hey', 'susan,', 'george,', 'cannot', 'see', "can't", 'app', 'apps',
}


def log(msg):
    try:
        with open(LOG_PATH, 'a') as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def fetch(url, timeout=7, max_bytes=350000):
    try:
        req = urllib.request.Request(url, headers={
            'User-Agent': UA,
            'Accept': 'application/rss+xml, application/xml, text/xml, text/html;q=0.9, */*;q=0.5',
            'Accept-Language': 'en-US,en;q=0.9',
        })
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read(max_bytes).decode('utf-8', 'replace')
    except Exception as e:
        return ''


def strip_tags(s):
    s = re.sub(r'<script\b.*?</script>', ' ', s or '', flags=re.S | re.I)
    s = re.sub(r'<style\b.*?</style>', ' ', s, flags=re.S | re.I)
    s = re.sub(r'<[^>]+>', ' ', s)
    s = html.unescape(s)
    return re.sub(r'\s+', ' ', s).strip()


def build_query(focus, context):
    focus_l = (focus or '').lower()
    toks = []
    for w in re.findall(r"[a-z0-9][a-z0-9'’\-]+", focus_l):
        w = w.strip("'’-")
        if len(w) <= 1 or w in STOP:
            continue
        toks.append(w)
    # Keep the focus terms; if the focus was too generic ("tell me more"), pull
    # topic words from the recent transcript instead.
    if len(toks) < 2:
        ctx_toks = []
        for w in re.findall(r"[a-z0-9][a-z0-9'’\-]+", (context or '').lower())[-120:]:
            w = w.strip("'’-")
            if len(w) > 2 and w not in STOP and w not in ctx_toks:
                ctx_toks.append(w)
        toks = ctx_toks[-8:] + toks
    # A small focused query beats a paragraph for RSS news search.
    return ' '.join(toks[:10]).strip()


def parse_rss(xml_text, limit=6):
    out = []
    if not xml_text:
        return out
    try:
        root = ET.fromstring(xml_text)
    except Exception:
        return out
    for item in root.findall('.//item')[:limit]:
        title = strip_tags(item.findtext('title') or '')
        if not title:
            continue
        link = (item.findtext('link') or '').strip()
        desc = strip_tags(item.findtext('description') or '')
        src = strip_tags(item.findtext('source') or '')
        date = strip_tags(item.findtext('pubDate') or '')
        if not src:
            host = urllib.parse.urlparse(link).netloc.lower().replace('www.', '')
            src = host
        out.append({'title': title, 'link': link, 'desc': desc, 'source': src, 'date': date})
    return out


class Paragraphs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = 0
        self.buf = []
        self.paras = []

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'noscript', 'svg', 'nav', 'footer', 'header'):
            self.skip += 1
        elif tag in ('p', 'h1', 'h2', 'h3', 'li'):
            self.buf = []

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript', 'svg', 'nav', 'footer', 'header'):
            self.skip = max(0, self.skip - 1)
        elif tag in ('p', 'h1', 'h2', 'h3', 'li') and not self.skip:
            text = re.sub(r'\s+', ' ', html.unescape(''.join(self.buf))).strip()
            if len(text) >= 45 and text not in self.paras:
                self.paras.append(text)
            self.buf = []

    def handle_data(self, data):
        if not self.skip:
            self.buf.append(data)


def extract_article(url):
    if not url:
        return ''
    # decode Bing apiclick wrapper to the real article URL first
    try:
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        if 'url' in qs:
            url = urllib.parse.unquote(qs['url'][0])
    except Exception:
        pass
    if any(x in url for x in ('news.google.com/rss/articles', 'bing.com/news/apiclick', 'youtube.com', 'tiktok.com')):
        return ''
    try:
        req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html,application/xhtml+xml'})
        with urllib.request.urlopen(req, timeout=6) as r:
            ctype = r.headers.get('content-type', '')
            if 'html' not in ctype.lower() and 'xml' not in ctype.lower():
                return ''
            data = r.read(420000).decode('utf-8', 'replace')
    except Exception:
        return ''
    p = Paragraphs()
    try:
        p.feed(data)
    except Exception:
        pass
    text = ' '.join(p.paras[:6])
    return text[:900].strip()


def main():
    try:
        raw = open(QUERY_PATH, encoding='utf-8', errors='replace').read()
    except Exception:
        raw = ''
    lines = raw.splitlines()
    focus = lines[0].strip() if lines else ''
    context = ' '.join(lines[1:]).strip() if len(lines) > 1 else ''
    # Strip the coding-desk routing prefix: "Susan, message from the CODING ROOM coding desk: ..."
    focus = re.sub(r'^.*?(?:coding desk|coding room)\s*:\s*', '', focus, flags=re.I)
    focus = re.sub(r'^(?:susan|george)[,;:\s]+', '', focus, flags=re.I).strip()
    low = focus.lower()
    # Only hunt the web for news/research asks — not for ordinary room commands
    # like "I cannot see the app."
    research_keys = (
        'news', 'research', 'headline', 'paper', 'study', 'report', 'story', 'article',
        'source', 'details', 'detail', 'samsung', 'model', 'weights', 'compression',
        'latest', 'update', 'discovered', 'found a', 'found way', 'announced', 'tell me more',
        'what else', 'dig', 'look up', 'lookup', 'search', 'google', 'internet', 'web',
        'true', 'really', 'confirm', 'fact', 'facts', 'happened', 'ceo', 'company',
        'companies', 'market', 'stock', 'billion', 'million', 'ai ', 'technology', 'tech',
        'breakthrough', 'researching', 'rumor', 'rumour', 'claim', 'claims', 'verify',
    )
    negative = ('cannot see', "can't see", 'do you see', 'can you see', 'where are you',
                'are you there', 'hear me', 'what do you need', 'look at the', 'share the',
                'click the', 'on the screen', 'on screen')
    if any(x in low for x in negative) and not any(k in low for k in research_keys):
        focus = ''
    wants = any(k in low for k in research_keys) or ('?' in low and len(low.split()) >= 4)
    if not focus or not wants:
        try:
            open(OUT_PATH, 'w').write('')
        except Exception:
            pass
        log(f'skip (not a research ask) focus="{focus[:80]}"')
        return 0
    query = build_query(focus, context)
    if not query:
        query = re.sub(r'\W+', ' ', focus).strip()[:120]
    log(f'query="{query}" focus="{focus[:80]}"')
    if len(query) < 2:
        try:
            open(OUT_PATH, 'w').write('No research query was clear enough. Ask what the topic is and say you will dig into it.\n')
        except Exception:
            pass
        return 0
    q = urllib.parse.quote(query)
    google_news = parse_rss(fetch(f'https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en', timeout=6), 6)
    bing_news = parse_rss(fetch(f'https://www.bing.com/news/search?q={q}&format=RSS', timeout=6), 5)
    bing_web = parse_rss(fetch(f'https://www.bing.com/search?q={q}&format=RSS', timeout=6), 5)
    # Merge by normalized title, keeping entries that carry real snippets.
    merged = []
    seen = set()
    for src_name, items in (('bing_news', bing_news), ('google_news', google_news), ('bing_web', bing_web)):
        for it in items:
            key = re.sub(r'\W+', '', it['title'].lower())[:48]
            if key in seen:
                # upgrade an existing entry with a snippet if this one has one
                for m in merged:
                    if m['title'].lower()[:20] == it['title'].lower()[:20] and not m['desc'] and it['desc']:
                        m['desc'] = it['desc'][:260]
                continue
            seen.add(key)
            it['via'] = src_name
            merged.append(it)
    qterms = [t for t in re.findall(r"[a-z0-9]+", query.lower()) if len(t) > 1]
    def _score(it):
        hay = (it.get('title', '') + ' ' + it.get('desc', '')).lower()
        hits = sum(1 for t in qterms if t in hay)
        snippet_bonus = 1 if it.get('desc') else 0
        return hits * 10 + snippet_bonus
    merged.sort(key=_score, reverse=True)
    merged = merged[:8]
    out = []
    out.append(f'LIVE WEB RESEARCH — Susan’s own search, {time.strftime("%A %B %d %Y %I:%M %p")}')
    out.append(f'Query: {query}')
    if merged:
        out.append('RESULTS (headline — source — snippet):')
        for it in merged[:6]:
            line = f'- {it["title"]} — {it["source"]}'
            if it['desc']:
                line += f': {it["desc"][:230]}'
            out.append(line)
    else:
        out.append('- No matching live results returned. Say honestly you cannot confirm yet and offer to dig again.')
    # Fetch 2 top pages for details (Bing web gives direct article URLs).
    details = []
    for it in merged:
        if len(details) >= 2:
            break
        link = it.get('link', '')
        if not link or it.get('via') == 'google_news':
            continue
        if any(x in link for x in ('samsung.com/us/', 'wikipedia.org', 'account.')):
            continue
        txt = extract_article(link)
        if txt and len(txt) > 80:
            out.append(f'DETAILS: {it["title"]} — {txt[:600]}')
            details.append(it['title'])
    out.append('SUSAN RULE: You are the only host allowed to research the web. Use these notes as facts, name the source (e.g. “Bing News reports…” or the outlet name), never read URLs aloud, never invent numbers/quotes, and if the notes do not cover something say you cannot confirm it yet and keep digging.')
    try:
        open(OUT_PATH, 'w', encoding='utf-8').write('\n'.join(out) + '\n')
    except Exception as e:
        log(f'write err {e}')
    log(f'done results={len(merged)} details={len(details)} outlen={sum(len(x) for x in out)}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
