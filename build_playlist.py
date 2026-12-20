import urllib.request

SOURCES = [
    "https://iptv-org.github.io/iptv/countries/ge.m3u",
    "https://iptv-org.github.io/iptv/languages/kat.m3u",
]

CUSTOM_CHANNELS = [
    ("#EXTINF:-1,1TV", "https://tv.cdn.xsg.ge/gpb-1tv/tracks-v2a1/mono.m3u8"),
    ("#EXTINF:-1,2TV", "https://tv.cdn.xsg.ge/gpb-2tv/tracks-v1a1/mono.m3u8"),
    ("#EXTINF:-1,Formula", "https://c4635.cdn.xsg.ge/c4635/TVFormula/tracks-v1a1/mono.m3u8"),
    ("#EXTINF:-1,Palitra News", "https://livestream.palitra.ge/hls/palitratv/index.m3u8"),
]

seen_urls = set()
entries = []

for url in SOURCES:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            lines = resp.read().decode("utf-8", errors="ignore").splitlines()
        extinf = None
        for line in lines:
            line = line.strip()
            if line.startswith("#EXTINF"):
                extinf = line
            elif line.startswith("http") and extinf:
                if line not in seen_urls:
                    seen_urls.add(line)
                    entries.append((extinf, line))
                extinf = None
    except Exception as exc:
        print(f"Skipping {url}: {exc}")

for extinf, stream_url in CUSTOM_CHANNELS:
    if stream_url not in seen_urls:
        seen_urls.add(stream_url)
        entries.append((extinf, stream_url))

with open("georgia.m3u", "w", encoding="utf-8") as out:
    out.write("#EXTM3U\n")
    for extinf, stream_url in entries:
        out.write(f"{extinf}\n{stream_url}\n")

print(f"Generated georgia.m3u with {len(entries)} channels.")