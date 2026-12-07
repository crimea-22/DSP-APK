# Deploying Deriv Smart Trader Pro as an installable PWA

Files (keep them in the SAME folder):
  index.html · sw.js · manifest.webmanifest · icons/*.png

1. Serve the folder over HTTPS (any static host: Netlify, Cloudflare Pages, GitHub Pages, your own nginx).
   `http://localhost` also works for testing:  python3 -m http.server 8765
   Opening index.html straight from disk still works as a normal page, but a browser will not install it or register
   the service worker from file://.
2. Host settings: send `Cache-Control: no-cache` for sw.js and index.html (so updates are picked up).
3. Open the site → the topbar shows "Install" (Chrome/Edge/Android). On iPhone: Share → Add to Home Screen.
4. When you publish a new version, change VERSION in sw.js. Users get a "New version ready — Refresh" bar; the page is never
   reloaded under a live trade without their confirmation.

## Running 24/7 without a browser (optional, needs your own server/VPS)
Browsers cannot guarantee background execution once a phone is locked or the app is closed. server/runner.py runs this exact
index.html in headless Chromium so the engine keeps trading:

  docker build -f server/Dockerfile -t dsp-runner .
  docker run -d --restart=always -p 8787:8787 \
     -e DERIV_TOKEN=pat_xxx -e DERIV_APP_ID=12345 -e SYMBOL=R_100 -e TRADE_TYPE=rf -e STAKE=1 -e DUR_UNIT=m -e DUR_VALUE=1 dsp-runner

  • demo account by default; add -e ALLOW_REAL=1 to let it trade a REAL account
  • health: GET :8787/health (200 = connected, fresh ticks, auto-trade ON) — point an uptime monitor at it
  • your token lives only in that container's environment — treat the server like a wallet
