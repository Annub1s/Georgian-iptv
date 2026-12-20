import concurrent.futures
import datetime
import os
import re
import sys
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

M3U_SOURCES = [
    "https://iptv-org.github.io/iptv/countries/ge.m3u",
    "https://iptv-org.github.io/iptv/languages/kat.m3u",
]

FREETV_GEORGIA_MD = "https://raw.githubusercontent.com/Free-TV/IPTV/master/lists/georgia.md"

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
TIMEOUT = 8
MAX_WORKERS = 12


def load_lines(path):
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return [
            line.strip()
            for line in f
            if line.strip() and not line.strip().startswith("#")
        ]


def parse_m3u_lines(lines):
    """Returns list of (extinf_line, extra_opts_list, stream_url)."""
    items = []
    extinf = None
    opts = []
    for raw in lines:
        line = raw.strip()
        if line.startswith("#EXTINF"):
            extinf = line
            opts = []
        elif line.startswith("#EXTVLCOPT") or line.startswith("#KODIPROP"):
            if extinf:
                opts.append(line)
        elif line.startswith("http") and extinf:
            items.append((extinf, opts, line))
            extinf = None
            opts = []
    return items


def get_channel_name(extinf):
    """Extracts the channel name after the last comma in an #EXTINF line."""
    return extinf.split(",")[-1].strip() if "," in extinf else "Unknown Channel"


def fetch_m3u_source(url):
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=15) as resp:
            return parse_m3u_lines(resp.read().decode("utf-8", errors="ignore").splitlines())
    except Exception as exc:
        print(f"[WARN] Failed to fetch {url}: {exc}")
        return []


def fetch_freetv_georgia(url=FREETV_GEORGIA_MD):
    """Extracts direct HLS (.m3u8) links from Free-TV/IPTV's lists/georgia.md."""
    items = []
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=15) as resp:
            text = resp.read().decode("utf-8", errors="ignore")
        for line in text.splitlines():
            if not line.startswith("|"):
                continue
            urls = re.findall(r"https?://[^\s\)\>|]+\.m3u8[^\s\)\>|]*", line)
            if not urls:
                continue
            cols = [c.strip() for c in line.strip("|").split("|")]
            name = re.sub(r"[*_`]", "", cols[1] if len(cols) > 1 else "Georgia Channel").strip()
            extinf = f'#EXTINF:-1 group-title="Georgia (Free-TV)",{name}'
            for u in urls:
                items.append((extinf, [], u))
    except Exception as exc:
        print(f"[WARN] Failed to fetch Free-TV Georgia list: {exc}")
    return items


def check_stream(item):
    """
    Returns (item, status, reason) where status is:
      'online'     -> HTTP 2xx/3xx
      'geo_block'  -> HTTP 403 (kept so Georgian IPs can still play it)
      'offline'    -> 404, 5xx, timeout, or connection error
    """
    extinf, opts, url = item
    for method in ("HEAD", "GET"):
        try:
            req = urllib.request.Request(url, headers=HEADERS, method=method)
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                if 200 <= resp.status < 400:
                    return item, "online", f"HTTP {resp.status}"
        except urllib.error.HTTPError as e:
            if e.code == 403:
                return item, "geo_block", "HTTP 403"
            if e.code == 405 and method == "HEAD":
                continue
            return item, "offline", f"HTTP {e.code}"
        except Exception as e:
            return item, "offline", type(e).__name__
    return item, "offline", "Unknown error"


def main():
    blacklist = set(load_lines("blacklist.txt"))
    candidates = []
    seen_urls = set()

    if os.path.exists("custom.m3u"):
        with open("custom.m3u", "r", encoding="utf-8", errors="ignore") as f:
            for item in parse_m3u_lines(f.read().splitlines()):
                if item[2] not in seen_urls and item[2] not in blacklist:
                    seen_urls.add(item[2])
                    candidates.append(item)

    for src in M3U_SOURCES:
        for item in fetch_m3u_source(src):
            if item[2] not in seen_urls and item[2] not in blacklist:
                seen_urls.add(item[2])
                candidates.append(item)

    for item in fetch_freetv_georgia():
        if item[2] not in seen_urls and item[2] not in blacklist:
            seen_urls.add
