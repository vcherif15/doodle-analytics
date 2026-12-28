#!/usr/bin/env python3
"""Doodle Analytics: one dashboard for YouTube, TikTok, Instagram, Facebook, X, Reddit.
Stdlib only. Collectors use official APIs when tokens are set, public pages otherwise.
Every collect writes a dated snapshot to SQLite, so history is yours forever.
"""
import json, os, re, sqlite3, urllib.request, urllib.parse
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

DB = os.path.join(os.path.dirname(__file__), "analytics.db")
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126 Safari/537.36"}

POSTS = [
    ("youtube", "1-e10q_yV8o", "Fidel Castro in 60 Seconds", "https://youtu.be/1-e10q_yV8o"),
    ("tiktok", "7724373123310636295", "Fidel Castro in 60 seconds", "https://www.tiktok.com/@ai.in.doodles/video/7724373123310636295"),
    ("instagram", "DhfvwmmTaws", "Fidel Castro in 60 seconds", "https://www.instagram.com/reel/DhfvwmmTaws/"),
    ("facebook", "1190079060446908", "Fidel Castro in 60 seconds", "https://facebook.com/reel/1190079060446908/"),
    ("x", "2005650382378291597", "Opus 5.6 cloned Anthropic style", "https://x.com/Cherifium/status/2005650382378291597"),
    ("reddit", "1yvnm2q", "r/ClaudeAI Castro", "https://www.reddit.com/r/ClaudeAI/comments/1yvnm2q/"),
    ("reddit", "1yvnmyl", "r/generativeAI Castro", "https://www.reddit.com/r/generativeai/comments/1yvnmyl/"),
    ("reddit", "1yvnnx1", "r/MotionDesign Castro", "https://www.reddit.com/r/MotionDesign/comments/1yvnnx1/"),
    ("reddit", "1yvnoo1", "r/creativecoding Castro", "https://www.reddit.com/r/creativecoding/comments/1yvnoo1/"),
]

def db():
    c = sqlite3.connect(DB)
    c.execute("""CREATE TABLE IF NOT EXISTS snapshots(
        id INTEGER PRIMARY KEY, ts TEXT, platform TEXT, post_id TEXT, title TEXT, url TEXT,
        views INTEGER, likes INTEGER, comments INTEGER, shares INTEGER, source TEXT)""")
    return c

def fetch(url, headers=None, data=None):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})}, data=data)
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", "ignore")

def num(pattern, text):
    m = re.search(pattern, text)
    return int(m.group(1)) if m else None

# --- Collectors: one adapter per platform, same output shape ---
def collect_youtube(pid):
    key = os.environ.get("YOUTUBE_API_KEY")
    if key:
        d = json.loads(fetch(f"https://www.googleapis.com/youtube/v3/videos?part=statistics&id={pid}&key={key}"))
        s = d["items"][0]["statistics"]
        return dict(views=int(s.get("viewCount", 0)), likes=int(s.get("likeCount", 0)),
                    comments=int(s.get("commentCount", 0)), shares=None, source="youtube-data-api")
    html = fetch(f"https://www.youtube.com/watch?v={pid}")
    return dict(views=num(r'"viewCount":"(\d+)"', html),
                likes=num(r'"likeCount":(\d+)', html),
                comments=None, shares=None, source="public-page")

def collect_tiktok(pid):
    tok = os.environ.get("TIKTOK_ACCESS_TOKEN")
    if tok:
        body = json.dumps({"filters": {"video_ids": [pid]}}).encode()
        d = json.loads(fetch("https://open.tiktokapis.com/v2/video/query/?fields=view_count,like_count,comment_count,share_count",
                             {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}, body))
        v = d["data"]["videos"][0]
        return dict(views=v.get("view_count"), likes=v.get("like_count"),
                    comments=v.get("comment_count"), shares=v.get("share_count"), source="tiktok-display-api")
    html = fetch(f"https://www.tiktok.com/@ai.in.doodles/video/{pid}")
    return dict(views=num(r'"playCount":(\d+)', html), likes=num(r'"diggCount":(\d+)', html),
                comments=num(r'"commentCount":(\d+)', html), shares=num(r'"shareCount":(\d+)', html),
                source="public-page")

def collect_reddit(pid):
    tok = os.environ.get("REDDIT_ACCESS_TOKEN")
    host = "oauth.reddit.com" if tok else "www.reddit.com"
    headers = {"Authorization": f"Bearer {tok}"} if tok else {}
    d = json.loads(fetch(f"https://{host}/comments/{pid}.json?raw_json=1", headers))
    p = d[0]["data"]["children"][0]["data"]
    return dict(views=p.get("view_count"), likes=p.get("score"),
                comments=p.get("num_comments"), shares=None,
                source="reddit-api" if tok else "public-json")

