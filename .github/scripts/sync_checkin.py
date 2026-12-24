#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Recompute data/checkin.json (首页打卡热力图) from the repo's git history.

规则（与维护指南 §12.1 一致）：
- 按 **committer 时间戳** 归日，并统一换算到 **+08:00**（站点的时区）。
  注意：`git log --date=format:` 是按提交自身时区渲染的，跨时区的提交会算错，
  所以这里解析 %cI（带偏移的 ISO 时间）再自己换算。
- 排除 **github-actions[bot]** 的提交（作者或提交者任一命中即排除）：
  同步脚本自己的提交不算打卡，于是「没人提交 → 第二次跑必然 NO-CHANGE」，幂等。
- 写出格式：UTF-8 无 BOM、LF、2 空格缩进、文件末尾换行；days 按日期升序。

用法：
  python .github/scripts/sync_checkin.py            # 只算 + 打摘要 + 打 diff（不写）
  python .github/scripts/sync_checkin.py --write    # 有差异就写文件（CI 用）
  python .github/scripts/sync_checkin.py --check    # 有差异就退出码 1（适合做体检）
"""
import argparse
import io
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

TZ8 = timezone(timedelta(hours=8))
BOT_NAMES = {"github-actions[bot]"}
BOT_EMAIL_PREFIX = "github-actions[bot]@"


def repo_root():
    return Path(__file__).resolve().parents[2]


def is_bot(name, email):
    return (name or "").strip() in BOT_NAMES or (email or "").strip().lower().startswith(BOT_EMAIL_PREFIX)


def count_days(ref):
    """返回 {日期: 次数}，按 committer 时间戳换算到 +08:00 归日，排除 bot 提交。"""
    out = subprocess.run(
        ["git", "log", ref, "--format=%cI|%cn|%ce|%an|%ae"],
        capture_output=True, text=True, cwd=str(repo_root()),
    )
    if out.returncode != 0:
        raise SystemExit("git log 失败: " + (out.stderr or "").strip()[:300])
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


def build_payload(days):
    ordered = {k: days[k] for k in sorted(days)}
    latest = ordered and max(ordered) or ""
    return {"updated": latest, "days": ordered}


def serialize(payload):
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description="recompute data/checkin.json from git history")
    ap.add_argument("--site-root", default=None, help="仓库根（默认按脚本位置推断）")
    ap.add_argument("--ref", default="main", help="统计哪个 ref 的历史（默认 main）")
    ap.add_argument("--write", action="store_true", help="有差异就写文件")
    ap.add_argument("--check", action="store_true", help="有差异就退出码 1（只体检，不写）")
    args = ap.parse_args(argv)

    root = Path(args.site_root).resolve() if args.site_root else repo_root()
    path = root / "data" / "checkin.json"

    days, skipped = count_days(args.ref)
    payload = build_payload(days)
    text = serialize(payload)

    old_text = ""
    if path.exists():
        old_text = path.read_bytes().decode("utf-8-sig")
    old = json.loads(old_text) if old_text else {}

    old_days = old.get("days") or {}
    changed_days = {d: (old_days.get(d, 0), payload["days"].get(d, 0))
                    for d in set(old_days) | set(payload["days"])
                    if old_days.get(d, 0) != payload["days"].get(d, 0)}

    print("统计 ref=%s（committer 时间换算 +08:00，排除 bot 提交 %d 条）" % (args.ref, skipped))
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
