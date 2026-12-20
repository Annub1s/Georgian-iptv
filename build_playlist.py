import concurrent.futures
import datetime
import os
import sys
import urllib.error
import urllib.request
from zoneinfo import ZoneInfo

SOURCES = [
    "https://iptv-org.github.io/iptv/countries/ge.m3u",
    "https://iptv-org.github.io/iptv/languages/kat.m3u",
]

HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
TIMEOUT = 8
MAX_WORKERS = 12


def load_lines(path):
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return [line.strip() for line in f if line.strip() and not line.strip().startswith("#")]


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


def fetch_source(url):
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=15) as resp:
            return parse_m3u_lines(resp.read().decode("utf-8", errors="ignore").splitlines())
    except Exception as exc:
        print(f"[WARN] Failed to fetch {url}: {exc}")
        return []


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
                continue  # Retry with GET if HEAD isn't allowed
            return item, "offline", f"HTTP {e.code}"
        except Exception as e:
            return item, "offline", type(e).__name__
    return item, "offline", "Unknown error"


def main():
    blacklist = set(load_lines("blacklist.txt"))
    candidates = []
    seen_urls = set()

    # 1. Load custom.m3u first so your manual entries take priority
    if os.path.exists("custom.m3u"):
        with open("custom.m3u", "r", encoding="utf-8", errors="ignore") as f:
            for item in parse_m3u_lines(f.read().splitlines()):
                if item[2] not in seen_urls and item[2] not in blacklist:
                    seen_urls.add(item[2])
                    candidates.append(item)

    # 2. Fetch upstream sources
    for src in SOURCES:
        for item in fetch_source(src):
            if item[2] not in seen_urls and item[2] not in blacklist:
                seen_urls.add(item[2])
                candidates.append(item)

    # Safety guard: don't overwrite a working playlist if upstream completely failed
    if len(candidates) < 3:
        print(f"[ERROR] Too few channels fetched ({len(candidates)}). Aborting overwrite.")
        sys.exit(1)

    # 3. Run concurrent health checks
    kept = []
    offline_list = []
    online_count = 0
    geo_count = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        for item, status, reason in executor.map(check_stream, candidates):
            if status == "online":
                online_count += 1
                kept.append(item)
            elif status == "geo_block":
                geo_count += 1
                kept.append(item)
            else:
                name = get_channel_name(item[0])
                offline_list.append((name, item[2], reason))

    offline_count = len(offline_list)

    # Guard against wiping georgia.m3u if GitHub runner loses outbound connectivity
    if len(kept) < 3:
        print(f"[ERROR] Only {len(kept)} streams passed checks. Keeping previous georgia.m3u.")
        sys.exit(1)

    # 4. Write georgia.m3u (UTF-8, LF line endings)
    with open("georgia.m3u", "w", encoding="utf-8", newline="\n") as out:
        out.write("#EXTM3U\n")
        for extinf, opts, url in kept:
            out.write(f"{extinf}\n")
            for opt in opts:
                out.write(f"{opt}\n")
            out.write(f"{url}\n")

    # 5. Update README.md status summary + offline report
    now_tbilisi = datetime.datetime.now(ZoneInfo("Asia/Tbilisi")).strftime("%Y-%m-%d %H:%M (%Z)")

    if offline_list:
        offline_rows = "\n".join(
            f"| {name} | `{reason}` | {url} |"
            for name, url, reason in sorted(offline_list, key=lambda x: x[0].lower())
        )
        offline_section = f"""## Offline Channels (Dropped)
| Channel | Reason | URL |
| :--- | :--- | :--- |
{offline_rows}
"""
    else:
        offline_section = "## Offline Channels (Dropped)\nAll checked channels responded online or returned HTTP 403.\n"

    readme = f"""# Georgian IPTV Playlist

Auto-updated M3U playlist for **OpenTVProject** and standard IPTV players.

## Status
* **Last Updated:** {now_tbilisi}
* **Total in `georgia.m3u`:** {len(kept)}
  * Online (from GitHub runner): **{online_count}**
  * HTTP 403 / Likely Geo-Blocked (kept for Georgian IPs): **{geo_count}**
* **Dropped (offline/timeout):** {offline_count}

{offline_section}
## How to Manage
* Add manual/backup channels in `custom.m3u`.
* Add broken URLs to ignore in `blacklist.txt`.
"""
    with open("README.md", "w", encoding="utf-8", newline="\n") as f:
        f.write(readme)

    print(f"Done: {len(kept)} kept ({online_count} online, {geo_count} geo-blocked), {offline_count} dropped.")


if __name__ == "__main__":
    main()