def collect_x(pid):
    tok = os.environ.get("X_BEARER_TOKEN")
    if not tok:
        raise RuntimeError("X needs X_BEARER_TOKEN, pay per use about $0.001 per own post read")
    d = json.loads(fetch(f"https://api.x.com/2/tweets/{pid}?tweet.fields=public_metrics",
                         {"Authorization": f"Bearer {tok}"}))
    m = d["data"]["public_metrics"]
    return dict(views=m.get("impression_count"), likes=m.get("like_count"),
                comments=m.get("reply_count"), shares=m.get("retweet_count"), source="x-api")

def collect_meta(pid, platform):
    tok = os.environ.get("META_ACCESS_TOKEN")
    if not tok:
        raise RuntimeError(f"{platform} needs META_ACCESS_TOKEN from your Meta app, or Muse connector import")
    d = json.loads(fetch(f"https://graph.facebook.com/v21.0/{pid}?fields=like_count,comments_count&access_token={tok}"))
    return dict(views=None, likes=d.get("like_count"), comments=d.get("comments_count"),
                shares=None, source="meta-graph-api")

COLLECTORS = {"youtube": collect_youtube, "tiktok": collect_tiktok, "reddit": collect_reddit,
              "x": collect_x, "instagram": lambda p: collect_meta(p, "instagram"),
              "facebook": lambda p: collect_meta(p, "facebook")}

def collect_all():
    c = db(); ts = datetime.now(timezone.utc).isoformat(); results = []
    for platform, pid, title, url in POSTS:
        try:
            m = COLLECTORS[platform](pid); status = "ok"
        except Exception as e:
            m = dict(views=None, likes=None, comments=None, shares=None, source=str(e)[:120]); status = "blocked"
        c.execute("INSERT INTO snapshots(ts,platform,post_id,title,url,views,likes,comments,shares,source) VALUES(?,?,?,?,?,?,?,?,?,?)",
                  (ts, platform, pid, title, url, m["views"], m["likes"], m["comments"], m["shares"], m["source"]))
        results.append({"platform": platform, "title": title, "status": status, **m})
    c.commit(); c.close()
    return results

def latest():
    c = db(); c.row_factory = sqlite3.Row
    rows = c.execute("""SELECT s.* FROM snapshots s JOIN
        (SELECT platform, post_id, MAX(id) id FROM snapshots GROUP BY platform, post_id) m
        ON s.id = m.id ORDER BY s.platform""").fetchall()
    hist = c.execute("SELECT ts, platform, SUM(COALESCE(views,0)) v FROM snapshots GROUP BY ts, platform ORDER BY ts").fetchall()
    c.close()
    return [dict(r) for r in rows], [dict(r) for r in hist]

PAGE = """<!doctype html><html><head><meta charset=utf-8><title>AI in doodles, traffic</title>
<style>body{font-family:Georgia,serif;background:#E2D8CB;color:#131313;margin:40px}
h1{font-size:44px}table{border-collapse:collapse;background:#FAF8F4;width:100%}
td,th{padding:12px;border-bottom:2px solid #131313;text-align:left}
button{background:#D77656;border:2px solid #131313;padding:10px 22px;font-size:17px;cursor:pointer}
.big{font-size:30px}</style></head><body>
<h1>AI in doodles. Traffic, one screen.</h1>
<p class=big id=total></p><button onclick="collect()">Collect now</button>
<table id=t><tr><th>Platform</th><th>Post</th><th>Views</th><th>Likes</th><th>Comments</th><th>Shares</th><th>Source</th></tr></table>
<script>
async function load(){let d=await(await fetch('/api/summary')).json();
let tot=d.latest.reduce((a,r)=>a+(r.views||0),0);
document.getElementById('total').textContent=tot.toLocaleString()+' total views tracked';
let t=document.getElementById('t');t.querySelectorAll('tr:not(:first-child)').forEach(e=>e.remove());
for(let r of d.latest){let tr=t.insertRow();
tr.innerHTML=`<td>${r.platform}</td><td><a href="${r.url}">${r.title}</a></td><td>${r.views??'—'}</td><td>${r.likes??'—'}</td><td>${r.comments??'—'}</td><td>${r.shares??'—'}</td><td>${r.source}</td>`}}
async function collect(){await fetch('/api/collect',{method:'POST'});load()}
load()</script></body></html>"""

class H(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/api/summary":
            rows, hist = latest(); body = json.dumps({"latest": rows, "history": hist}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json")
        else:
            body = PAGE.encode(); self.send_response(200); self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        body = json.dumps(collect_all()).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "collect":
        for r in collect_all(): print(r)
    else:
        print("http://localhost:8790"); HTTPServer(("127.0.0.1", 8790), H).serve_forever()

handler = H
