#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Recompute data/updates.json (首页「D · UPDATES 最近更新」) from the public site repos' git history.

统计口径（2026-12-27 起：主站 + 两个公开子站一起汇总）：
- 汇总 SITE_REPOS 里的 3 个**公开**网站仓库（主站 / 帖子站 / MHR站 —— 清单见 site_repos.py，
  私有仓与停更汉化仓不纳入）的提交，按 **committer 时间戳** 倒序合并，取最新 --count 条
  （默认 15 —— 与维护指南 §7「保持 15 条」一致，首页卡片不会被撑爆）。
- 排除 **github-actions[bot]** 的提交（作者或提交者任一命中即排除）：「chore(data): sync ...」
  这类纯数据同步提交不算更新，也让工作流重复跑时结果不变（幂等）。
  bump 提交（chore: refresh updates.json and bump version to X）照旧保留 —— 与旧 gen_updates.py 一致。
- 每条 item：
    date      提交作者日期 YYYY-MM-DD（--date=short，与旧 gen_updates.py 相同）
    hash      git 缩写短 hash（页面显示用）
    title     提交标题
    repo      短标签（主站 / 帖子站 / MHR站 —— 首页小胶囊、repo.html 灰字）
    repoFull  GitHub owner/repo（lingsheqianbai/mhr）
    url       对应仓库的 commit 链接（完整 40 位 hash —— 绝不串仓）
  旧字段 date / hash / title 原样保留，老代码只读这三个字段也不会坏。
- 顶层 updated = 最新一条的 date（确定性值：没有新提交就不变，30 分钟一次的 cron 不会天天改文件）。
- 写出格式：UTF-8 无 BOM、LF、2 空格缩进、文件末尾换行（与 git 里的 data/updates.json 现状一致；
  本地 Windows core.autocrlf=true 时读旧文件时统一成 LF 再比）。

注意：data/version.json 的版本号公式（commitsMain + commitsSub）**不在本脚本范围**，
加了 MHR 站之后版本号依然只数主站 + 帖子站 —— 要不要把 MHR 纳入由千白以后定。

用法：
  python .github/scripts/sync_updates.py            # 只算 + 打摘要 + diff（不写）
  python .github/scripts/sync_updates.py --write    # 有差异就写文件（CI 用）
  python .github/scripts/sync_updates.py --check    # 有差异退出码 1（体检）
  python .github/scripts/sync_updates.py --count 15 --repo posts=../... --repo mhr=../mhr
  python .github/scripts/sync_updates.py --main-only   # 只看主站（旧行为）
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_repos import SITE_REPOS, resolve_repo_dirs, commit_url  # noqa: E402

BOT_NAMES = {"github-actions[bot]"}
BOT_EMAIL_PREFIX = "github-actions[bot]@"
FMT = "%H%x1f%h%x1f%ct%x1f%ad%x1f%an%x1f%ae%x1f%cn%x1f%ce%x1f%s"
DEFAULT_COUNT = 15


def repo_root():
    return Path(__file__).resolve().parents[2]


def is_bot(name, email):
    return (name or "").strip() in BOT_NAMES or (email or "").strip().lower().startswith(BOT_EMAIL_PREFIX)


def list_commits(path, ref):
    """返回 [(full, short, cts, adate, an, ae, cn, ce, subject), ...]（git log 顺序）。"""
    out = subprocess.run(
        ["git", "log", ref, "--date=short", "--format=" + FMT],
        capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(path),
    )
    if out.returncode != 0:
        # 个别 checkout 可能没有 main 分支 → 退回 HEAD 再试
        out = subprocess.run(
            ["git", "log", "HEAD", "--date=short", "--format=" + FMT],
            capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(path),
        )
        if out.returncode != 0:
            raise SystemExit("git log 失败（%s）: %s" % (path, (out.stderr or "").strip()[:300]))
    rows = []
    for line in out.stdout.splitlines():
        if not line.strip() or line.count("\x1f") < 8:
            continue
        rows.append(tuple(line.split("\x1f", 8)))
    return rows


