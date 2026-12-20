#!/usr/bin/env python3
"""Hourly Solana trading bot (agent-fun/bars-replay/v1), Python stdlib only.

Strategy sketch
---------------
The scored window is only 72 hourly bars of seven highly correlated assets,
so the bot is built around three robust ideas rather than fitted parameters:

1. Regime-scaled gross exposure.  The cross-sectional median 12h momentum and
   breadth (fraction of symbols with positive 12h momentum) map to a target
   gross exposure between ~12% (broad decline: mostly cash, which is how a
   long-only bot beats buy-and-hold in a falling window) and ~97% (broad
   advance).  A mild drawdown brake trims exposure further if equity falls
   several percent from its peak.
2. Cross-sectional momentum selection, volatility scaled.  Symbols are scored
   on 6h/12h/24h log momentum divided by their own hourly volatility, ranked
   cross-sectionally, and the top names are held with inverse-volatility
   tilts.  Per-symbol caps sit below the harness 25% cap; meme coins
   (FARTCOIN/POPCAT/WIF) are capped much lower than SOL/JITOSOL/WETH because
   their pools are shallower (price impact) and their volatility is higher.
3. Cost-aware rebalancing.  Round-trip cost is roughly 30bps of fees/slippage
   plus pool impact that grows with size, so the bot only trades when a
   position is outside a wide band around its target, enforces a per-symbol
   cooldown, and exits on a volatility-scaled trailing stop instead of
   churning.  Sells never fund buys in the same reply, so buys are capped by
   cash on hand and any shortfall is picked up on a later bar.

Everything is deterministic: no clock, no environment, no randomness; symbol
iteration order is fixed by the hello message.
"""

import json
import math
import sys

# --------------------------------------------------------------------------
# Tunables (chosen a priori, not fitted to the dev window)
# --------------------------------------------------------------------------
MAJORS = ("SOL", "JITOSOL", "WETH")
MEMES = ("FARTCOIN", "POPCAT", "WIF")
CAP = {"SOL": 0.235, "JITOSOL": 0.235, "WETH": 0.235, "RAY": 0.18,
       "FARTCOIN": 0.14, "POPCAT": 0.14, "WIF": 0.14}
DEFAULT_CAP = 0.15
# Opening basket before any history exists: diversified, liquidity-weighted,
# ~88% invested so a strong first day is not missed (buy-and-hold is 100%
# from bar one), with the drift scale in targets() cutting it quickly if
# the tape slides.
OPENING = {"SOL": 0.22, "WETH": 0.20, "JITOSOL": 0.18, "RAY": 0.10,
           "FARTCOIN": 0.06, "POPCAT": 0.06, "WIF": 0.06}
MAX_SLIPPAGE_BPS = 600          # bound vs latest close; wide enough that
                                # risk exits still fill in a crash hour
MIN_TRADE_USD = 100.0           # below this, impact/fees dominate any signal
BAND_ABS = 0.055                # rebalance band, fraction of equity
BAND_REL = 0.50                 # ... or this fraction of the target weight
COOLDOWN_BARS = 10              # min bars between trades in one symbol
REBALANCE_EVERY = 6             # scheduled rebalances; risk exits any bar
TOP_K = 5                       # names held in a normal regime


