#!/usr/bin/env python3
"""Hourly collector for GitHub Actions. Writes docs/data.json with history."""
import json, os
from datetime import datetime, timezone
from app import collect_all
path = os.path.join(os.path.dirname(__file__), "docs", "data.json")
history = []
if os.path.exists(path):
    history = json.load(open(path)).get("history", [])
results = collect_all()
history.append({"ts": datetime.now(timezone.utc).isoformat(), "results": results})
json.dump({"latest": results, "history": history[-500:]}, open(path, "w"), indent=1)
print(json.dumps(results, indent=1))