def collect(repos, count):
    """repos: [(spec, Path), ...] → (items, skipped_bot)。"""
    cands = []
    skipped = 0
    for spec, path in repos:
        for (full, short, cts, adate, an, ae, cn, ce, subject) in list_commits(path, "main"):
            if is_bot(an, ae) or is_bot(cn, ce):
                skipped += 1
                continue
            try:
                cts_i = int(cts)
            except ValueError:
                cts_i = 0
            cands.append({
                "_ct": cts_i,
                "date": adate,
                "hash": short,
                "title": subject.strip(),
                "repo": spec["label"],
                "repoFull": spec["full"],
                "url": commit_url(spec, full),
            })
    # committer 时间倒序；sort 是稳定的 → 同一秒的按 SITE_REPOS 顺序 / git log 顺序
    cands.sort(key=lambda c: c["_ct"], reverse=True)
    items = [{k: v for k, v in c.items() if k != "_ct"} for c in cands[:count]]
    return items, skipped


def serialize(payload):
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def parse_overrides(items):
    out = {}
    for item in items or []:
        if "=" not in item:
            raise SystemExit("--repo 要写成 KEY=PATH，例如 --repo mhr=../mhr")
        k, v = item.split("=", 1)
        k = k.strip()
        if k not in [s["key"] for s in SITE_REPOS] or k == "main":
            raise SystemExit("--repo 的 KEY 只能是子站 key（%s），收到：%s"
                             % ("/".join(s["key"] for s in SITE_REPOS if s["key"] != "main"), k))
        out[k] = v.strip()
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="recompute data/updates.json from the public site repos' git history")
    ap.add_argument("--site-root", default=None, help="主站仓库根（默认按脚本位置推断）")
    ap.add_argument("--count", type=int, default=DEFAULT_COUNT, help="保留条数（默认 15）")
    ap.add_argument("--repo", action="append", default=[], metavar="KEY=PATH",
                    help="子站仓库目录（可重复；KEY 见 site_repos.py 的 posts / mhr）")
    ap.add_argument("--allow-missing", action="store_true", help="找不到子站仓库时跳过而不是报错")
    ap.add_argument("--main-only", action="store_true", help="只统计主站（旧行为）")
    ap.add_argument("--all-repos", action="store_true", help="兼容旧叫法：默认就是跨仓汇总，这个开关不做额外事")
    ap.add_argument("--write", action="store_true", help="有差异就写文件")
    ap.add_argument("--check", action="store_true", help="有差异就退出码 1（体检，不写）")
    args = ap.parse_args(argv)

    root = Path(args.site_root).resolve() if args.site_root else repo_root()
    path = root / "data" / "updates.json"

    if args.main_only:
        repos = [(SITE_REPOS[0], root)]
    else:
        repos = resolve_repo_dirs(root, overrides=parse_overrides(args.repo),
                                  allow_missing=args.allow_missing)

    items, skipped = collect(repos, args.count)
    payload = {"updated": items[0]["date"] if items else "", "items": items}
    text = serialize(payload)

    old_text = ""
    if path.exists():
        old_text = path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n")
    old = json.loads(old_text) if old_text else {}
    old_items = old.get("items") or []
    old_sig = [(i.get("date"), i.get("hash"), i.get("title")) for i in old_items]
    new_sig = [(i["date"], i["hash"], i["title"]) for i in items]

    print("汇总 %d 个仓库（committer 时间倒序取前 %d 条；排除 github-actions[bot] %d 条）"
          % (len(repos), args.count, skipped))
    for spec, p in repos:
        print("  %-4s %s" % (spec["label"], p))
    print("算得：%d 条，updated=%s；文件里：%d 条，updated=%s"
          % (len(items), payload["updated"], len(old_items), old.get("updated")))
    for it in items:
        print("  %s  %-4s %s  %s" % (it["date"], it["repo"], it["hash"], it["title"][:72]))
    if old_sig != new_sig:
        print("清单：与文件不同（文件 -> 实算）")
        for i in range(max(len(old_sig), len(new_sig))):
            a = old_sig[i] if i < len(old_sig) else None
            b = new_sig[i] if i < len(new_sig) else None
            if a != b:
                print("   #%d  %s -> %s" % (i + 1, a and a[1], b and b[1]))
    else:
        print("清单：与文件一致")

    same = old_text == text
    if same:
        print("NO-CHANGE：文件已是最新，不写")
        return 0
    if args.check:
        print("CHECK-FAIL：文件与实算不一致（--check 只体检，未写）")
        return 1
    if not args.write:
        print("DRY-RUN：未写文件（加 --write 才写）")
        return 0
    with open(str(path), "wb") as f:
        f.write(text.encode("utf-8"))
    print("WROTE %s (%d bytes, LF, 无 BOM)" % (path, len(text.encode("utf-8"))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
