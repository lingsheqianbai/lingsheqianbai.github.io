#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Recompute data/checkin.json (首页打卡热力图) from the public site repos' git history.

统计口径（2026-12-27 起：主站 + 两个公开子站一起算）：
- 统计 SITE_REPOS 里的 3 个**公开**网站仓库（主站 / 帖子站 / MHR站 —— 清单见 site_repos.py，
  私有仓与停更汉化仓不纳入）各自的提交数，按日相加。
- 每个仓库都按 **committer 时间戳** 归日，并统一换算到 **+08:00**（站点的时区）。
  注意：`git log --date=format:` 是按提交自身时区渲染的，跨时区的提交会算错，
  所以这里解析 %cI（带偏移的 ISO 时间）再自己换算。
- 排除 **github-actions[bot]** 的提交（作者或提交者任一命中即排除）：
  同步脚本自己的提交不算打卡，于是「没人提交 → 第二次跑必然 NO-CHANGE」，幂等。
- 输出字段：
    days    {日期: 三仓非 bot 提交数之和}  —— 与旧版格式 100% 相同（值是数字），首页热力图直接读
    byRepo  {短标签: {日期: 次数}}         —— 新增，各仓自己的每日计数，悬停提示用
    updated 最新活跃日
  写出格式：UTF-8 无 BOM、LF、2 空格缩进、文件末尾换行；days 按日期升序。
  （本地 Windows 仓库 core.autocrlf=true 时工作区文件可能是 CRLF —— 读旧文件时统一成 LF 再比，
  免得「内容一样却被判成有差异」。）

子站仓库目录怎么找（除主站外的 posts / mhr）：
  1. `--repo KEY=PATH`（可重复；KEY 见 site_repos.py：posts / mhr）
  2. 环境变量 SITE_REPO_POSTS / SITE_REPO_MHR
  3. 自动探测：主站同级兄弟目录（<site>/../lingsheqianbai.githubimages.io-main、../mhr）、
     $RUNNER_TEMP/ext-repos/<key>（CI 把 git clone 放这儿：仓库目录之外，不污染 git status）、
     <site>/_ext-repos/<key>
  找不到 → 明确报错退出（`--allow-missing` 可放宽成只统计找得到的仓库）。

用法：
  python .github/scripts/sync_checkin.py            # 只算 + 打摘要 + 打 diff（不写）
  python .github/scripts/sync_checkin.py --write    # 有差异就写文件（CI 用）
  python .github/scripts/sync_checkin.py --check    # 有差异就退出码 1（适合做体检）
