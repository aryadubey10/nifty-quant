/* The trading rules again, in JavaScript, so that settings can change in the browser.
   This mirrors src/quant/ledger.py, portfolio.py and engine.py line for line.
   tests/test_js_parity.py runs both on the same data. Change them together. */
(function (root, make) {
  if (typeof module === "object" && module.exports) module.exports = make();
  else root.QuantEngine = make();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";
  const O = 0, H = 1, L = 2, C = 3, V = 4;

  /** The plan's settings, read from the same config file the Python engine uses. */
  function defaults(doc) {
    const c = doc.config, f = c.fills, p = c.portfolio, x = c.exits, s = c.safety;
    return {
      strategy: "S2", horizon: "1m", rebalance: p.decide, start: doc.first, end: doc.last,
      cash: c.account.paper_s2_cash,
      n_hold: p.n_hold, keep_rank: p.keep_rank, max_swaps: p.max_swaps, rebalance_band: p.rebalance_band,
      invest: p.invest, s1_invest: p.s1_invest, regime_days: p.regime_days, regime_exposure: p.regime_exposure,
      exits: x.enabled, stop_loss: x.stop_loss, trail_start: x.trail_start, trail: x.trail,
      slippage: f.slippage, use_limits: f.use_limits, limit_etf: f.limit_etf, limit_stock: f.limit_stock,
      max_attempts: f.max_attempts, cost_multiple: 1, bear_veto: c.desk.bear_veto,
      safety: s.enabled, dd_half: s.dd_half, dd_stop: s.dd_stop, pause_days: s.pause_days,
    };
  }

  function prepare(doc) {
    const n = doc.days.length, last = {}, lastRow = {};
    for (const cid of Object.keys(doc.bars)) {
      const close = doc.bars[cid][C], out = new Array(n);
      let seen = NaN, row = -1;
      for (let i = 0; i < n; i++) {
        if (close[i] !== null) { seen = close[i]; row = i; }
        out[i] = seen;
      }
      last[cid] = out;
      lastRow[cid] = row;
    }
    const byRow = {};
    for (const d of doc.decisions) byRow[d.row] = d;
    return { doc, n, last, lastRow, byRow };
  }

  function sma(values, i, days) {
    if (i < days - 1) return NaN;
    let sum = 0;
    for (let k = i - days + 1; k <= i; k++) sum += values[k];
    return sum / days;
  }

  const ranked = (scores) => Object.entries(scores)
    .sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : a[0] > b[0] ? 1 : 0));

  function buildTargets(order, holdings, prices, equity, exposure, s, vetoed) {
    const rank = new Map(order.map(([c], k) => [c, k + 1]));
    const slot = equity * s.invest * exposure / s.n_hold;
    const names = Object.keys(holdings), any = names.length > 0;
    const held = names.filter((c) => rank.has(c)).sort((a, b) => rank.get(a) - rank.get(b));
    let keep = held.filter((c) => rank.get(c) <= s.keep_rank);
    const leaving = held.filter((c) => rank.get(c) > s.keep_rank);
    if (any && leaving.length > s.max_swaps) keep = keep.concat(leaving.slice(0, leaving.length - s.max_swaps));
    let swaps = any ? s.max_swaps : s.n_hold;
    const out = [];
    for (const cid of keep.slice(0, s.n_hold)) {
      const price = prices(cid);
      let qty = holdings[cid];
      if (Math.abs(qty * price - slot) > s.rebalance_band * slot) qty = Math.floor(slot / price);
      if (qty >= 1) out.push([cid, qty]);
    }
    for (const [cid] of order) {
      if (out.length >= s.n_hold || swaps <= 0) break;
      if (cid in holdings || vetoed(cid)) continue;
      const qty = Math.floor(slot / prices(cid));
      if (qty < 1) continue;
      out.push([cid, qty]);
      swaps -= 1;
    }
    return out;
  }

  /** Decide after the close of settings.start, trade from the next day, stop after settings.end. */
  function run(prepared, s) {
    const { doc, last, lastRow, byRow } = prepared, bars = doc.bars, ETF = doc.etf, k = doc.config.costs;
    const positions = {}, fills = [], trades = [], skipped = [], daily = [];
    let cash = s.cash, orders = [], peak = s.cash, pause = 0, equity = s.cash, notes = [], vetoes = [];

    // --- costs and the ledger -------------------------------------------------
    function rate(side, cid) {
      let r = (k.nse_txn + k.sebi) * (1 + k.gst);
      if (cid !== ETF) r += k.stt_stock;
      else if (side === "SELL") r += k.stt_etf_sell;
      if (side === "BUY") r += k.stamp_buy;
      return r * s.cost_multiple;
    }
    const charge = (side, cid, value) => value * rate(side, cid) + (side === "SELL" ? k.dp_per_sell * s.cost_multiple : 0);

    function buy(cid, row, want, price) {
      const most = Math.max(Math.floor(cash / (price * (1 + rate("BUY", cid))) + 1e-9), 0);
      const qty = Math.min(want, most);
      if (qty <= 0) return;
      const charges = charge("BUY", cid, qty * price), p = positions[cid];
      cash = Math.max(cash - qty * price - charges, 0);
      if (!p) positions[cid] = { qty, avg: price, buyCharges: charges, first: row, peak: price };
      else {
        p.avg = (p.avg * p.qty + price * qty) / (p.qty + qty);
        p.qty += qty;
        p.buyCharges += charges;
      }
      fills.push({ cid, row, qty, price, charges, flag: "" });
    }

    function sell(cid, row, qty, price, flag) {
      const p = positions[cid], charges = charge("SELL", cid, qty * price);
      cash += qty * price - charges;
      const share = p.buyCharges * qty / p.qty, pnl = (price - p.avg) * qty - charges - share;
      trades.push({ cid, buyRow: p.first, sellRow: row, qty, buyPrice: p.avg, sellPrice: price,
                    charges: charges + share, pnl, pct: pnl / (p.avg * qty), reason: flag || "rebalance", open: false });
      p.buyCharges -= share;
      p.qty -= qty;
      if (p.qty === 0) delete positions[cid];
      fills.push({ cid, row, qty: -qty, price, charges, flag });
    }

    // --- one day ----------------------------------------------------------------
    const limit = (o) => o.ref * (1 + (o.cid === ETF ? s.limit_etf : s.limit_stock));

    function fillOrders(i) {
      const waiting = [];
      for (const o of orders) {
        const b = bars[o.cid], opening = b[O][i], stuck = opening === null || b[H][i] === b[L][i];
        if (o.side === "SELL") {
          const held = positions[o.cid];
          if (!held) continue;
          if (stuck) waiting.push(o);
          else sell(o.cid, i, Math.min(o.qty, held.qty), opening * (1 - s.slippage), "");
          continue;
        }
        if (stuck || (s.use_limits && opening > limit(o))) {
          skipped.push({ row: i, cid: o.cid, open: opening, limit: limit(o), stuck });
          o.attempts += 1;
          if (o.attempts < s.max_attempts) {
            o.ref = last[o.cid][i];
            waiting.push(o);
          }
          continue;
        }
        buy(o.cid, i, o.qty, opening * (1 + s.slippage));
      }
      orders = waiting;
    }

    function ended(i) {
      for (const cid of Object.keys(positions).sort())
        if (lastRow[cid] < i) sell(cid, i, positions[cid].qty, last[cid][i], "data_ended");
    }

    function stopLevel(p) {
      const level = p.avg * (1 - s.stop_loss), trailing = p.peak * (1 - s.trail);
      return p.peak >= p.avg * (1 + s.trail_start) && trailing > level ? [trailing, "trailing_stop"] : [level, "stop_loss"];
    }

    function stops(i) {
      for (const cid of Object.keys(positions).sort()) {
        const p = positions[cid], b = bars[cid];
        if (cid === ETF || p.first === i || b[L][i] === null) continue;
        const [level, why] = stopLevel(p);
        if (b[L][i] <= level) sell(cid, i, p.qty, Math.min(b[O][i], level) * (1 - s.slippage), why);
      }
    }

    function safetyFactor() {
      if (!s.safety || s.strategy !== "S2") return [1, true];
      if (pause > 0) return [1, false];
      const fall = 1 - equity / peak;
      if (fall >= s.dd_stop) {
        pause = s.pause_days;
        peak = equity;
        return [1, false];
      }
      return [fall >= s.dd_half ? 0.5 : 1, true];
    }

    function decide(i, holdings, factor) {
      const up = last[ETF][i] > sma(last[ETF], i, s.regime_days);
      if (s.strategy !== "S2") {
        if (s.strategy === "S1" && !up) return [];
        return [[ETF, holdings[ETF] || Math.floor(s.s1_invest * equity / last[ETF][i])]];
      }
      const day = byRow[i], order = ranked(day.scores[s.horizon]).filter(([c]) => bars[c][C][i] !== null);
      const exposure = factor * (up ? 1 : s.regime_exposure);
      const veto = (c) => {
        const no = s.bear_veto > 0 && day.bear[c] && day.bear[c].serious >= s.bear_veto;
        if (no) vetoes.push(c);
        return no;
      };
      return buildTargets(order, holdings, (c) => last[c][i], equity, exposure, s, veto);
    }

    function plan(i) {
      vetoes = [];
      const [factor, mayBuy] = safetyFactor(), held = {};
      for (const c of Object.keys(positions)) held[c] = positions[c].qty;
      const targets = decide(i, held, factor), want = new Map(targets);
      const sells = Object.keys(held).sort().filter((c) => (want.get(c) || 0) < held[c])
        .map((c) => ({ cid: c, side: "SELL", qty: held[c] - (want.get(c) || 0), ref: last[c][i], attempts: 0 }));
      const buys = targets.filter(([c, q]) => q > (held[c] || 0))
        .map(([c, q]) => ({ cid: c, side: "BUY", qty: q - (held[c] || 0), ref: last[c][i], attempts: 0 }));
      orders = sells.concat(mayBuy ? buys : []);
      if (factor < 1) notes.push("The account is 15% or more below its peak, so half is invested.");
      if (!mayBuy) notes.push("The account fell 25% from its peak, so buying is paused.");
    }

    function decides(i) {
      if (s.strategy !== "S2" || s.rebalance === "day") return true;
      const d = byRow[i];
      return !!d && (s.rebalance === "week" ? d.week_end : d.month_end);
    }

    function record(i, decided) {
      const held = {};
      for (const c of Object.keys(positions)) {
        const p = positions[c], price = last[c][i], spent = p.avg * p.qty;
        const gain = (price - p.avg) * p.qty - p.buyCharges;
        held[c] = { qty: p.qty, avg: p.avg, price, value: p.qty * price, pnl: gain, pct: gain / spent, first: p.first,
                    stop: s.exits && c !== ETF ? stopLevel(p) : null };
      }
      daily.push({ row: i, equity, cash, held, decided, orders: orders.map((o) => ({ ...o, limit: limit(o) })), notes, vetoes });
      notes = [];
      vetoes = [];
    }

    plan(s.start);
    record(s.start, true);
    for (let i = s.start + 1; i <= s.end; i++) {
      fillOrders(i);
      ended(i);
      if (s.exits) stops(i);
      equity = cash;
      for (const c of Object.keys(positions)) equity += positions[c].qty * last[c][i];
      for (const c of Object.keys(positions)) positions[c].peak = Math.max(positions[c].peak, last[c][i]);
      peak = Math.max(peak, equity);
      pause = Math.max(pause - 1, 0);
      const decided = decides(i);
      if (decided) plan(i);
      record(i, decided);
    }

    // Shares still held at the end are shown as open trades, valued at the last close.
    const open = Object.keys(positions).sort().map((cid) => {
      const p = positions[cid], price = last[cid][s.end], pnl = (price - p.avg) * p.qty - p.buyCharges;
      return { cid, buyRow: p.first, sellRow: s.end, qty: p.qty, buyPrice: p.avg, sellPrice: price,
               charges: p.buyCharges, pnl, pct: pnl / (p.avg * p.qty), reason: "still held", open: true };
    });
    return { settings: s, daily, fills, trades, open, skipped, stats: stats(prepared, s, daily, trades, open, fills) };
  }

  function stats(prepared, s, daily, trades, open, fills) {
    const { doc, last } = prepared, etf = last[doc.etf], end = daily[daily.length - 1];
    const sum = (list, f) => list.reduce((a, t) => a + f(t), 0);
    let peak = s.cash, fall = 0;
    for (const d of daily) {
      peak = Math.max(peak, d.equity);
      fall = Math.max(fall, 1 - d.equity / peak);
    }
    const wins = trades.filter((t) => t.pnl > 0), losses = trades.filter((t) => t.pnl <= 0);
    return {
      start: s.cash, end: end.equity, gain: end.equity - s.cash, pct: end.equity / s.cash - 1,
      index: etf[s.end] / etf[s.start] - 1, worstFall: fall, trades: trades.length, wins: wins.length, losses: losses.length,
      won: sum(wins, (t) => t.pnl), lost: sum(losses, (t) => t.pnl), booked: sum(trades, (t) => t.pnl),
      unbooked: sum(open, (t) => t.pnl), open: open.length, charges: sum(fills, (f) => f.charges),
    };
  }

  // --- chart indicators -----------------------------------------------------------
  function smaLine(values, days) {
    const out = new Array(values.length).fill(null);
    let sum = 0;
    for (let i = 0; i < values.length; i++) {
      sum += values[i];
      if (i >= days) sum -= values[i - days];
      if (i >= days - 1) out[i] = sum / days;
    }
    return out;
  }

  /** Starts from the first `days` values' average, as TradingView does. */
  function emaLine(values, days) {
    const out = new Array(values.length).fill(null), a = 2 / (days + 1);
    let from = values.findIndex((v) => v !== null), e = 0;
    if (from < 0 || from + days > values.length) return out;
    for (let i = from; i < from + days; i++) e += values[i] / days;
    out[from + days - 1] = e;
    for (let i = from + days; i < values.length; i++) out[i] = e = a * values[i] + (1 - a) * e;
    return out;
  }

  function rsiLine(close, days = 14) {
    const out = new Array(close.length).fill(null);
    let up = 0, down = 0;
    for (let i = 1; i < close.length; i++) {
      const d = close[i] - close[i - 1], u = Math.max(d, 0), w = Math.max(-d, 0);
      if (i <= days) { up += u / days; down += w / days; }
      else { up = (up * (days - 1) + u) / days; down = (down * (days - 1) + w) / days; }
      if (i >= days) out[i] = down === 0 ? 100 : 100 - 100 / (1 + up / down);
    }
    return out;
  }

  function macdLines(close, fast = 12, slow = 26, signal = 9) {
    const a = emaLine(close, fast), b = emaLine(close, slow);
    const line = close.map((_, i) => (a[i] === null || b[i] === null ? null : a[i] - b[i]));
    const sig = emaLine(line, signal);
    return { line, signal: sig, bars: line.map((v, i) => (v === null || sig[i] === null ? null : v - sig[i])) };
  }

  function bollinger(close, days = 20, width = 2) {
    const mid = smaLine(close, days), up = [], low = [];
    close.forEach((_, i) => {
      if (mid[i] === null) { up.push(null); low.push(null); return; }
      let v = 0;
      for (let k = i - days + 1; k <= i; k++) v += (close[k] - mid[i]) ** 2;
      const sd = Math.sqrt(v / days);
      up.push(mid[i] + width * sd);
      low.push(mid[i] - width * sd);
    });
    return { mid, up, low };
  }

  /** Our own vote count in the style of TradingView's summary. The strategy does not use it. */
  function technicals(b, i) {
    const close = b[C].slice(0, i + 1), high = b[H], low = b[L], c = close[i], votes = [];
    const vote = (group, name, value, buy, sell) => votes.push({ group, name, value, vote: buy ? 1 : sell ? -1 : 0 });
    const range = (days) => {
      const hi = Math.max(...high.slice(i - days + 1, i + 1)), lo = Math.min(...low.slice(i - days + 1, i + 1));
      return hi === lo ? 0.5 : (c - lo) / (hi - lo);
    };
    for (const n of [10, 20, 50, 100, 200]) {
      const s = smaLine(close, n)[i], e = emaLine(close, n)[i];
      if (s !== null) vote("Averages", `SMA ${n}`, s, c > s, c < s);
      if (e !== null) vote("Averages", `EMA ${n}`, e, c > e, c < e);
    }
    const r = rsiLine(close), rise = r[i] > r[i - 1];
    vote("Oscillators", "RSI 14", r[i], r[i] < 30 && rise, r[i] > 70 && !rise);
    const k = 100 * range(14);
    vote("Oscillators", "Stochastic 14", k, k < 20, k > 80);
    const typical = close.map((x, t) => (x + high[t] + low[t]) / 3), mean = smaLine(typical, 20)[i];
    let dev = 0;
    for (let t = i - 19; t <= i; t++) dev += Math.abs(typical[t] - mean) / 20;
    const cci = dev === 0 ? 0 : (typical[i] - mean) / (0.015 * dev);
    vote("Oscillators", "CCI 20", cci, cci < -100, cci > 100);
    const m = macdLines(close);
    vote("Oscillators", "MACD 12, 26, 9", m.line[i], m.line[i] > m.signal[i], m.line[i] < m.signal[i]);
    const mom = c - close[i - 10], before = close[i - 1] - close[i - 11];
    vote("Oscillators", "Momentum 10", mom, mom > before, mom < before);
    const group = (g) => votes.filter((v) => v.group === g).reduce((a, v, _, all) => a + v.vote / all.length, 0);
    const score = (group("Averages") + group("Oscillators")) / 2;
    const label = score > 0.5 ? "Strong buy" : score > 0.1 ? "Buy" : score >= -0.1 ? "Neutral" : score >= -0.5 ? "Sell" : "Strong sell";
    return { votes, score, label, buy: votes.filter((v) => v.vote > 0).length, sell: votes.filter((v) => v.vote < 0).length };
  }

  return { O, H, L, C, V, defaults, prepare, run, ranked, sma, smaLine, emaLine, rsiLine, macdLines, bollinger, technicals };
});
