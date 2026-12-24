#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Refresh live stats for data/works.json (作品集卡片上的订阅·收藏·浏览·下载数字).

本脚本已从 cache\\web-redesign-20261223 搬进主站仓库，供 GitHub Actions 使用，
不再依赖任何 A:\\ 绝对路径 —— 仓库根由脚本自身位置推断（.github/scripts/ → 上两级）。

数据源（公开、免 API key）：
  Steam Workshop  -> ISteamRemoteStorage/GetPublishedFileDetails/v1
                     subscriptions(当前订阅) / favorited(当前收藏) / views(浏览) / time_updated
  GitHub releases -> api.github.com/repos/<owner>/<repo> + /releases
                     (assets[].download_count 求和 = 下载, stargazers_count, pushed_at)

用法：
  # 手工（默认行为与搬进来之前一致：刷新数字 + Steam 标题 + 下载封面）
  python .github/scripts/fetch_works_stats.py

  # CI 用：只刷数字、不碰标题与封面；数字没变就不改这条（避免每天生成无意义 PR）
  python .github/scripts/fetch_works_stats.py --stats-only --skip-unchanged

  # 只抓不写
  python .github/scripts/fetch_works_stats.py --dry-run

写出格式与原脚本完全一致：UTF-8 无 BOM、2 空格缩进，并保持原文件的换行风格
（Windows 工作区是 CRLF，CI 检出的是 LF —— 不保持的话 CI 会把整个文件改成 CRLF，
PR 里变成几百行无意义 diff）。

