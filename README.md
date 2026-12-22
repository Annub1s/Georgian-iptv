# Georgian IPTV Playlist

Auto-updated M3U playlist for **OpenTVProject** and standard IPTV players.

## Status
* **Last Updated:** 2026-12-22 10:38 (+04)
* **Total in `georgia.m3u`:** 15
  * Online (from GitHub runner): **15**
  * HTTP 403 / Likely Geo-Blocked (kept for Georgian IPs): **0**
* **Dropped (offline/timeout):** 6

## Offline Channels (Dropped)
| Channel | Reason | URL |
| :--- | :--- | :--- |
| CBC (Azerbaijan) [Geo-blocked] | `URLError` | http://185.118.50.218/cbc/video.m3u8 |
| Euronews Georgia | `HTTP 404` | http://nue01-edge01.itdc.ge/euronewsgeorgia/mpegts |
| Rioni TV (720p) [Not 24/7] | `HTTP 404` | https://video.rionitv.com/hls/live/rioni.m3u8 |
| Rioni TV 2 (1080p) | `HTTP 404` | https://video.rionitv.com/hls/live2/rioni2.m3u8 |
| Rustavi 2 | `HTTP 404` | http://nue01-edge01.itdc.ge/rustavi2hqnew/mpegts |
| TV Pirveli | `HTTP 404` | http://nue01-edge01.itdc.ge/pirvelitv/mpegts |

## How to Manage
* Add manual/backup channels in `custom.m3u`.
* Add broken URLs to ignore in `blacklist.txt`.
