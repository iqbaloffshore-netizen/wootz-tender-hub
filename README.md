# Wootz Solutions — Steel, EPCM, Railway/Aviation & Fire Tender Hub

Daily automated public tender awards & order-win tracker powered by **GitHub Actions + GitHub Pages** (free tier, zero passwords/secrets required).

## Repository Files
- `index.html` — Single-file interactive web app (auto-loads `./data.json` on visit)
- `data.json` — Auto-updated daily database (committed by GitHub Actions)
- `.nojekyll` — Disables Jekyll so GitHub Pages serves static files directly
- `scripts/fetch_tenders.py` — Pure Python 3 RSS sweep (NWR, MahaRail, all 11 Railway/Aviation authorities, 8 PMC/EPCM consultants, 5 EPC/Steel buyers, 12 Fire & VESDA brands, Dangote/Africa, Middle East/Gulf; excludes scrap & Telegram)
- `.github/workflows/daily_tenders.yml` — Daily schedule at **02:30 UTC (08:00 AM IST)** + manual Run workflow button (`actions/checkout@v7` & `actions/setup-python@v7`)

## Quick Setup
1. Create a **Public** GitHub repo named `wootz-tender-hub`.
2. Upload/extract these files preserving the folders (`scripts/` and `.github/workflows/`).
3. Go to **Actions → Daily Tender Awards Updater → Run workflow** (set `lookback_days` to `7` for the first run, then it runs daily with `3`).
4. Go to **Settings → Pages → Source: Deploy from a branch → main / (root) → Save**.
5. In Google Sites: **Insert → Embed → By URL** → `https://YOUR-USERNAME.github.io/wootz-tender-hub/`.

## Reality Checks
- Automated RSS fetching covers **public news/order-win reports** only. Login/CAPTCHA portals (`GeM`, `CPPP`, `IREPS`, `MahaTenders`) and private unpublished POs should be added via **Add Custom Award / CSV Import**.
- Never commit portal passwords or API keys into a public GitHub repository.
