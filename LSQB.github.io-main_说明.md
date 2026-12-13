# LSQB.github.io（个人站主站）说明

> 千白的个人站，GitHub Pages 托管，仓库 `lingsheqianbai/LSQB.github.io`。
> 本目录是**主站全部页面**的唯一入口；子站只管帖子，见 `websites\网页维护_说明.md`。
> 2026-11-28 补写：原说明停在 6 月，落后 167 天。

## 页面

| 文件 | 用途 |
| --- | --- |
| `index.html` | 主页 |
| `moments.html` | 动态 |
| `data\posts.json` | 帖子数据 |
| `projects.html`（129 KB） | 项目页：游戏卡片 + 详情视图 + 折叠块，所有内容块默认收起 |
| `works.html` | 作品集 |
| `thanks.html` | 致谢（「小团队」只放文字不挂链接） |
| `repo.html` | 仓库页 |

## 数据

- `data\games.json`、`moments.json`、`posts.json`：站点总数据
- `data\<游戏>\`：按游戏分目录（7 Days、JOJO、Minecraft、Project Zomboid、ROOM、Roco Kingdom World、Sons of the Forest、White Day、Life is Strange、MHR、Only You、Kingdom Two Crowns）
- 文件夹名带空格的用 `%20` 编码

## 站点约定（来自协作约定，2026-11-27 版）

- **两站分工**：主站＝全部页面唯一入口；子站＝只负责帖子（`posts.html` / 帖子详情页 / `data\posts.json` / `mod_posts`），子站其他页面是历史副本不再维护。
- **版本号**＝总提交数（主站+子站）÷10，每提交 +0.1；每次推送手动更新 `data\version.json`，忘更新千白会说「版本号没更」。
- **写数据只做增删补**，永远不用「覆盖整个列表」重建——「开端」因此被误删两次。
- **推送频率**：一小时内不超过 8 次（GitHub Pages 每小时 10 次构建软限制）。
- 推送前先本地自检（计数、跳转、空标签），把状态和待定项报清；千白看线上验收。

## 部署

`README.md` 里那套命令路径还是旧的 `A:\LSQB.github.io-main`，实际应在本目录执行：

```bash
cd A:\DeepSeekOffice\websites\sites\LSQB.github.io-main
git status
git add .
git commit -m "更新网站"
git push origin main
```

本机 PATH 里没有 git，用 Git Bash 或全路径 `C:\Program Files\Git\bin\git.exe`。

## 待清理

- 目录里的 `记忆卡-2026-11-27.md`（136 KB）是星汐的记忆卡误放，不属于网站，建议移到 `archive\` 或删除。

_2026-11-28 · 溯_
