#!/usr/bin/env python3
"""
HYPER FAST BOT - Sub-300ms Target
Maximum speed optimizations applied
"""

import os
import time
import json
import requests
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Any, Tuple
from dotenv import load_dotenv
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

load_dotenv()

# ============================================================================
# CONFIGURATION - HYPER SPEED
# ============================================================================

TARGET_CRYPTOS = ['sol', 'xrp', 'btc', 'eth']
MARKET_TIMEFRAMES = ['15m', '1h']

TRIGGER_PRICE = 0.988
POSITION_SIZE_USD = 5.0
MIN_SHARES = 5

# HYPER SPEED SETTINGS
SCAN_INTERVAL_MS = 50           # 50ms = 20 scans/second!
MAX_WORKERS = 48                # Maximum parallelism
MONITOR_WINDOW_MIN = 10.0
CUTOFF_SECONDS = 0.5            # 500ms before close
PRE_SIGN_WINDOW_MIN = 12.0
SIGN_REFRESH_SECONDS = 30       # Refresh more often

# APIs
GAMMA_API = "https://gamma-api.polymarket.com"
CLOB_API = "https://clob.polymarket.com"

# Credentials
PK = os.getenv("POLYMARKET_MAGIC_KEY") or os.getenv("POLYMARKET_PRIVATE_KEY")
PROXY = os.getenv("POLYMARKET_PROXY_ADDRESS") or os.getenv("POLYMARKET_FUNDER_ADDRESS") or os.getenv("POLYMARKET_WALLET_ADDRESS")
SIG_TYPE = int(os.getenv("POLYMARKET_SIGNATURE_TYPE", "0"))

# ============================================================================
# HYPER OPTIMIZED HTTP
# ============================================================================

# Create multiple sessions for parallel requests
SESSIONS = []
for _ in range(8):
    s = requests.Session()
    s.headers.update({
        'User-Agent': 'HyperBot/3.0', 
        'Accept': 'application/json', 
        'Connection': 'keep-alive'
    })
    a = requests.adapters.HTTPAdapter(pool_connections=100, pool_maxsize=100, max_retries=0)
    s.mount('https://', a)
    s.mount('http://', a)
    SESSIONS.append(s)

session_idx = 0
def get_session():
    global session_idx
    session_idx = (session_idx + 1) % len(SESSIONS)
    return SESSIONS[session_idx]

# ============================================================================
# FAST HELPERS - Minimal code paths
# ============================================================================

