# Doodle Analytics

One screen for traffic and interaction across YouTube, TikTok, Instagram, Facebook, X, Reddit.
Built for AI in doodles. Python stdlib only, SQLite history you own.

Run: python3 app.py  -> http://localhost:8790
Collect once: python3 app.py collect

## Architecture, the clever combination
Collectors (one adapter per platform, same output) -> SQLite snapshots -> dashboard.
Open source pieces to combine as it grows: Postiz (scheduling, AGPL), Umami (website
traffic, MIT), yt-dlp (public metadata), Apache Superset or Metabase (deep charts),
Shlink (tracked links). This app is the glue and the history store, so no platform
can delete your past numbers.

## What each platform really allows
- YouTube: public page now. YouTube Data API v3 key free, Analytics API OAuth for watch time.
- TikTok: public page now. Display API video.list scope for official counts, app review needed.
- Instagram/Facebook: Meta Graph API with your own Meta app token. Muse connectors read them today.
- X: pay per use, about $0.001 per own post read. No free tier.
- Reddit: public JSON blocked from servers. OAuth app token fixes it, free.

Set tokens as env vars: YOUTUBE_API_KEY, TIKTOK_ACCESS_TOKEN, META_ACCESS_TOKEN,
X_BEARER_TOKEN, REDDIT_ACCESS_TOKEN. Collectors upgrade automatically.

## Rust path
Same architecture ports 1:1 to Rust: reqwest collectors, rusqlite, axum server.
Python first because it runs today with zero install. Port when it earns it.

## Hosting, free, no Vercel
GitHub Pages serves docs/. Enable once: repo Settings, Pages, Deploy from a branch,
main, /docs. Dashboard: https://vcherif15.github.io/doodle-analytics/

Hourly auto collect: add .github/workflows/collect.yml from WORKFLOW.md in this repo
(GitHub blocks apps from pushing workflow files, owner adds it once). Errors show in
the Actions tab, Muse reads and fixes them.
