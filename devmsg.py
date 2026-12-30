#!/usr/bin/env python3
"""devmsg.py — the coding room's line into the live show.

Two channels, both already used by the station:

  --say   owner voice event, so the cast says it out loud (the on-air reply
          comes back through the hosts, not from a robot voice)
  --chat  typed into TikTok chat through the Studio bridge, tagged so viewers
          and George can tell it is the coding room

Every message is tagged "CODING ROOM" / "(bridge)" so it is never mistaken for
a viewer or for the station itself.

Usage
  python3 devmsg.py --say "panel is up, game is coming"
  python3 devmsg.py --chat "panel is up on the game window"
  python3 devmsg.py --both "testing the bridge" --tag "BRIDGE"
  python3 devmsg.py --chat "..." --no-tag
"""
import argparse
import os
import sys
import time
from pathlib import Path

EVENTS = Path('/tmp/blood-live-events.txt')
CHAT_CMD = Path('/tmp/blood-live-chat-cmd.txt')
CHAT_RESULT = Path('/tmp/blood-live-chat-result.txt')
OWNER = 'igeorgeanton'


HOSTS = ('iceman', 'ice man', 'benji', 'dario', 'susan', 'bishop', 'muse', 'glimmer')


def send_say(text, tag, to='Susan'):
    named = any(h in text.lower() for h in HOSTS)
    if to and not named:
        line = f"{to}, from the {tag.lower()} (coding desk), tell George and chat: {text}"
    else:
        line = f"From the {tag.lower()}, tell George and chat: {text}"
    ts = int(time.time() * 1000)
    with open(EVENTS, 'a') as f:
        f.write(f"{ts}|adminvoice|{OWNER}|{line}\n")
    return line


def send_chat(text, tag, tagged=True):
    body = f"{text}"
    if tagged:
        body = f"\U0001F6F0 {tag}: {body}"
    # the bridge takes the newest command file
    CHAT_CMD.write_text(body)
    deadline = time.time() + 8
    while time.time() < deadline:
        if CHAT_RESULT.exists():
            try:
                res = CHAT_RESULT.read_text(errors='replace').strip()
            except Exception:
                res = ''
            if res.startswith('sent'):
                return res
        time.sleep(0.3)
    return 'queued (no confirmation)'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--say', default='')
    ap.add_argument('--chat', default='')
    ap.add_argument('--both', default='')
    ap.add_argument('--tag', default='CODING ROOM')
    ap.add_argument('--to', default='Susan', help='host to address by default (default: Susan, the news lady)')
    ap.add_argument('--no-tag', action='store_true')
    args = ap.parse_args()

    said = args.say or args.both
    chatted = args.chat or args.both
    if not said and not chatted:
        print('nothing to send: use --say, --chat or --both', file=sys.stderr)
        return 2

    if said:
        print('say :', send_say(said, args.tag, args.to))
    if chatted:
        if CHAT_RESULT.exists():
            try:
                CHAT_RESULT.unlink()
            except Exception:
                pass
        print('chat:', send_chat(chatted, args.tag, not args.no_tag))
    return 0


if __name__ == '__main__':
    sys.exit(main())