def ts() -> List[Tuple[str, int]]:
    now = datetime.now(timezone.utc)
    r = []
    for tf in MARKET_TIMEFRAMES:
        if tf == '15m':
            m = (now.minute // 15) * 15
            c = now.replace(minute=m, second=0, microsecond=0)
            n = c + timedelta(minutes=15)
        else:
            c = now.replace(minute=0, second=0, microsecond=0)
            n = c + timedelta(hours=1)
        r.append((tf, int(c.timestamp())))
        r.append((tf, int(n.timestamp())))
    return r

def fetch(slug: str) -> Optional[Dict]:
    try:
        return get_session().get(f"{GAMMA_API}/events/slug/{slug}", timeout=1).json()
    except:
        return None

def price(tid: str) -> Optional[float]:
    try:
        r = get_session().get(f"{CLOB_API}/midpoint?token_id={tid}", timeout=0.5)
        if r.status_code == 200:
            m = r.json().get('mid')
            return float(m) if m else None
    except:
        pass
    return None

def parse(e: Dict) -> Optional[Dict]:
    try:
        m = e.get('markets', [{}])[0]
        ids = m.get('clobTokenIds')
        if not ids: return None
        ids = json.loads(ids) if isinstance(ids, str) else ids
        if len(ids) < 2: return None
        ed = m.get('endDate') or e.get('endDate')
        mins = None
        if ed:
            try:
                mins = (datetime.fromisoformat(ed.replace('Z', '+00:00')) - datetime.now(timezone.utc)).total_seconds() / 60
            except: pass
        return {'mins': mins, 'up': ids[0], 'down': ids[1]}
    except:
        return None

# ============================================================================
# HYPER FAST BOT
# ============================================================================

class HyperBot:
    def __init__(self):
        print(f"\n{'='*50}")
        print(f"  HYPER FAST BOT - Sub-300ms Target")
        print(f"  Trigger: ${TRIGGER_PRICE} | {SCAN_INTERVAL_MS}ms scans")
        print(f"{'='*50}")
        
        self.ex = ThreadPoolExecutor(max_workers=MAX_WORKERS)
        self.signed: Dict[str, Dict] = {}
        self.done: set = set()
        self.stats = {'t': 0, 'x': 0, 'best_ms': 9999}
        
        self.clob = None
        self._init()
        
        # Pre-warm all connections
        print("[...] Warming connections...")
        self._warm_all()
        print(f"{'='*50}\n")

    def _warm_all(self):
        """Pre-warm all HTTP connections"""
        def warm(s):
            try:
                s.get(f"{CLOB_API}/time", timeout=2)
                s.get(f"{GAMMA_API}/markets?limit=1", timeout=2)
            except: pass
        
        futs = [self.ex.submit(warm, s) for s in SESSIONS]
        for f in futs:
            try: f.result(timeout=3)
            except: pass

    def _init(self):
        if not PK: 
            print("[X] No POLYMARKET_PRIVATE_KEY in .env")
            return
        try:
            from py_clob_client.client import ClobClient
            from py_clob_client.constants import POLYGON
            from py_clob_client.clob_types import OrderArgs, OrderType, PartialCreateOrderOptions
            
            if SIG_TYPE == 0:
                from eth_account import Account
                print(f"[OK] EOA: {Account.from_key(PK).address}")
                self.clob = ClobClient(host=CLOB_API, key=PK, chain_id=POLYGON, signature_type=0)
            else:
                print(f"[OK] Proxy: {PROXY}")
                self.clob = ClobClient(host=CLOB_API, key=PK, chain_id=POLYGON, signature_type=SIG_TYPE, funder=PROXY)
            
            print("[...] Deriving API credentials...")
            creds = self.clob.create_or_derive_api_creds()
            self.clob.set_api_creds(creds)
            print(f"[OK] API Key: {creds.api_key[:16]}...")
            
            self.OA, self.OT, self.OP = OrderArgs, OrderType, PartialCreateOrderOptions
            print("[OK] Ready")
        except Exception as e:
            print(f"[X] {e}")
            import traceback
            traceback.print_exc()

    def _sign(self, tid: str) -> Optional[Any]:
        if not self.clob: return None
        try:
            return self.clob.create_order(
                self.OA(token_id=tid, price=TRIGGER_PRICE, size=float(MIN_SHARES), side='BUY'),
                options=self.OP(tick_size="0.01", neg_risk=False)
            )
        except:
            return None

    def _post(self, s: Any) -> Tuple[bool, int, str]:
        if not self.clob or not s: return False, 0, "No order"
        try:
            t = time.perf_counter()  # High precision timer
            r = self.clob.post_order(s, self.OT.GTC)
            ms = int((time.perf_counter() - t) * 1000)
            if r and r.get('success'): return True, ms, ""
            return False, ms, str(r.get('errorMsg') or r.get('error') or r)[:50]
        except Exception as e:
            return False, 0, str(e)[:50]

    def _scan(self):
        now = time.time()
        
        # Get all slugs
        slugs = [(c, f"{c}-updown-{tf}-{t}") for c in TARGET_CRYPTOS for tf, t in ts()]
        slugs = [(c, s) for c, s in slugs if s not in self.done]
        
        if not slugs: return
        
        # Parallel fetch all markets
        data = {}
        futs = {self.ex.submit(fetch, s): (c, s) for c, s in slugs}
        done_futs = []
        try:
            done_futs = list(as_completed(futs, timeout=1.5))
        except: pass
        
        for f in done_futs:
            c, s = futs[f]
            try:
                e = f.result()
                if e:
                    d = parse(e)
                    if d: d['c'] = c; data[s] = d
            except: pass
        
        # Filter active markets
        active = {}
        for s, d in data.items():
            m = d.get('mins')
            if m is None or m < 0: self.done.add(s); continue
            if m * 60 < CUTOFF_SECONDS: self.done.add(s); continue
            if m <= MONITOR_WINDOW_MIN: active[s] = d
        
        # Sign new/expired orders
        to_sign = []
        for s, d in active.items():
            ex = self.signed.get(s)
            if ex and now - ex.get('t', 0) < SIGN_REFRESH_SECONDS: continue
            to_sign.append((s, d))
        
        if to_sign:
            # Sign UP and DOWN in parallel
            all_sign = []
            for s, d in to_sign:
                all_sign.append((s, d, 'up', d['up']))
                all_sign.append((s, d, 'down', d['down']))
            
            sign_futs = {self.ex.submit(self._sign, tid): (s, d, side) for s, d, side, tid in all_sign}
            results = {}
            try:
                for f in as_completed(sign_futs, timeout=3):
                    s, d, side = sign_futs[f]
                    try:
                        r = f.result()
                        if s not in results: results[s] = {'d': d}
                        results[s][side] = r
                    except: pass
            except: pass
            
            for s, r in results.items():
                d = r['d']
                self.signed[s] = {
                    'up': r.get('up'), 'down': r.get('down'),
                    'ut': d['up'], 'dt': d['down'], 'c': d['c'], 't': now
                }
        
        # Check prices - PARALLEL
        toks = []
        for s, i in self.signed.items():
            if s in self.done: continue
            if i.get('up'): toks.append((s, 'up', i['ut']))
            if i.get('down'): toks.append((s, 'down', i['dt']))
        
        if not toks: return
        
        prices = {}
        pfuts = {self.ex.submit(price, t): (s, side) for s, side, t in toks}
        try:
            for f in as_completed(pfuts, timeout=0.8):
                s, side = pfuts[f]
                try:
                    p = f.result()
                    if p: prices[f"{s}_{side}"] = p
                except: pass
        except: pass
        
        # Check triggers
        for s, i in list(self.signed.items()):
            if s in self.done: continue
            c = i['c']
            
            up = prices.get(f"{s}_up")
            if up and up >= TRIGGER_PRICE and i.get('up'):
                self._trigger(s, 'up', up, i, c)
                continue
            
            dn = prices.get(f"{s}_down")
            if dn and dn >= TRIGGER_PRICE and i.get('down'):
                self._trigger(s, 'down', dn, i, c)

    def _trigger(self, s: str, side: str, p: float, i: Dict, c: str):
        t_start = time.perf_counter()
        print(f"\n[TRIGGER] {c.upper()} {side.upper()} @ ${p:.3f}")
        self.stats['t'] += 1
        
        # Try pre-signed order first
        ok, ms, err = self._post(i.get(side))
        
        if ok:
            total_ms = int((time.perf_counter() - t_start) * 1000)
            print(f"[FILLED] {ms}ms (total: {total_ms}ms)")
            self.stats['x'] += 1
            if ms < self.stats['best_ms']:
                self.stats['best_ms'] = ms
                print(f"[NEW BEST] {ms}ms!")
        else:
            print(f"[RETRY] {err}")
            # Fresh sign and post
            tid = i.get('ut' if side == 'up' else 'dt')
            if tid:
                ns = self._sign(tid)
                if ns:
                    ok2, ms2, err2 = self._post(ns)
                    if ok2:
                        total_ms = int((time.perf_counter() - t_start) * 1000)
                        print(f"[FILLED] Retry {ms2}ms (total: {total_ms}ms)")
                        self.stats['x'] += 1
                    else:
                        print(f"[FAIL] {err2}")
        
        self.done.add(s)

    def run(self):
        print(f"[RUN] 20 scans/sec | Ctrl+C stop\n")
        last = time.time()
        scans = 0
        
        try:
            while True:
                self._scan()
                scans += 1
                
                # Status every 60s
                if time.time() - last > 60:
                    best = self.stats['best_ms'] if self.stats['best_ms'] < 9999 else '-'
                    print(f"[{datetime.now().strftime('%H:%M:%S')}] Scans:{scans} Active:{len(self.signed)-len(self.done)} T:{self.stats['t']} X:{self.stats['x']} Best:{best}ms")
                    last = time.time()
                
                time.sleep(SCAN_INTERVAL_MS / 1000.0)
        except KeyboardInterrupt:
            print(f"\n[STOP] Triggers:{self.stats['t']} Filled:{self.stats['x']} Best:{self.stats['best_ms']}ms")
            self.ex.shutdown(wait=False)

if __name__ == "__main__":
    HyperBot().run()
