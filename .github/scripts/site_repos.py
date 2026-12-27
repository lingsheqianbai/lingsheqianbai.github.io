#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公开网站仓库清单 —— 热力图（sync_checkin.py）与最近更新（sync_updates.py）共用的唯一真源。

只统计下面 3 个**公开**网站仓库：
  主站   lingsheqianbai/lingsheqianbai.github.io
  帖子站 lingsheqianbai/lingsheqianbai.githubimages.io
  MHR站  lingsheqianbai/mhr

**私有仓不纳入**：lingsheqianbai/lingsheqianbai-Project-Zomboid-Translate 是私有仓 —— 写进公开页面的
数据会泄露私有仓名，commit 链接对访客也是 404；lingsheqianbai/LSQB-MC-ZH-CN-CH 是停更的非网站汉化仓，
同样不收。以后加子站 / 改目录名只改这一处 SITE_REPOS。

字段：
  key      短键（ASCII）：`--repo KEY=PATH` 的 KEY、CI 里 $RUNNER_TEMP/ext-repos/<key> 的目录名
  label    页面上的短标签（首页「最近更新」的小胶囊、热力图悬停提示）
  full     GitHub owner/repo（链接用 https://github.com/<full>/commit/<hash>）
  sibling  主站同级的本地兄弟目录名（本地自动探测用；CI 里由工作流显式 --repo 传路径）
"""
import os
import sys
from pathlib import Path

SITE_REPOS = [
    {
        "key": "main",
        "label": "主站",
        "full": "lingsheqianbai/lingsheqianbai.github.io",
        "sibling": None,
    },
    {
        "key": "posts",
        "label": "帖子站",
        "full": "lingsheqianbai/lingsheqianbai.githubimages.io",
        "sibling": "lingsheqianbai.githubimages.io-main",
    },
    {
        "key": "mhr",
        "label": "MHR站",
        "full": "lingsheqianbai/mhr",
        "sibling": "mhr",
    },
]

ENV_PREFIX = "SITE_REPO_"   # SITE_REPO_POSTS / SITE_REPO_MHR = 子站仓库路径（可选）


def commit_url(spec, full_hash):
    return "https://github.com/%s/commit/%s" % (spec["full"], full_hash)


def _is_git_dir(p):
    return (Path(p) / ".git").exists()


def resolve_repo_dirs(site_root, overrides=None, allow_missing=False, env=None, extra_base=None):
    """解析各仓库的本地目录，返回按 SITE_REPOS 顺序的 [(spec, Path), ...]（含主站）。

    site_root     主站仓库根
    overrides     {key: path}，来自 --repo KEY=PATH
    allow_missing True 时找不到的子站直接跳过（stderr 打一行 WARN）
    env           环境变量映射（默认 os.environ）
    extra_base    CI 临时拉取目录（默认 $RUNNER_TEMP/ext-repos）
    """
    site_root = Path(site_root).resolve()
    overrides = dict(overrides or {})
    env = os.environ if env is None else env
    if extra_base is None:
        rt = env.get("RUNNER_TEMP") or env.get("TMPDIR") or ""
        extra_base = (Path(rt) / "ext-repos") if rt else None

    out = []
    for spec in SITE_REPOS:
        key = spec["key"]
        if key == "main":
            out.append((spec, site_root))
            continue
        tried = []
        chosen = None
        env_name = ENV_PREFIX + key.upper()

        if key in overrides:
            p = Path(overrides[key])
            tried.append(str(p))
            if not _is_git_dir(p):
                raise SystemExit("--repo %s=%s 指向的不是 git 仓库" % (key, overrides[key]))
            chosen = p
        elif env.get(env_name):
            p = Path(env[env_name])
            tried.append(str(p))
            if not _is_git_dir(p):
                raise SystemExit("环境变量 %s=%s 指向的不是 git 仓库" % (env_name, env[env_name]))
            chosen = p
        else:
            cands = []
            if spec.get("sibling"):
                cands.append(site_root.parent / spec["sibling"])
            if extra_base is not None:
                cands.append(Path(extra_base) / key)
            cands.append(site_root / "_ext-repos" / key)
            for c in cands:
                tried.append(str(c))
                if _is_git_dir(c):
                    chosen = c
                    break

        if chosen is None:
            if allow_missing:
                sys.stderr.write("WARN: 找不到子站仓库 %s（%s），本次跳过\n" % (key, spec["full"]))
                continue
            raise SystemExit(
                "找不到子站仓库 %s（%s）的本地目录。找过：\n  %s\n"
                "用 `--repo %s=路径` 指定，或加 `--allow-missing` 只统计找得到的仓库。"
                % (key, spec["full"], "\n  ".join(tried), key)
            )
        out.append((spec, chosen.resolve()))
    return out
