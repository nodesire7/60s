# 每天60秒读懂世界

> 每天60秒读懂世界 — AI精选全球最新15条热点新闻，自动生成TTS语音播报与精美分享卡片

[![Daily Build](https://github.com/nodesire7/60s/actions/workflows/daily-build.yml/badge.svg)](https://github.com/nodesire7/60s/actions/workflows/daily-build.yml)
[![GitHub Pages](https://img.shields.io/badge/Pages-Online-brightgreen)](https://nodesire7.github.io/60s/)
[![License](https://img.shields.io/badge/License-MIT-blue)](LICENSE)

**[🌐 在线页面](https://nodesire7.github.io/60s/)** | **[🎧 今日音频](https://nodesire7.github.io/60s/60s.mp3)** | **[📊 构建历史](https://github.com/nodesire7/60s/actions)**

## 功能特性

- **AI精选新闻** — 每日自动抓取最新15条全球热点，含微语金句
- **TTS语音播报** — edge-tts合成中文语音，可直接播放收听
- **精美分享卡片** — WebP截图生成，650px宽度适配手机分享
- **按周配色** — 12种主题颜色每周轮换，视觉不单调
- **GitHub Pages** — 自动部署静态页面，支持音频播放
- **定时构建** — 每天 06:00–12:40 每 20 分钟检测，当天已生成则跳过，未生成则继续轮询

## 页面截图

| 日期卡片 | 新闻列表 | 音频播放 |
|:---:|:---:|:---:|
| 按周配色 + 农历显示 | 15条精炼新闻 | 一键播放60s.mp3 |

## 技术栈

| 模块 | 技术 |
|------|------|
| 新闻抓取 | Python + Requests + BeautifulSoup |
| RSS生成 | feedgen |
| TTS语音 | edge-tts (VITS API备用) |
| 截图生成 | Selenium + Chrome Headless + Pillow |
| 前端页面 | HTML5 + CSS3 + Vanilla JS |
| 自动部署 | GitHub Actions + GitHub Pages |
| 广告 | Google AdSense Auto Ads |

## 项目结构

```
├── sixty_seconds_daily.py   # 主编排：API → RSS → TTS → WebP
├── rss_to_tts.py            # RSS XML → 语音合成
├── scrapers*.py             # 多种爬虫实现
├── generate_webp.py         # 独立截图工具
├── 60s.html / index.html    # 页面模板
├── .github/workflows/       # CI/CD 定时构建
├── zhihu_daily_news.xml     # 每日RSS数据
├── data-date.txt            # 已生成数据的日期（CI 判断是否跳过）
└── 60s.mp3 / 60s.webp       # 每日输出产物
```

## 本地使用

```bash
pip install -r requirements.txt

# 完整流程
python sixty_seconds_daily.py

# 仅生成TTS
python rss_to_tts.py --output 60s

# 仅生成截图（需要浏览器）
python generate_webp.py
```

## 数据源

新闻来自开源项目 **[vikiboss/60s](https://github.com/vikiboss/60s)** 的公开 API：

| 顺序 | 接口 |
|------|------|
| 1（主） | `https://60s.viki.moe/v2/60s` |
| 2（备） | `https://60s-api.viki.moe/v2/60s` |
| 3（备） | `https://60s.afei7.com/v2/60s` |

所有接口都拿不到**当天**数据时，流程会返回 `3`（上游尚未发布）或 `1`（数据源故障），
不会再像以前那样拿仓库里的旧 XML 继续生成，从而避免"页面停更但 CI 显示成功"。

## 定时构建

上游的更新集中在早上，所以 GitHub Actions 只在**北京时间 06:00–12:40 每 20 分钟**检测一次，其余时间不触发：

| 检测结果 | 行为 |
|------|------|
| `data-date.txt` 已经是今天 | 直接跳过（约 10 秒），当天不再构建 |
| 还没有今天的数据 | 抓取 → RSS → TTS → WebP → 提交部署；没拿到就等下一轮继续轮询 |

- 上游已发布但抓取失败、或数据源临时不可用 → 退出码 3，跳过等待下一轮，**不会复用旧数据**；
- 数据已拿到但生成失败（RSS/HTML/TTS/WebP）→ 退出码 1，红叉报警；
- 每天 21:00 另有值守任务（`daily-watchdog.yml`）：只有一整天都没生成当天数据时才报警一次，避免轮询刷屏。

> 数据日期记录在 `data-date.txt`，CI 与本地都以它为准，不再靠 `pubDate` 猜测。

### CDN 缓存（重要）

站点 `60s.gbtgame.me` 走 Cloudflare 代理，首页 `/` 会被整页缓存。
实测即使源站（GitHub Pages）已经更新，`https://60s.gbtgame.me/` 仍会返回旧的 HTML（缓存超过 30 分钟仍未刷新），
这是"页面没更新"的第二个原因。建议二选一：

1. Cloudflare 后台 → Caching → Cache Rules：对 `60s.gbtgame.me/` 设置 **Bypass cache**（或 Edge TTL 2 分钟）；
2. 或在仓库 Secrets 里配置 `CLOUDFLARE_API_TOKEN`、`CLOUDFLARE_ZONE_ID`，
   工作流会在推送后自动 purge 首页缓存（未配置时该步骤自动跳过）。

验证方法：`curl -sI https://60s.gbtgame.me/ | grep -i cf-cache`，
或加一个时间戳参数（如 `/?v=123`）绕过缓存，对比两边内容是否一致。

## 许可

文本由AI生成，仅供参考。代码开源。


## 使用自己的 Ubuntu 服务器运行 GitHub Actions

本项目的定时构建和每日验收已改为使用 GitHub Self-hosted Runner。GitHub 仍负责 cron 触发、日志和失败通知，实际任务在绑定到仓库的 Ubuntu 服务器上执行。

### 服务器要求

- Ubuntu 22.04/24.04，x86_64
- Python 3.12、Git、curl
- 管理员提前安装 Chrome 系统库和中文字体；Runner 使用独立无 sudo 权限的账号，不在工作流中执行 apt。
- Runner 账号需要对仓库有 Contents: Read and write 权限（使用仓库自动提供的 GITHUB_TOKEN 即可）
- 服务器需要能访问新闻 API、Edge TTS/VITS、GitHub 和 Cloudflare API（如启用缓存清理）

### 配置 Runner

1. 打开 GitHub 仓库 Settings → Actions → Runners → New self-hosted runner。
2. 选择 Linux / x64，按 GitHub 页面给出的最新命令在服务器上下载、配置 Runner。
3. 配置时选择当前仓库 `nodesire7/60s`，Runner labels 保留 `self-hosted`、`linux`、`x64`。
4. 按 GitHub 页面说明将 Runner 安装为 systemd 服务并启动，确认 Settings → Actions → Runners 显示 Idle / Online。
5. 不要把 Runner 注册令牌写进仓库或提交到代码；令牌是短时有效的，必须从 GitHub 设置页面现场获取。

### 首次运行与验证

在仓库 Actions 页面手动运行 Daily 60s Build。确认日志中的 runner 是你的服务器，并检查任务是否完成；成功后检查 `data-date.txt`、`60s.mp3`、`60s.webp` 和 GitHub 提交记录。

管理员预装依赖：`sudo apt-get install -y git curl unzip libegl1 libopengl0 libgbm1 libnss3 libatk-bridge2.0-0 libxkbcommon0 libxcomposite1 libxdamage1 libxrandr2 fonts-noto-cjk`。公开仓库的自托管 Runner 仍有风险，推荐独立隔离虚拟机，不与生产业务共享账号、密钥或网络权限。不要批准不可信外部 PR 工作流。

### 执行与推送逻辑

- 每 20 分钟轮询北京时间 06:00–12:40；当天数据生成后自动跳过后续轮询。
- 北京时间 21:00 执行一次最终验收。
- 生成成功后由 Runner 在服务器本地提交，并通过工作流的 `GITHUB_TOKEN` 推送到 `main`。
- 保留手动触发入口；不再使用 GitHub 托管的 `ubuntu-latest` 运行构建。

工作流仅允许原仓库 main 分支执行；构建仅授予 contents: write，验收仅授予 contents: read。此条件不是针对恶意 fork 工作流的安全边界。
