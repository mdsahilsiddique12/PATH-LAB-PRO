# Path Lab Pro — GitHub + Netlify + Python Backend Deployment

## Why two parts?
Netlify hosts static websites (HTML/CSS/JS) and cannot run Python servers (`web_server.py`), `python-docx`, or LibreOffice directly.
This folder contains **everything** needed in one clean GitHub repository (~18 MB total, with no bloated `.exe` builds):
- `netlify_site/` + `netlify.toml` -> Frontend hosted on **Netlify**
- `web_server.py`, `Dockerfile`, `render.yaml`, `requirements_web.txt`, `app/`, `templates/`, `coloured/` -> Python backend hosted on **Render** (Docker)

---

## Step 1: Upload This Folder to GitHub
1. Create a new GitHub repository (e.g., `pathlabpro-web`).
2. Upload **all contents inside `PathLabPro_Web_GitHub/`** to that repository (either via GitHub web upload or `git init && git add . && git commit -m "Path Lab Pro Web" && git push`).

---

## Step 2: Deploy the Python Backend on Render (Free Docker Tier)
1. Go to **Render** -> **New +** -> **Web Service** -> connect your GitHub repo.
2. Render automatically detects `Dockerfile` / `render.yaml`.
3. Under **Environment Variables**, add your Google Drive credentials (so reports auto-sync to your PC):
   - `PLP_WEB_MODE` = `1`
   - `GOOGLE_DRIVE_CREDENTIALS_JSON` = contents of your `credentials/credentials.json`
   - `GOOGLE_DRIVE_TOKEN_JSON` = contents of your desktop `tokens/token.json` (after connecting Drive once on desktop)
4. Deploy and copy your live Render URL (e.g. `https://pathlabpro-web.onrender.com`).

---

## Step 3: Host on Netlify
1. Replace `https://YOUR-RENDER-BACKEND.onrender.com` in `netlify.toml` and `netlify_site/_redirects` with your Render URL from Step 2 (push the change to GitHub).
2. Go to **Netlify** -> **Add new site** -> **Import an existing project** -> select your GitHub repo.
3. Netlify reads `netlify.toml` (`publish = "netlify_site"`) and deploys automatically.
4. Open your `https://<your-site>.netlify.app` URL on any phone or Chrome browser!