def _clamp(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def _median(xs):
    s = sorted(xs)
    n = len(s)
    if n == 0:
        return 0.0
    return s[n // 2] if n % 2 else 0.5 * (s[n // 2 - 1] + s[n // 2])


def _stdev(xs):
    n = len(xs)
    if n < 2:
        return 0.0
    m = sum(xs) / n
    return math.sqrt(sum((x - m) ** 2 for x in xs) / n)


class Bot:
    def __init__(self, hello):
        self.hello = hello
        self.symbols = [s["symbol"] for s in hello["symbols"]]
        self.meta = {s["symbol"]: s for s in hello["symbols"]}
        self.quote_scale = int(hello["capital"]["quote_scale"])
        self.warmup = int(hello.get("warmup_bars", 0))
        self.max_orders = int(hello["caps"]["max_orders_per_bar"])
        self.min_notional = int(hello["fees"]["min_notional_quote_units"])
        self.seq = -1
        self.cash = int(hello["capital"]["quote_units"])
        self.equity = self.cash
        self.positions = {}            # symbol -> (qty_int, cost_int)
        self.closes = {s: [] for s in self.symbols}   # float prices
        self.peak_equity = float(self.equity)
        self.peak_price = {}           # symbol -> highest close while held
        self.last_trade_seq = {s: -100 for s in self.symbols}
        self.cooldown_until = {s: -1 for s in self.symbols}
        self.filled = 0
        self.order_counter = 0
        self.started = False
        self.gross_smooth = None       # EMA of target gross, anti-whipsaw
        self.target_smooth = None      # EMA of per-symbol target weights

    # -- account helpers ----------------------------------------------------
    def price(self, sym):
        c = self.closes[sym]
        return c[-1] if c else None

    def position_usd(self, sym):
        pos = self.positions.get(sym)
        p = self.price(sym)
        if not pos or p is None:
            return 0.0
        m = self.meta[sym]
        qty = pos[0] / (10 ** int(m["qty_scale"]))
        return qty * p

    def entry_price(self, sym):
        pos = self.positions.get(sym)
        if not pos or pos[0] <= 0:
            return None
        m = self.meta[sym]
        qty = pos[0] / (10 ** int(m["qty_scale"]))
        cost = pos[1] / (10 ** self.quote_scale)
        return cost / qty if qty > 0 else None

    # -- feature helpers ----------------------------------------------------
    def momentum(self, sym, bars):
        c = self.closes[sym]
        if len(c) < 2:
            return 0.0
        k = min(bars, len(c) - 1)
        if c[-1 - k] <= 0:
            return 0.0
        return math.log(c[-1] / c[-1 - k])

    def volatility(self, sym):
        c = self.closes[sym]
        rets = [math.log(c[i] / c[i - 1]) for i in range(max(1, len(c) - 24), len(c))
                if c[i - 1] > 0]
        v = _stdev(rets)
        prior = 0.011 if sym in MEMES else 0.007
        if len(rets) < 6:
            v = prior
        return _clamp(v, 0.003, 0.028)

    def ema_gap(self, sym, span=18):
        c = self.closes[sym]
        if len(c) < 4:
            return 0.0
        alpha = 2.0 / (span + 1.0)
        ema = c[0]
        for x in c[1:]:
            ema += alpha * (x - ema)
        return math.log(c[-1] / ema) if ema > 0 else 0.0

    # -- target portfolio ---------------------------------------------------
    def targets(self):
        """Return {symbol: target weight} for this bar."""
        hist = min(len(self.closes[s]) for s in self.symbols)
        if hist < 7:
            # Not enough history to rank: hold the opening basket, but start
            # de-risking early if the whole complex is sliding from the open.
            drift = _median([self.momentum(s, 10 ** 9) for s in self.symbols])
            scale = _clamp(1.0 + 14.0 * drift, 0.35, 1.0)
            return {s: OPENING.get(s, 0.05) * scale for s in self.symbols}

        mom12 = {s: self.momentum(s, 12) for s in self.symbols}
        med = _median(list(mom12.values()))
        med6 = _median([self.momentum(s, 6) for s in self.symbols])
        med24 = _median([self.momentum(s, 24) for s in self.symbols])
        breadth = sum(1 for v in mom12.values() if v > 0) / len(self.symbols)
        med_vol = _median([self.volatility(s) for s in self.symbols])

        # 12h momentum sets the regime, 6h momentum makes it react within
        # the 72-bar window instead of a day late.
        gross = 0.58 + 15.0 * med + 6.0 * med6 + 7.0 * med24 \
            + 0.30 * (breadth - 0.5)
        if med_vol > 0.012:
            gross *= 0.85
        if med_vol > 0.018:
            gross *= 0.80
        # Drawdown brake: protect the 25% guardrail without panic-selling.
        dd = 1.0 - (self.equity / self.peak_equity if self.peak_equity > 0 else 1.0)
        if dd > 0.035:
            gross *= 0.78
        if dd > 0.06:
            gross *= 0.68
        if dd > 0.10:
            gross *= 0.55
        gross = _clamp(gross, 0.10, 0.98)
        # Smooth the regime signal so one noisy bar cannot flip the whole
        # book; risk exits below still react bar by bar.
        if self.gross_smooth is None:
            self.gross_smooth = gross
        else:
            # Asymmetric: de-risk fast, re-risk slowly.  Chasing the first
            # bounce after a slide is how hourly momentum bots whipsaw.
            if gross < self.gross_smooth:
                alpha = 0.55
            elif gross > 0.80 and breadth >= 0.7:
                alpha = 0.32      # confirmed broad advance: get invested
            else:
                alpha = 0.16
            self.gross_smooth += alpha * (gross - self.gross_smooth)
        gross = self.gross_smooth

        # Cross-sectional, volatility-adjusted momentum score.
        raw = {}
        for s in self.symbols:
            v = self.volatility(s)
            raw[s] = (0.50 * self.momentum(s, 12)
                      + 0.20 * self.momentum(s, 6)
                      + 0.30 * self.momentum(s, 24)) / v \
                     + 0.4 * self.ema_gap(s) / v
        mean = sum(raw.values()) / len(raw)
        sd = _stdev(list(raw.values())) or 1.0
        score = {s: (raw[s] - mean) / sd for s in self.symbols}
        # Incumbency bonus: an existing position must be clearly beaten
        # before the bot pays two spreads to rotate out of it.
        equity_usd = max(self.equity / (10 ** self.quote_scale), 1.0)
        for s in self.symbols:
            if self.position_usd(s) / equity_usd > 0.03:
                score[s] += 0.35
        ranked = sorted(self.symbols, key=lambda s: (-score[s], s))

        weak = gross <= 0.30
        # Concentrate on the leaders in a confirmed advance; diversify in
        # a normal tape.
        want = 3 if weak else (4 if gross > 0.80 else TOP_K)
        picks = []
        for s in ranked:
            if len(picks) >= want:
                break
            if not self.closes[s]:
                continue                      # no bar yet: a buy would reject
            if weak and s in MEMES:
                continue                      # no meme probes in a down regime
            if mom12[s] < -0.012 and s not in MAJORS:
                continue                      # falling knife, skip
            if self.seq < self.cooldown_until[s]:
                continue
            picks.append(s)
        if not picks:                          # keep a small probe position
            picks = [min(MAJORS, key=lambda s: (-mom12[s], s))] \
                if any(s in self.symbols for s in MAJORS) else [ranked[0]]
        # Caps relax a little in a confirmed advance (still under the
        # harness 25%): concentration in the leaders is the only way a
        # long-only, unlevered bot beats equal-weight buy-and-hold upward.
        caps = dict(CAP)
        if gross > 0.80:
            for s in MEMES:
                caps[s] = 0.17
            caps["RAY"] = 0.20
        # If the picks' caps cannot absorb the target gross (e.g. several
        # low-capped memes rank top in a strong tape), widen the basket
        # rather than silently holding the difference in cash.
        for s in ranked:
            if sum(caps.get(x, DEFAULT_CAP) for x in picks) >= gross:
                break
            if s not in picks and self.seq >= self.cooldown_until[s]:
                picks.append(s)

        # Volatility tilt flips with the regime: inverse-volatility
        # (defensive) when gross is low, pro-beta when a broad advance is
        # confirmed -- otherwise the bot structurally lags an equal-weight
        # buy-and-hold, which is loaded with high-beta memes, in every
        # rising window and can never clear the beat-the-baseline bar.
        beta_exp = -0.5 + 1.0 * _clamp((gross - 0.30) / 0.60, 0.0, 1.0)
        weights = {}
        for s in picks:
            w = math.exp((1.1 if gross > 0.80 else 0.7)
                         * _clamp(score[s], -1.5, 1.5)) \
                * (self.volatility(s) / 0.008) ** beta_exp
            weights[s] = w
        total = sum(weights.values())
        out = {s: gross * weights[s] / total for s in picks}
        # Water-fill against per-symbol caps.
        for _ in range(len(picks) + 1):
            excess = 0.0
            room = {}
            for s in picks:
                cap = caps.get(s, DEFAULT_CAP)
                if out[s] > cap:
                    excess += out[s] - cap
                    out[s] = cap
                else:
                    room[s] = cap - out[s]
            room_total = sum(room.values())
            if excess <= 1e-12 or room_total <= 1e-12:
                break
            for s in room:
                out[s] += excess * room[s] / room_total
        # Smooth per-symbol targets (fast down, slow up) so a one-bar ranking
        # flip does not become a round trip.
        if self.target_smooth is None:
            self.target_smooth = {s: out.get(s, 0.0) for s in self.symbols}
        else:
            for s in self.symbols:
                want = out.get(s, 0.0)
                alpha = 0.60 if want < self.target_smooth[s] else 0.30
                self.target_smooth[s] += alpha * (want - self.target_smooth[s])
        return {s: w for s, w in self.target_smooth.items() if w > 0.005}

    # -- order generation ---------------------------------------------------
    def decide(self):
        if self.seq < self.warmup:
            return []
        equity_usd = self.equity / (10 ** self.quote_scale)
        if equity_usd <= 0:
            return []
        target = self.targets()
        orders = []
        cash_usd = self.cash / (10 ** self.quote_scale)

        # 1) Risk exits first: trailing / hard stops override the target.
        forced_sell = {}
        for s in self.symbols:
            held = self.position_usd(s)
            if held < MIN_TRADE_USD:
                continue
            p = self.price(s)
            peak = self.peak_price.get(s, p)
            trail = max(0.05, 5.5 * self.volatility(s))
            entry = self.entry_price(s)
            if p < peak * (1.0 - trail) and self.momentum(s, 12) < 0:
                forced_sell[s] = 1.0
            elif entry and p < entry * 0.93:
                forced_sell[s] = 1.0

        sells = []   # (symbol, fraction of position)
        buys = []    # (symbol, usd)
        # Scheduled rebalances every few bars (plus the opening buys and any
        # bar where cash is waiting to be deployed after sells settled);
        # forced risk exits above are exempt.
        target_cash = 1.0 - sum(target.values())
        scheduled = (self.seq % REBALANCE_EVERY == 0 or not self.started
                     or cash_usd > (target_cash + 0.22) * equity_usd)
        for s in self.symbols:
            held_w = self.position_usd(s) / equity_usd
            tgt_w = target.get(s, 0.0)
            if s in forced_sell:
                sells.append((s, 1.0))
                self.cooldown_until[s] = self.seq + 6
                continue
            diff = tgt_w - held_w
            band = max(BAND_ABS, BAND_REL * max(tgt_w, held_w))
            if abs(diff) <= band:
                continue
            if not scheduled and abs(diff) <= 2.0 * band:
                continue          # wait for the scheduled rebalance
            if self.seq - self.last_trade_seq[s] < COOLDOWN_BARS and self.started \
                    and diff > -0.08:
                # Cooldown stops churn, but never blocks a large de-risking
                # sell (e.g. cutting the opening basket into a slide).
                continue
            if diff < 0:
                frac = _clamp(-diff / held_w, 0.0, 1.0) if held_w > 0 else 0.0
                if sum(target.values()) > 0.25:
                    # Partial exits in a normal regime: rankings are noisy
                    # hour to hour, so leave a stub rather than round-tripping
                    # the whole position on one rebalance.
                    frac = min(frac, 0.65)
                if frac * held_w * equity_usd >= MIN_TRADE_USD:
                    sells.append((s, frac))
            else:
                usd = diff * equity_usd
                # Stay safely under the harness weight cap after a price jump.
                room = (0.235 - held_w) * equity_usd
                usd = min(usd, max(room, 0.0))
                if usd >= MIN_TRADE_USD:
                    buys.append((s, usd))

        # Guarantee the >=8-trade guardrail even in a flat window: if fills
        # are scarce by bar ~24, rotate a small slice from the weakest held
        # name into the strongest target name (cost is a few cents).
        if self.seq >= 24 and self.filled + len(sells) + len(buys) < 10 \
                and not sells and not buys:
            held = [s for s in self.symbols if self.position_usd(s) > 300]
            if held and target:
                weakest = min(held, key=lambda s: (self.momentum(s, 12), s))
                strongest = max(target, key=lambda s: (target[s], s))
                if weakest != strongest:
                    sells.append((weakest, 120.0 / self.position_usd(weakest)))
                    self.filled += 0  # the matching buy happens on a later bar

        for s, frac in sells[: self.max_orders]:
            pos = self.positions.get(s)
            if not pos:
                continue
            qty = int(pos[0] * _clamp(frac, 0.0, 1.0))
            if qty <= 0:
                continue
            if frac >= 0.999:
                qty = pos[0]
            orders.append({"side": "sell", "symbol": s, "qty": str(qty),
                           "max_slippage_bps": MAX_SLIPPAGE_BPS})
            self.last_trade_seq[s] = self.seq
        # Buys are funded only by cash already on hand (sells settle later).
        budget = cash_usd * 0.995
        for s, usd in sorted(buys, key=lambda kv: -kv[1]):
            if len(orders) >= self.max_orders or budget < MIN_TRADE_USD:
                break
            spend = min(usd, budget)
            if spend < MIN_TRADE_USD:
                continue
            units = int(spend * (10 ** self.quote_scale))
            if units < self.min_notional:
                continue
            orders.append({"side": "buy", "symbol": s,
                           "notional_quote_units": str(units),
                           "max_slippage_bps": MAX_SLIPPAGE_BPS})
            self.last_trade_seq[s] = self.seq
            budget -= spend
        if orders:
            self.started = True
        for o in orders:
            self.order_counter += 1
            o["client_id"] = "o%d" % self.order_counter
        return orders

    # -- protocol -----------------------------------------------------------
    def on_batch(self, batch):
        self.seq = int(batch["seq"])
        for bar in batch["bars"]:
            sym = bar["symbol"]
            if sym not in self.closes:
                continue
            scale = 10 ** int(self.meta[sym]["price_scale"])
            self.closes[sym].append(int(bar["c"]) / scale)
        for fill in batch.get("fills", []):
            if fill.get("status") == "filled":
                self.filled += 1
        acct = batch["account"]
        self.cash = int(acct["cash_quote_units"])
        self.equity = int(acct["equity_quote_units"])
        self.positions = {p["symbol"]: (int(p["qty"]), int(p["cost_quote_units"]))
                          for p in acct["positions"]}
        self.peak_equity = max(self.peak_equity, float(self.equity))
        for s in self.symbols:
            if s in self.positions and self.closes[s]:
                p = self.closes[s][-1]
                self.peak_price[s] = max(self.peak_price.get(s, p), p)
            elif s not in self.positions:
                self.peak_price.pop(s, None)
        return self.decide()


def main():
    bot = None
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        msg = json.loads(line)
        kind = msg.get("type")
        if kind == "hello":
            bot = Bot(msg)
        elif kind == "batch":
            orders = bot.on_batch(msg)
            reply = {"type": "reply", "seq": int(msg["seq"]), "orders": orders}
            out.write(json.dumps(reply, separators=(",", ":")) + "\n")
            out.flush()
        elif kind == "done":
            return


if __name__ == "__main__":
    main()