"""
import argparse
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_repos import SITE_REPOS, resolve_repo_dirs  # noqa: E402

TZ8 = timezone(timedelta(hours=8))
BOT_NAMES = {"github-actions[bot]"}
BOT_EMAIL_PREFIX = "github-actions[bot]@"


def repo_root():
    return Path(__file__).resolve().parents[2]


def is_bot(name, email):
    return (name or "").strip() in BOT_NAMES or (email or "").strip().lower().startswith(BOT_EMAIL_PREFIX)


def count_days(path, ref):
    """返回 ({日期: 次数}, 跳过的 bot 数)，按 committer 时间戳换算到 +08:00 归日，排除 bot 提交。"""
    fmt = "%cI|%cn|%ce|%an|%ae"
    out = subprocess.run(
        ["git", "log", ref, "--format=" + fmt],
        capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(path),
    )
    if out.returncode != 0:
        # 个别 checkout（或本地新建仓）可能没有 main 分支 → 退回 HEAD 再试
        out = subprocess.run(
            ["git", "log", "HEAD", "--format=" + fmt],
            capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=str(path),
        )
        if out.returncode != 0:
            raise SystemExit("git log 失败（%s）: %s" % (path, (out.stderr or "").strip()[:300]))
    days = {}
    skipped = 0
    for line in out.stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("|")
        if len(parts) < 5:
            continue
        iso, cn, ce, an, ae = parts[0], parts[1], parts[2], parts[3], parts[4]
        if is_bot(cn, ce) or is_bot(an, ae):
            skipped += 1
            continue
        try:
            dt = datetime.fromisoformat(iso.strip().replace("Z", "+00:00")).astimezone(TZ8)
        except ValueError:
            continue
        key = dt.strftime("%Y-%m-%d")
        days[key] = days.get(key, 0) + 1
    return days, skipped


def build_payload(by_repo):
    """by_repo: [(label, days), ...]（按 SITE_REPOS 顺序）→ 写出的 payload。"""
    total = {}
    for _, days in by_repo:
        for k, v in days.items():
            total[k] = total.get(k, 0) + v
    ordered = {k: total[k] for k in sorted(total)}
    latest = max(ordered) if ordered else ""
    payload = {"updated": latest, "days": ordered}
    payload["byRepo"] = {label: {k: days[k] for k in sorted(days)} for label, days in by_repo}
    return payload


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
    ap = argparse.ArgumentParser(description="recompute data/checkin.json from the public site repos' git history")
    ap.add_argument("--site-root", default=None, help="主站仓库根（默认按脚本位置推断）")
    ap.add_argument("--ref", default="main", help="统计哪个 ref 的历史（默认 main，失败退回 HEAD）")
    ap.add_argument("--repo", action="append", default=[], metavar="KEY=PATH",
                    help="子站仓库目录（可重复；KEY 见 site_repos.py 的 posts / mhr）")
    ap.add_argument("--allow-missing", action="store_true", help="找不到子站仓库时跳过而不是报错")
    ap.add_argument("--write", action="store_true", help="有差异就写文件")
    ap.add_argument("--check", action="store_true", help="有差异就退出码 1（只体检，不写）")
    args = ap.parse_args(argv)

    root = Path(args.site_root).resolve() if args.site_root else repo_root()
    path = root / "data" / "checkin.json"
    overrides = parse_overrides(args.repo)

    repos = resolve_repo_dirs(root, overrides=overrides, allow_missing=args.allow_missing)

    print("统计 ref=%s（3 个公开网站仓库合计；committer 时间换算 +08:00；排除 github-actions[bot]）" % args.ref)
    by_repo = []
    skipped_total = 0
    for spec, dpath in repos:
        days, skipped = count_days(dpath, args.ref)
        by_repo.append((spec["label"], days))
        skipped_total += skipped
        print("  %-4s %-36s %6d 次 / %3d 个活跃日（排除 bot %d 条）"
              % (spec["label"], str(dpath), sum(days.values()), len(days), skipped))

    payload = build_payload(by_repo)
    text = serialize(payload)

    old_text = ""
    if path.exists():
        old_text = path.read_bytes().decode("utf-8-sig").replace("\r\n", "\n")
    old = json.loads(old_text) if old_text else {}

    old_days = old.get("days") or {}
    changed_days = {d: (old_days.get(d, 0), payload["days"].get(d, 0))
                    for d in set(old_days) | set(payload["days"])
                    if old_days.get(d, 0) != payload["days"].get(d, 0)}

    print("排除 bot 共 %d 条" % skipped_total)
    print("算得：%d 个活跃日 / 共 %d 次；最新一天 %s" % (
        len(payload["days"]), sum(payload["days"].values()), payload["updated"]))
    print("文件里：%d 个活跃日 / 共 %d 次；updated=%s" % (
        len(old_days), sum(old_days.values()), old.get("updated")))
    if changed_days:
        print("差异天（文件 -> 实算）:")
        for d in sorted(changed_days):
            print("   ", d, changed_days[d][0], "->", changed_days[d][1])
    else:
        print("差异天：无")
    if old.get("byRepo") != payload["byRepo"]:
        print("byRepo：与文件不同（各仓每日明细会被刷新）")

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
