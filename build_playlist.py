git checkout main
git pull
cat <<'EOF' > build_playlist.py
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
        return [l.strip() for l in f if l.strip() and not l.strip().startswith("#")]


def parse_m3u_lines(lines):
    items, extinf, opts = [], None, []
    for raw in lines:
        line = raw.strip()
        if line.startswith("#EXTINF"):
            extinf, opts = line, []
        elif line.startswith("#EXTVLCOPT") or line.startswith("#KODIPROP"):
            if extinf:
                opts.append(line)
        elif line.startswith("http") and extinf:
            items.append((extinf, opts, line))
            extinf, opts = None, []
    return items


def get_channel_name(extinf):
    return extinf.split(",")[-1].strip() if "," in extinf else "Unknown Channel"


def fetch_url_text(url, timeout=15):
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="ignore")
    except Exception as exc:
        print(f"[WARN] Fetch failed {url}: {exc}")
        return ""


def fetch_freetv_georgia():
    text = fetch_url_text(FREETV_GEORGIA_MD)
    items = []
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
    return items


def check_stream(item):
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
    candidates, seen_urls = [], set()

    if os.path.exists("custom.m3u"):
        with open("custom.m3u", "r", encoding="utf-8", errors="ignore") as f:
            for item in parse_m3u_lines(f.read().splitlines()):
                if item[2] not in seen_urls and item[2] not in blacklist:
                    seen_urls.add(item[2])
                    candidates.append(item)

    for src in M3U_SOURCES:
        for item in parse_m3u_lines(fetch_url_text(src).splitlines()):
            if item[2] not in seen_urls and item[2] not in blacklist:
                seen_urls.add(item[2])
                candidates.append(item)

    for item in fetch_freetv_georgia():
        if item[2] not in seen_urls and item[2] not in blacklist:
            seen_urls.add(item[2])
            candidates.append(item)

    if len(candidates) < 3:
        print(f"[ERROR] Too few channels fetched ({len(candidates)}).")
        sys.exit(1)

    kept, offline_list = [], []
    online_count = geo_count = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as ex:
        for item, status, reason in ex.map(check_stream, candidates):
            if status == "online":
                online_count += 1
                kept.append(item)
            elif status == "geo_block":
                geo_count += 1
                kept.append(item)
            else:
                offline_list.append((get_channel_name(item[0]), item[2], reason))

    if len(kept) < 3:
        print(f"[ERROR] Only {len(kept)} streams passed checks.")
        sys.exit(1)

    with open("georgia.m3u", "w", encoding="utf-8", newline="\n") as out:
        out.write("#EXTM3U\n")
        for extinf, opts, url in kept:
            out.write(f"{extinf}\n")
            for opt in opts:
                out.write(f"{opt}\n")
            out.write(f"{url}\n")

    now_tbilisi = datetime.datetime.now(ZoneInfo("Asia/Tbilisi")).strftime("%Y-%m-%d %H:%M (%Z)")
    if offline_list:
        rows = "\n".join(
            f"| {n} | `{r}` | {u} |"
            for n, u, r in sorted(offline_list, key=lambda x: x[0].lower())
        )
        offline_section = f"## Offline Channels (Dropped)\n| Channel | Reason | URL |\n| :--- | :--- | :--- |\n{rows}\n"
    else:
        offline_section = "## Offline Channels (Dropped)\nAll checked channels responded online or returned HTTP 403.\n"

    readme = (
        "# Georgian IPTV Playlist\n\n"
        "Auto-updated M3U playlist for **OpenTVProject** and standard IPTV players.\n\n"
        "## Status\n"
        f"* **Last Updated:** {now_tbilisi}\n"
        f"* **Total in `georgia.m3u`:** {len(kept)}\n"
        f"  * Online (from GitHub runner): **{online_count}**\n"
        f"  * HTTP 403 / Likely Geo-Blocked (kept for Georgian IPs): **{geo_count}**\n"
        f"* **Dropped (offline/timeout):** {len(offline_list)}\n\n"
        f"{offline_section}\n"
        "## How to Manage\n"
        "* Add manual/backup channels in `custom.m3u`.\n"
        "* Add broken URLs to ignore in `blacklist.txt`.\n"
    )
    with open("README.md", "w", encoding="utf-8", newline="\n") as f:
        f.write(readme)

    print(f"Done: {len(kept)} kept ({online_count} online, {geo_count} geo-blocked), {len(offline_list)} dropped.")


if __name__ == "__main__":
    main()
EOF
python3 -m py_compile build_playlist.py
git add build_playlist.py
git commit -m "Fix syntax error in build_playlist.py"
git push