说明：作品集页面（works.html / work.html / index.html）是运行时 fetch
'data/works.json' 渲染的，所以只改数据就能立刻生效，不需要重建 HTML。
"""
import argparse
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/126 Safari/537.36")
STEAM_API = "https://api.steampowered.com/ISteamRemoteStorage/GetPublishedFileDetails/v1/"
GENTLE_PAUSE = 1.5          # 每次请求之间的间隔，别把 Steam 打下限
TZ8 = timezone(timedelta(hours=8))   # 固定 +08:00：本地手动跑与 CI（UTC）必须写出同一个日期


def repo_root():
    return Path(__file__).resolve().parents[2]


def http_bytes(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def http_json(url, data=None):
    headers = {"User-Agent": UA, "Accept": "application/json"}
    body = None
    if data is not None:
        body = urllib.parse.urlencode(data).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def ymd(ts):
    return datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%d")


def save_cover(img_dir, url, stem):
    """下载封面并规范化：带透明通道存 .png，其余存 .jpg（≤512px）。"""
    from PIL import Image          # 懒加载：只刷数字时根本不需要 Pillow
    data = http_bytes(url)
    im = Image.open(io.BytesIO(data))
    im.load()
    has_alpha = im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info)
    os.makedirs(str(img_dir), exist_ok=True)
    im.thumbnail((512, 512))
    if has_alpha:
        out = img_dir / (stem + ".png")
        im.convert("RGBA").save(str(out), "PNG", optimize=True)
        return "images/works/" + stem + ".png"
    out = img_dir / (stem + ".jpg")
    im.convert("RGB").save(str(out), "JPEG", quality=86, optimize=True)
    return "images/works/" + stem + ".jpg"


def steam_stats(url):
    m = re.search(r"[?&]id=(\d+)", url or "")
    if not m:
        return None, None, "no workshop id in url"
    fid = m.group(1)
    d = http_json(STEAM_API, {"itemcount": 1, "publishedfileids[0]": fid})
    p = (d.get("response", {}).get("publishedfiledetails") or [{}])[0]
    if p.get("result") != 1:
        return None, None, "Steam result=%s (item not found / hidden)" % p.get("result")
    stats = {
        "subscribers": int(p.get("subscriptions") or 0),
        "favorites": int(p.get("favorited") or 0),
        "views": int(p.get("views") or 0),
        "updated": ymd(p["time_updated"]) if p.get("time_updated") else "",
    }
    extra = {
        "title": (p.get("title") or "").strip(),
        "preview_url": p.get("preview_url") or "",
        "stem": "steam-" + fid,
    }
    return stats, extra, None


def github_stats(url):
    m = re.search(r"github\.com/([^/]+)/([^/?#]+)", url or "")
    if not m:
        return None, None, "no github repo in url"
    owner, repo = m.group(1), m.group(2)
    info = http_json("https://api.github.com/repos/%s/%s" % (owner, repo))
    rels = http_json("https://api.github.com/repos/%s/%s/releases" % (owner, repo))
    downloads = 0
    for r in rels if isinstance(rels, list) else []:
        for a in (r.get("assets") or []):
            downloads += int(a.get("download_count") or 0)
    stats = {
        "downloads": downloads,
        "stars": int(info.get("stargazers_count") or 0),
        "updated": (info.get("pushed_at") or "")[:10],
    }
    extra = {
        "title": "",
        "preview_url": "https://github.com/%s.png?size=256" % owner,
        "stem": "github-" + repo.lower(),
    }
    return stats, extra, None


def numbers_only(stats):
    return {k: v for k, v in (stats or {}).items() if k != "fetched"}


def main(argv=None):
    ap = argparse.ArgumentParser(description="refresh works.json stats")
    ap.add_argument("--site-root", default=None,
                    help="站点根目录（默认按脚本位置推断仓库根）")
    ap.add_argument("--stats-only", action="store_true",
                    help="只刷新 stats，不改 title / 封面（CI 用）")
    ap.add_argument("--skip-unchanged", action="store_true",
                    help="数字没变的条目保持原样（CI 用：避免每天生成无意义 PR）")
    ap.add_argument("--dry-run", action="store_true", help="只抓取打印，不写文件")
    args = ap.parse_args(argv)

    root = Path(args.site_root).resolve() if args.site_root else repo_root()
    works_path = root / "data" / "works.json"
    img_dir = root / "images" / "works"

    raw_bytes = works_path.read_bytes()
    eol = "\r\n" if b"\r\n" in raw_bytes else "\n"
    works = json.loads(raw_bytes.decode("utf-8-sig"))
    today = datetime.now(TZ8).strftime("%Y-%m-%d")

    touched = 0
    for w in works:
        plat = (w.get("platform") or "").lower()
        url = w.get("url") or ""
        try:
            if plat == "steam":
                st, extra, err = steam_stats(url)
            elif plat == "github":
                st, extra, err = github_stats(url)
            else:
                st, extra, err = None, None, "unknown platform"
        except Exception as e:                       # 网络抖动：跳过这条，继续下一条
            st, extra, err = None, None, "%s: %s" % (type(e).__name__, str(e)[:120])
        time.sleep(GENTLE_PAUSE)
        if not st:
            print("SKIP #%s %-8s %s" % (w.get("id"), w.get("platform"), err))
            continue
        st["fetched"] = today
        if args.skip_unchanged and numbers_only(w.get("stats")) == numbers_only(st):
            print("SAME #%s %-8s %s（数字未变，保持原样）" % (
                w.get("id"), w.get("platform"), json.dumps(st, ensure_ascii=False)))
            continue
        w["stats"] = st
        touched += 1
        if not args.stats_only:
            if extra.get("title"):
                w["title"] = extra["title"]
            if extra.get("preview_url"):
                try:
                    w["image"] = save_cover(img_dir, extra["preview_url"], extra["stem"])
                except Exception as e:
                    print("  cover failed: %s: %s" % (type(e).__name__, str(e)[:120]))
        print("OK   #%s %-8s %s | title=%s | image=%s" % (
            w.get("id"), w.get("platform"), json.dumps(st, ensure_ascii=False),
            w.get("title"), w.get("image")))

    text = json.dumps(works, ensure_ascii=False, indent=2)
    if eol == "\r\n":
        text = text.replace("\n", "\r\n")
    payload = text.encode("utf-8")
    if args.dry_run:
        print("DRY-RUN：改了 %d 条，未写文件（%d 字节）" % (touched, len(payload)))
        return 0
    if payload == raw_bytes:
        print("NO-CHANGE：works.json 内容未变，不写文件")
        return 0
    with open(str(works_path), "wb") as f:
        f.write(payload)
    print("WROTE %s (%d bytes, eol=%s, %d 条更新)" % (
        works_path, len(payload), "CRLF" if eol == "\r\n" else "LF", touched))
    return 0


if __name__ == "__main__":
    sys.exit(main())
