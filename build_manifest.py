#!/usr/bin/env python3
"""Builds manifest.json for the My Store Android app from public GitHub releases.
Stdlib only. Needs aapt2 (env AAPT2) to read package id / version out of each APK."""
import hashlib, json, os, re, subprocess, sys, tempfile, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = json.load(open(os.path.join(HERE, "sources.json")))
OWNER = SRC["owner"]
TOKEN = os.environ.get("GITHUB_TOKEN", "")
AAPT2 = os.environ.get("AAPT2", "aapt2")


def api(url):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "mystore-manifest"})
    if TOKEN:
        req.add_header("Authorization", "Bearer " + TOKEN)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def repos():
    out, page = [], 1
    while True:
        batch = api(f"https://api.github.com/users/{OWNER}/repos?per_page=100&page={page}&type=public")
        out += batch
        if len(batch) < 100:
            break
        page += 1
    names = [r["name"] for r in out if not r.get("private") and not r.get("archived")]
    pick = [n for n in names if n.endswith("-downloads")] + [n for n in SRC.get("extra_repos", []) if n in names]
    return sorted(set(pick))


def badging(path):
    txt = subprocess.run([AAPT2, "dump", "badging", path], capture_output=True, text=True).stdout
    m = re.search(r"package: name='([^']+)' versionCode='(\d+)' versionName='([^']*)'", txt)
    if not m:
        return None
    label = re.search(r"application-label:'([^']*)'", txt)
    return m.group(1), int(m.group(2)), m.group(3), (label.group(1) if label else m.group(1))


def sha_and_fetch(url, dest):
    h = hashlib.sha256()
    req = urllib.request.Request(url, headers={"User-Agent": "mystore-manifest"})
    with urllib.request.urlopen(req, timeout=300) as r, open(dest, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            h.update(b)
            f.write(b)
    return h.hexdigest()


def main():
    prev = {}
    p = os.path.join(HERE, "manifest.json")
    if os.path.exists(p):
        try:
            for a in json.load(open(p))["apps"]:
                prev[a.get("asset_key")] = a
        except Exception:
            pass
    found = {}
    for repo in repos():
        try:
            rels = api(f"https://api.github.com/repos/{OWNER}/{repo}/releases?per_page=30")
        except Exception as e:
            print("skip", repo, e, file=sys.stderr)
            continue
        for rel in rels:
            if rel.get("draft") or rel.get("prerelease"):
                continue
            for asset in rel.get("assets", []):
                if not asset["name"].lower().endswith(".apk"):
                    continue
                key = f"{repo}/{asset['id']}/{asset['size']}"
                if key in prev:
                    e = dict(prev[key])
                else:
                    with tempfile.TemporaryDirectory() as td:
                        f = os.path.join(td, "a.apk")
                        sha = sha_and_fetch(asset["browser_download_url"], f)
                        info = badging(f)
                    if not info:
                        print("unreadable apk", repo, asset["name"], file=sys.stderr)
                        continue
                    pkg, vc, vn, label = info
                    e = {"id": pkg, "name": label, "version_code": vc, "version_name": vn,
                         "apk_url": asset["browser_download_url"], "sha256": sha, "size": asset["size"],
                         "repo": f"{OWNER}/{repo}", "release_url": rel["html_url"],
                         "published_at": rel.get("published_at", ""), "asset_key": key}
                cur = found.get(e["id"])
                if not cur or e["version_code"] > cur["version_code"]:
                    found[e["id"]] = e
    apps = []
    for pkg, e in found.items():
        if pkg in SRC.get("hidden", []):
            continue
        e["name"] = SRC.get("names", {}).get(pkg, e["name"])
        apps.append(e)
    apps.sort(key=lambda a: a["name"].lower())
    out = {"schema": 1, "owner": OWNER, "apps": apps}
    new = json.dumps(out, indent=1, ensure_ascii=False) + "\n"
    old = open(p).read() if os.path.exists(p) else ""
    # keep generated_at out of the file so unchanged runs make no commit
    if new != old:
        open(p, "w").write(new)
        print("manifest updated:", len(apps), "apps")
    else:
        print("manifest unchanged:", len(apps), "apps")


main()
