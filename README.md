<div align="center">

<img src=".github/icons/banner-zh.svg" width="100%" alt="每天60秒读懂世界">

**每日热点 · 中文语音 · 一图速览 · RSS 订阅**

Daily headlines · Chinese audio · Shareable cards · RSS

[![60s Pipeline](https://github.com/nodesire7/60s/actions/workflows/60s.yml/badge.svg?branch=main)](https://github.com/nodesire7/60s/actions/workflows/60s.yml)
[![GitHub Pages](https://img.shields.io/badge/GitHub%20Pages-Website-2088FF?logo=github&logoColor=white)](https://nodesire7.github.io/60s/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[简体中文](README.md) · [English](README.en.md)

</div>

<p align="center">
<a href="https://60s.gbtgame.me/"><img src=".github/icons/nav-zh-read.svg" width="31%" alt="在线阅读"></a>
<a href="https://60s.gbtgame.me/60s.mp3"><img src=".github/icons/nav-zh-audio.svg" width="31%" alt="语音播报"></a>
<a href="https://60s.gbtgame.me/60s.webp"><img src=".github/icons/nav-zh-image.svg" width="31%" alt="分享卡片"></a>
</p>
<p align="center">
<a href="https://60s.gbtgame.me/zhihu_daily_news.xml"><img src=".github/icons/nav-zh-rss.svg" width="31%" alt="RSS 订阅"></a>
<a href="https://github.com/nodesire7/60s/actions"><img src=".github/icons/nav-zh-actions.svg" width="31%" alt="运行记录"></a>
<a href="https://nodesire7.github.io/60s/"><img src=".github/icons/nav-zh-pages.svg" width="31%" alt="GitHub Pages"></a>
</p>

<p align="center"><a href="#功能">功能</a> · <a href="#自动化架构">自动化架构</a> · <a href="#数据源">数据源</a> · <a href="#文件结构">文件结构</a> · <a href="#本地运行">本地运行</a> · <a href="#自建-runner-与部署">部署</a> · <a href="#性能与维护">维护</a> · <a href="#许可">许可</a></p>

---

## 项目简介

每日热点新闻聚合、中文语音播报、RSS 订阅与 WebP 分享卡片。当前新闻来自上游公开 API，本项目负责获取、整理、生成与发布。

<details>
<summary>预览今日新闻分享卡片</summary>

<p align="center"><a href="https://60s.gbtgame.me/60s.webp"><img src="60s.webp" width="325" alt="每日新闻卡片"></a></p>

</details>

## 功能

- 每日新闻、微语、日期及主题配色。
- 中文 TTS 播报（edge-tts，VITS 备用）。
- Selenium 无头浏览器生成 650px 宽 WebP 分享卡片。
- 静态 HTML、RSS、音频与图片同步发布。
- 当日数据与 SHA256 清单校验，避免复用旧新闻。
- GitHub Pages 部署、Cloudflare 指定 URL 缓存清理、线上完整性验收。
- 自建 Docker Runner 持久化 Python 虚拟环境、pip、Chrome 与 ChromeDriver 缓存。

## 自动化架构

唯一工作流：[.github/workflows/60s.yml](.github/workflows/60s.yml)。

```mermaid
flowchart TD
    A[build: 日期检查 / 新闻生成 / Git 提交] --> B[deploy: 版本检查 / 打包 / Pages]
    B --> C[verify: Cloudflare / SHA256 验收]
```

三个 Job 使用同一并发组，构建提交 SHA 传递给后续 Job。Pages 的写入与 OIDC 权限仅授予部署 Job；构建 Job 使用 GITHUB_TOKEN 提交数据。已匹配的线上版本无需重复部署。

### 调度（北京时间）

| 时间 | 行为 |
|---|---|
| 04:00–12:00，每小时 | 自动检查当日数据，必要时构建及发布 |
| 21:00 | Watchdog：缓存维护、当日日期与线上完整性检查 |
| main 分支 push | 自动检查并按需发布 |

服务器 cron 以北京时间触发自托管 Runner，GitHub Actions 负责工作流调度。上游未发布时等待后续轮询；生成失败则任务失败。Watchdog 会拒绝过期数据。

### 手动运行

打开 [60s Pipeline](https://github.com/nodesire7/60s/actions/workflows/60s.yml)，选择 Run workflow、main 和 mode。

| mode | 用途 |
|---|---|
| auto | 自动检查、按需构建及发布 |
| force | 强制重新生成当日数据，按需部署 |
| deploy | 仅重新部署已提交的产物 |
| purge | 清理指定 Cloudflare URL 并验收 |
| verify | 仅线上完整性验收 |
| watchdog | 当日日期检查、缓存维护及线上验收 |
| maintenance | 本地缓存维护与容量统计 |

## 数据源

上游：[vikiboss/60s](https://github.com/vikiboss/60s) 及其[官方静态数据服务](https://github.com/vikiboss/60s-static-host)。生产采集按北京时间日期请求 JSON：

1. `https://60s-static.viki.moe/60s/YYYY-MM-DD.json`
2. `https://cdn.jsdelivr.net/gh/vikiboss/60s-static-host@main/static/60s/YYYY-MM-DD.json`（仅网络或 5xx 故障回退）

两者属于同一公开数据服务；共享限频、429 冷却，403、404、过期或不完整数据均不扇出请求。不再依赖限额严格的动态调试 API 或自动知乎爬虫。严格校验当日日期、15 条不重复新闻及微语，不通过则保留上一版。12:00 后仍无今日有效数据时任务明确失败，21:00 watchdog 仍按原计划运行。首次成功部署即清理对应缓存并验收七项产物，已有正确版本不重复部署。

项目不自行声称采编或核实新闻。主程序退出码：0 成功，3 当日数据尚未取得、等待轮询，1 失败。

## 文件结构

| 文件 | 用途 |
|---|---|
| sixty_seconds_daily.py | 主流程：API、RSS、HTML、TTS、WebP |
| rss_to_tts.py | RSS 转语音 |
| generate_webp.py | 浏览器截图 |
| verify_release.py | 本地清单及线上 SHA256 校验 |
| .github/workflows/60s.yml | 唯一自动化工作流 |
| requirements.txt | Python 依赖 |
| 60s.html / index.html | 生成的网页 |
| 60s.mp3 / 60s.webp | 音频及分享卡片 |
| zhihu_daily_news.xml | RSS |
| data-date.txt | 数据日期 |
| build-manifest.json | 数据日期及五项核心产物 SHA256 |
| css/、favicon.svg、CNAME、ads.txt | 静态站点资源 |

## 本地运行

推荐 Python 3.12，安装可用的 Chrome/Chromium 与匹配的 ChromeDriver。

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python sixty_seconds_daily.py
```

Windows PowerShell 使用 `.\.venv\Scripts\Activate.ps1`，CMD 使用 `.venv\Scripts\activate.bat`。CI 使用 CHROME_PATH、CHROMEDRIVER_PATH 指定匹配的浏览器与驱动。

```bash
python rss_to_tts.py --output 60s
python generate_webp.py
python verify_release.py --attempts 3
python verify_release.py --today --attempts 3
```

验收脚本需要工作流生成的有效 build-manifest.json；单独运行生成工具后，不能假定旧清单仍有效。

发布后先以独立缓存键确认新 MP3/WebP 已可读取，再执行原有定向清缓存，最后始终严格校验七个真实公开 URL。只有媒体失败而其余产物完全匹配时，后续自动轮次不重新构建或部署；确认新媒体已能读取且真实 URL 仍不匹配后才定向清理失败媒体。失配日志包含预期/实际 SHA256、字节数、HTTP 状态和缓存响应头；所有重试都有上限，仍不能恢复则保持失败。

## 自建 Runner 与部署

生产任务使用 Ubuntu 上的 Linux x64 Docker Self-hosted Runner，必须具有全部标签：`self-hosted`、`linux`、`x64`、`60s-docker`。

- 在仓库 Settings → Actions → Runners 获取短期注册令牌，按 GitHub 指引注册专用 Runner。
- 容器镜像预装浏览器系统依赖、Git、curl、Python 等基础工具；工作流不执行 sudo 或 apt 安装。
- 使用非 root 专用账号，不挂载 Docker socket，不开启 privileged；保留持久化工作目录与工具缓存卷。
- 工具缓存位于 /opt/hostedtoolcache，包含 60s-venv、60s-pip、setup-chrome。
- Settings → Pages → Source 选择 GitHub Actions，自定义域名为 60s.gbtgame.me。
- 保证 Runner 能访问上游 API、TTS、GitHub、浏览器下载服务和 Cloudflare API。

不要提交 Runner 注册令牌或 Cloudflare 密钥。公开仓库的自建 Runner 不应执行不受信任的 PR 代码。

### Cloudflare

仓库 Actions Secrets 必须配置：

| Secret | 用途 |
|---|---|
| CLOUDFLARE_API_TOKEN | 限定目标 Zone 的 Cache Purge 权限 |
| CLOUDFLARE_ZONE_ID | gbtgame.me 对应 Zone ID |

成功部署后清理首页、HTML、音频、图片、RSS、清单与日期文件的指定 URL。缺少密钥时，需要清理的任务会失败，而非静默跳过。

对 60s.gbtgame.me 禁用 Rocket Loader 等会改写 HTML 的功能。线上验收采用带 SHA256 与变化 nonce 的 URL、并发请求及最多三次重试；严格比较七个文件的字节哈希。该方式不等于证明所有普通 URL 缓存键均已刷新。

## 性能与维护

2026-11-30 的[完整发布实测](https://github.com/nodesire7/60s/actions/runs/46353235446)：全链路 84 秒，新闻生成脚本 8.632 秒，Python、Chrome、ChromeDriver 缓存均命中，线上七项校验全部通过。耗时随网络与上游变化。

Python 过期虚拟环境按 30 天维护；Chrome 历史数字版本目录目前只扫描报告，不自动删除，stable 缓存保留。maintenance 和 watchdog 新版维护步骤尚待实测。官方 deploy-pages v5.0.1 仍有 DEP0040 上游警告，不影响已验证的部署，不屏蔽警告。

## 许可

代码采用 [MIT License](LICENSE)。上游新闻及第三方内容遵循各自权利与许可，仅供参考。
