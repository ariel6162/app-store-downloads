#!/usr/bin/env python3
"""Builds status.json (build status of apps in progress) for the My Store app.
Source of truth: issues in this repo, written only by the owner.
One issue per app: title = app name. The latest line "status: <building|testing|published|blocked|removed> - optional note"
in the newest owner comment (or the issue body if there are no comments) sets the status.
Stdlib only."""
import json, os, re, urllib.request

REPO = os.environ.get("GITHUB_REPOSITORY", "ariel6162/app-store-downloads")
OWNER = REPO.split("/")[0]
TOKEN = os.environ.get("GITHUB_TOKEN", "")
STAGES = {"building", "testing", "published", "blocked", "removed"}
LINE = re.compile(r"^\s*status\s*:\s*([a-zA-Z]+)\s*(?:[-:]\s*(.*))?$", re.I | re.M)


def api(url):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "mystore-status"})
    if TOKEN:
        req.add_header("Authorization", "Bearer " + TOKEN)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def parse(text):
    found = None
    for m in LINE.finditer(text or ""):
        found = m
    if not found or found.group(1).lower() not in STAGES:
        return None
    return found.group(1).lower(), (found.group(2) or "").strip()[:140]


apps = []
for it in api(f"https://api.github.com/repos/{REPO}/issues?state=open&per_page=100"):
    if "pull_request" in it or it["user"]["login"].lower() != OWNER.lower():
        continue
    st = None
    comments = api(it["comments_url"] + "?per_page=100") if it["comments"] else []
    for c in comments:
        if c["user"]["login"].lower() == OWNER.lower():
            st = parse(c["body"]) or st
    st = st or parse(it.get("body"))
    if not st or st[0] == "removed":
        continue
    apps.append({"name": it["title"].strip()[:60], "status": st[0], "note": st[1], "updated_at": it["updated_at"]})

order = {"blocked": 0, "building": 1, "testing": 2, "published": 3}
apps.sort(key=lambda a: (order[a["status"]], a["name"].lower()))
out = {"schema": 1, "apps": apps}
path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "status.json")
old = None
try:
    old = json.load(open(path))
except Exception:
    pass
if old != out:
    json.dump(out, open(path, "w"), indent=1, ensure_ascii=False)
    print("status.json updated:", [(a["name"], a["status"]) for a in apps])
else:
    print("status.json unchanged")
