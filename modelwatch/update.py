"""Puts the newest Model Watch Short on the page. Runs on a schedule; safe to run any time.

Reads the channel's public feed. If the newest Short is already on the page, or
anything goes wrong, the page is left exactly as it is.
Test without the internet: python update.py --feed some.xml --cover some.jpg
"""
import argparse, html, io, re, sys, time, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

CHANNEL = "UCRg6RZep86K3-6TnV5QlRNQ"
FEED = "https://www.youtube.com/feeds/videos.xml?channel_id=" + CHANNEL
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
BLOCK = re.compile(r"(<!-- NEWEST-SHORT:START[^\n]*-->\n).*?(<!-- NEWEST-SHORT:END -->)", re.S)


def get(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.read()


def get_feed():
    """YouTube's feed drops out now and then, so this asks up to four times."""
    for wait in (20, 40, 60, None):
        try:
            return get(FEED)
        except OSError:
            if wait is None:
                raise
            time.sleep(wait)


def newest_short(xml):
    """The most recently published entry that is a Short, or None."""
    found = []
    for e in ET.fromstring(xml).findall("a:entry", NS):
        vid = e.findtext("yt:videoId", "", NS)
        title = " ".join(e.findtext("a:title", "", NS).split())
        link = e.find("a:link[@rel='alternate']", NS)
        if not re.fullmatch(r"[\w-]{11}", vid) or not title or link is None:
            continue
        if "/shorts/" not in link.get("href", ""):
            continue
        when = datetime.fromisoformat(e.findtext("a:published", "", NS))
        found.append((when, vid, title))
    return max(found) if found else None


def save_cover(raw, path):
    """Crops to 9:16 and shrinks, so the page stays quick on a phone."""
    from PIL import Image, ImageOps
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    ImageOps.fit(im, (432, 768), Image.LANCZOS).save(path, quality=80, optimize=True, progressive=True)


def cover_bytes(vid):
    # First choice is the opening frame, because it carries the hook. Then the frame
    # YouTube picked by itself, then the wide cover that always exists.
    for name in ("frame0", "oardefault", "hqdefault"):
        try:
            return get(f"https://i.ytimg.com/vi/{vid}/{name}.jpg")
        except OSError:
            continue
    raise OSError("no cover found")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--page", default=str(Path(__file__).with_name("index.html")))
    ap.add_argument("--feed")
    ap.add_argument("--cover")
    a = ap.parse_args()
    page = Path(a.page)
    try:
        new = newest_short(Path(a.feed).read_bytes() if a.feed else get_feed())
    except (OSError, ET.ParseError) as err:
        # Still down after the retries. The next run tries again.
        return print("Feed not available, page left as it is:", err)
    if not new:
        return print("No Short in the feed. Page left as it is.")
    when, vid, title = new
    text = page.read_text(encoding="utf-8")
    m = BLOCK.search(text)
    if not m:
        sys.exit("The NEWEST-SHORT markers are missing from the page.")
    old = m.group(0)
    if f'data-id="{vid}"' in old and html.escape(title) in old:
        return print("Already showing the newest Short.")
    if f'data-id="{vid}"' not in old:
        raw = Path(a.cover).read_bytes() if a.cover else cover_bytes(vid)
        save_cover(raw, page.parent / "assets" / "newest-short.jpg")
    day = when.astimezone(ZoneInfo("America/New_York"))
    block = re.sub(r'(shorts/|data-id="|\?v=)[\w-]{11}', lambda x: x.group(1) + vid, old)
    block = re.sub(r"Newest Short, [^<]*", f"Newest Short, {day:%b} {day.day}", block)
    block = re.sub(r"<h2>.*?</h2>", lambda _: f"<h2>{html.escape(title)}</h2>", block, flags=re.S)
    page.write_text(text.replace(old, block), encoding="utf-8")
    print("Now showing", vid, title)


if __name__ == "__main__":
    main()
