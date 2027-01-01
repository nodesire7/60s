<div align="center">

<img src=".github/icons/banner-en.svg" width="100%" alt="60s Daily News">

**Daily headlines · Chinese audio · Shareable cards · RSS**


[![60s Pipeline](https://github.com/nodesire7/60s/actions/workflows/60s.yml/badge.svg?branch=main)](https://github.com/nodesire7/60s/actions/workflows/60s.yml)
[![GitHub Pages](https://img.shields.io/badge/GitHub%20Pages-Website-2088FF?logo=github&logoColor=white)](https://nodesire7.github.io/60s/)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

[简体中文](README.md) · [English](README.en.md)

</div>

<p align="center">
<a href="https://60s.gbtgame.me/"><img src=".github/icons/nav-en-read.svg" width="31%" alt="Read"></a>
<a href="https://60s.gbtgame.me/60s.mp3"><img src=".github/icons/nav-en-audio.svg" width="31%" alt="Listen"></a>
<a href="https://60s.gbtgame.me/60s.webp"><img src=".github/icons/nav-en-image.svg" width="31%" alt="Share card"></a>
</p>
<p align="center">
<a href="https://60s.gbtgame.me/zhihu_daily_news.xml"><img src=".github/icons/nav-en-rss.svg" width="31%" alt="RSS"></a>
<a href="https://github.com/nodesire7/60s/actions"><img src=".github/icons/nav-en-actions.svg" width="31%" alt="Actions"></a>
<a href="https://nodesire7.github.io/60s/"><img src=".github/icons/nav-en-pages.svg" width="31%" alt="GitHub Pages"></a>
</p>

<p align="center"><a href="#features">Features</a> · <a href="#pipeline">Pipeline</a> · <a href="#data-sources">Data sources</a> · <a href="#repository-layout">Repository layout</a> · <a href="#local-usage">Local usage</a> · <a href="#self-hosted-runner-and-deployment">Deployment</a> · <a href="#performance-and-maintenance">Maintenance</a> · <a href="#license">License</a></p>

---

## Overview

A daily news aggregation and publishing pipeline. News currently comes from public upstream APIs; this project retrieves and formats it, generates Chinese speech and WebP cards, and publishes static files. It does not independently report or fact-check news.

<details>
<summary>Preview today's share card</summary>

<p align="center"><a href="https://60s.gbtgame.me/60s.webp"><img src="60s.webp" width="325" alt="Daily news card"></a></p>

</details>

## Features

- Daily headlines, quote, date and theme colors.
- Chinese TTS using edge-tts with VITS fallback.
- Selenium headless browser renders a 650px-wide WebP card.
- Synchronized HTML, RSS, audio and image publishing.
- Date and SHA256 manifest validation.
- GitHub Pages deployment, targeted Cloudflare cache purge and public verification.
- Persistent Python, pip, Chrome and ChromeDriver caches on a self-hosted Docker runner.

## Pipeline

Single workflow: [60s.yml](.github/workflows/60s.yml).

```mermaid
flowchart TD
    A[Build: date check / generation / commit] --> B[Deploy: version check / package / Pages]
    B --> C[Verify: Cloudflare / SHA256]
```

All three jobs share one concurrency group. The build commit SHA is passed downstream. Pages write and OIDC permissions are limited to the deployment job; the build job commits using GITHUB_TOKEN. Matching public releases need not be deployed again.

### Schedule (Beijing time)

| Time | Operation |
|---|---|
| 04:00–12:00, hourly | Check today's data; build and publish if needed |
| 21:00 | Watchdog: maintenance, date and public integrity checks |
| Push to main | Check and publish as needed |

Server cron uses Beijing time to dispatch GitHub Actions on the self-hosted runner. Missing daily upstream data waits for the next poll; generation errors fail the job. Watchdog rejects stale data.

### Manual modes

Open [60s Pipeline](https://github.com/nodesire7/60s/actions/workflows/60s.yml), select Run workflow, main and a mode.

| Mode | Purpose |
|---|---|
| auto | Check, build and publish as needed |
| force | Regenerate today's data and deploy as needed |
| deploy | Redeploy committed artifacts |
| purge | Purge specified Cloudflare URLs and verify |
| verify | Public integrity checks only |
| watchdog | Date check, maintenance and verification |
| maintenance | Local cache maintenance and size reporting |

## Data sources

Upstream: [vikiboss/60s](https://github.com/vikiboss/60s) and its [documented static news service](https://github.com/vikiboss/60s-static-host). Production requests the Beijing-date JSON:

1. `https://60s-static.viki.moe/60s/YYYY-MM-DD.json`
2. `https://cdn.jsdelivr.net/gh/vikiboss/60s-static-host@main/static/60s/YYYY-MM-DD.json` (transport/5xx failover only)

The static origin and CDN share request limits and 429 cooldown. No mirror fan-out on 403, 404, stale or incomplete data. Production no longer depends on the limited dynamic test API or the automatic Zhihu scraper. Validate today's date, 15 nonduplicate headlines and daily tip before generating; preserve the last valid publication otherwise. A missing edition after noon fails visibly; the existing 21:00 watchdog remains. Verify the first successful deployment immediately.

Exit codes: 0 success, 3 today's data unavailable (retry later), 1 failure.

## Repository layout

| File | Purpose |
|---|---|
| sixty_seconds_daily.py | API, RSS, HTML, TTS and WebP pipeline |
| rss_to_tts.py | RSS to speech |
| generate_webp.py | Browser screenshot |
| verify_release.py | Local manifest and public SHA256 verification |
| .github/workflows/60s.yml | Single automation workflow |
| requirements.txt | Python dependencies |
| 60s.html / index.html | Generated pages |
| 60s.mp3 / 60s.webp | Audio and share card |
| zhihu_daily_news.xml | RSS |
| data-date.txt | Data date |
| build-manifest.json | Date and hashes of five core artifacts |
| css/, favicon.svg, CNAME, ads.txt | Static assets |

## Local usage

Python 3.12 is recommended. Install Chrome/Chromium and a matching ChromeDriver.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python sixty_seconds_daily.py
```

Windows PowerShell: `.\.venv\Scripts\Activate.ps1`. CMD: `.venv\Scripts\activate.bat`. CI sets CHROME_PATH and CHROMEDRIVER_PATH.

```bash
python rss_to_tts.py --output 60s
python generate_webp.py
python verify_release.py --attempts 3
python verify_release.py --today --attempts 3
```

Verification requires a valid workflow-generated manifest. Running individual generators may invalidate an existing manifest.

After deployment, the workflow checks that new MP3/WebP bytes are available through fresh cache keys before the existing targeted purge. Final acceptance always verifies all seven canonical public URLs. If only media fail while the other files match, subsequent automatic runs do not rebuild or redeploy; only the failed media URLs are purged after a fresh read proves the right bytes are available and canonical reads remain incorrect. Mismatch logs include expected/observed SHA256, byte count, status, and allowlisted cache headers. Retries are bounded and unresolved mismatches still fail.

## Self-hosted runner and deployment

Production uses an Ubuntu Linux x64 Docker runner with all labels: self-hosted, linux, x64, 60s-docker.

- Register a dedicated runner using Settings → Actions → Runners.
- Preinstall browser system dependencies, Git, curl and Python in the container. The workflow does not run sudo or apt.
- Use a non-root account, no Docker socket or privileged mode, and persistent work and tool-cache volumes.
- Tool cache: /opt/hostedtoolcache (60s-venv, 60s-pip, setup-chrome).
- Settings → Pages → Source: GitHub Actions; custom domain: 60s.gbtgame.me.
- Allow network access to upstream APIs, TTS, GitHub, browser downloads and Cloudflare.

Never commit registration tokens or secrets. Do not execute untrusted PR code on the public repository's self-hosted runner.

### Cloudflare

| Secret | Purpose |
|---|---|
| CLOUDFLARE_API_TOKEN | Cache Purge permission limited to the target zone |
| CLOUDFLARE_ZONE_ID | Zone ID for gbtgame.me |

Successful deployments purge specific site URLs. Required purge jobs fail if secrets are missing. Disable Rocket Loader and other HTML rewriting features for the site. Verification uses SHA256 and a changing nonce, concurrent requests and up to three attempts to compare seven files byte-for-byte. This does not prove that every ordinary URL cache key is fresh.

## Performance and maintenance

The [2026-11-30 full deployment test](https://github.com/nodesire7/60s/actions/runs/46353235446) took 84 seconds end-to-end, including 8.632 seconds for the generation script. Python, Chrome and ChromeDriver caches hit; all seven public checks passed. Timing varies with network and upstream availability.

Python environments older than 30 days are maintained; historical numeric Chrome versions are currently scanned only, with stable caches preserved. The updated maintenance/watchdog steps still require live testing. Official deploy-pages v5.0.1 emits DEP0040; the warning is not suppressed.

## License

Code: [MIT](LICENSE). Upstream news and third-party content remain subject to their respective rights and licenses.
