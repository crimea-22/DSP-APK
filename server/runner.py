#!/usr/bin/env python3
"""
DSP 24/7 runner — runs the SAME index.html engine (Lloyds AI, classic engine, risk limits, supervisor) in headless Chromium on a
server, so auto-trading keeps going when your phone is locked / your browser is closed. No logic is re-implemented: what you test
in the browser is exactly what runs here.

  DERIV_TOKEN=pat_xxx DERIV_APP_ID=12345 python3 runner.py            # demo account (default)
  ALLOW_REAL=1 ...                                                    # required to trade a REAL account
Config (env): APP_DIR (folder with index.html), SYMBOL (R_100), TRADE_TYPE (rf|hl), STAKE (1), DUR_UNIT (m), DUR_VALUE (1),
              HEALTH_PORT (8787), STALL_SECONDS (90), HEADLESS (1)
Health:  GET http://host:8787/health  → 200 {"ok":true,...} while connected, ticking and auto-trade is ON; 503 otherwise.
"""
import asyncio, http.server, json, os, sys, threading, time, functools
from playwright.async_api import async_playwright

def env(k, d=None): v = os.environ.get(k); return v if v not in (None, '') else d

async def run(cfg, prepare=None, stop=None, log=print):
    state = {'ok': False, 'since': time.time(), 'restarts': 0, 'last': {}}
    # ---- local static server for the app (service worker needs http) ----
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=cfg['app_dir'])
    handler.log_message = lambda *a, **k: None
    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), handler); threading.Thread(target=srv.serve_forever, daemon=True).start()
    app_url = f'http://127.0.0.1:{srv.server_address[1]}/index.html'
    # ---- health endpoint ----
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({**state['last'], 'ok': state['ok'], 'restarts': state['restarts'], 'uptime_s': int(time.time() - state['since'])}).encode()
            self.send_response(200 if state['ok'] else 503); self.send_header('Content-Type', 'application/json'); self.end_headers(); self.wfile.write(body)
        def log_message(self, *a): pass
    if cfg.get('health_port'):
        hs = http.server.ThreadingHTTPServer(('0.0.0.0', cfg['health_port']), H); threading.Thread(target=hs.serve_forever, daemon=True).start()

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=cfg.get('headless', True), args=['--no-sandbox', '--disable-dev-shm-usage', '--disable-background-timer-throttling', '--disable-renderer-backgrounding', '--disable-backgrounding-occluded-windows'], executable_path=cfg.get('chrome'))
        ctx = await browser.new_context(viewport={'width': 1280, 'height': 800})
        async def boot():
            pg = await ctx.new_page()
            if prepare: await prepare(pg)
            await pg.expose_function('__atEvent', lambda e: log(json.dumps({'event': e})))
            await pg.add_init_script(f"""try{{localStorage.setItem('dsp-app-id',{json.dumps(cfg['app_id'])});localStorage.setItem('dsp-pat',{json.dumps(cfg['token'])});
              localStorage.setItem('ll_demoOnly',{json.dumps('0' if cfg['allow_real'] else '1')});}}catch(e){{}}""")
            await pg.goto(app_url)
            await pg.wait_for_function("()=>{const b=document.getElementById('balVal');return b&&/\\d/.test(b.textContent)&&window.__appInited}", timeout=60000)
            await pg.wait_for_timeout(2500)
            real = await pg.evaluate("!llIsDemo()")
            if real and not cfg['allow_real']:
                raise SystemExit('Refusing to trade a REAL account without ALLOW_REAL=1')
            await pg.evaluate("""(c)=>{
              const m=document.querySelector('.mkt-item[data-symbol="'+c.symbol+'"]'); if(m) m.click();
              const b=document.querySelector('.tt-btn[data-type="'+c.tt+'"]'); if(b) b.click();
              $id('stakeInput').value=c.stake; $id('durType').value=c.du; $id('durVal').value=c.dv;
              $id('durType').dispatchEvent(new Event('change')); $id('durVal').dispatchEvent(new Event('change'));
              if(!autoTradeEnabled) toggleAutoTrader(); }""", {'symbol': cfg['symbol'], 'tt': cfg['trade_type'], 'stake': cfg['stake'], 'du': cfg['dur_unit'], 'dv': cfg['dur_value']})
            log(json.dumps({'runner': 'started', 'account': 'REAL' if real else 'demo', 'symbol': cfg['symbol'], 'type': cfg['trade_type']}))
            return pg
        pg = await boot()
        last_ok = time.time()
        while not (stop and stop()):
            await asyncio.sleep(5)
            try:
                s = await pg.evaluate("""()=>({conn:Conn.isOpen(),mode:Conn.mode(),on:autoTradeEnabled,age:priceHistory.length?Conn.serverNow()/1000-priceHistory[priceHistory.length-1].time:999,
                    open:Object.keys(openContracts).length,why:AT.S.why,S:AT.S.accepted+'/'+AT.S.fired,bal:balance})""")
                state['last'] = s
                healthy = s['conn'] and s['mode'] == 'auth' and s['age'] < 30
                if healthy: last_ok = time.time()
                if healthy and not s['on'] and 'risk' not in (s['why'] or '') and 'paused' not in (s['why'] or ''):
                    pass                      # switched off by a risk rule / failure breaker on purpose → do NOT force it back on
                state['ok'] = healthy and s['on']
                if time.time() - last_ok > cfg['stall']: raise RuntimeError('no healthy feed for %ds' % cfg['stall'])
            except Exception as e:
                log(json.dumps({'runner': 'restart', 'why': str(e)[:200]})); state['ok'] = False; state['restarts'] += 1
                try: await pg.close()
                except Exception: pass
                pg = await boot(); last_ok = time.time()      # persisted state (risk counters, resume) is restored by the app itself
        await browser.close()
    srv.shutdown()

def main():
    cfg = dict(token=env('DERIV_TOKEN'), app_id=env('DERIV_APP_ID'), allow_real=env('ALLOW_REAL') == '1', symbol=env('SYMBOL', 'R_100'),
               trade_type=env('TRADE_TYPE', 'rf'), stake=env('STAKE', '1'), dur_unit=env('DUR_UNIT', 'm'), dur_value=env('DUR_VALUE', '1'),
               app_dir=env('APP_DIR', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')), health_port=int(env('HEALTH_PORT', '8787')),
               stall=int(env('STALL_SECONDS', '90')), headless=env('HEADLESS', '1') == '1', chrome=env('CHROME_PATH'))
    if not cfg['token'] or not cfg['app_id']: sys.exit('Set DERIV_TOKEN and DERIV_APP_ID')
    asyncio.run(run(cfg))
if __name__ == '__main__': main()
