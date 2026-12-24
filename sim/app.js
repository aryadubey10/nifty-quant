/* The page around the engine. Every number shown comes from QuantEngine.run. */
(function () {
  "use strict";
  const Q = QuantEngine, LC = LightweightCharts, doc = DATA, prepared = Q.prepare(doc), ETF = doc.etf;
  const base = Q.defaults(doc), $ = (id) => document.getElementById(id);
  const HORIZON = { "1d": "day", "1w": "week", "1m": "month", "1y": "year" };
  const REASON = { rebalance: "Left the list", stop_loss: "Stop loss", trailing_stop: "Trailing stop", data_ended: "Stopped trading", "still held": "Still held" };

  // --- small helpers ------------------------------------------------------------
  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === "class") node.className = v;
      else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
      else if (v !== false && v !== null && v !== undefined) node.setAttribute(k, v === true ? "" : v);
    }
    node.append(...children.flat().filter((c) => c !== null && c !== undefined));
    return node;
  }
  const fill = (id, ...children) => $(id).replaceChildren(...children.flat().filter(Boolean));
  const number = (x, d = 0) => Math.abs(x).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });
  const rupees = (x, d = 0) => `${x < 0 ? "−" : ""}₹${number(x, d)}`;
  const signed = (x, d = 0) => `${x >= 0 ? "+" : "−"}₹${number(x, d)}`;
  const percent = (x, d = 1) => `${x >= 0 ? "+" : "−"}${(Math.abs(x) * 100).toFixed(d)}%`;
  const tone = (x) => (x >= 0 ? "up" : "down");
  const arrow = (x) => (x >= 0 ? "▲" : "▼");
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const pretty = (iso, year) => `${+iso.slice(8)} ${MONTHS[+iso.slice(5, 7) - 1]}${year ? " " + iso.slice(0, 4) : ""}`;
  const day = (row, year) => pretty(doc.days[row], year);
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

  // --- state --------------------------------------------------------------------
  const monthAgo = () => {
    const d = new Date(doc.days[doc.last] + "T00:00:00Z");
    d.setUTCMonth(d.getUTCMonth() - 1);
    const iso = d.toISOString().slice(0, 10);
    return Math.max(doc.days.findIndex((x) => x >= iso), doc.first);
  };
  const initial = { ...base, start: doc.made_up ? doc.first : monthAgo() };
  const PRESETS = {
    [`Plan: S2, ${base.n_hold} shares, every ${base.rebalance}`]: {},
    "Plan: S1, NIFTYBEES trend": { strategy: "S1", cash: doc.config.account.paper_s1_cash },
    "S0, buy NIFTYBEES and hold": { strategy: "S0", cash: doc.config.account.paper_s1_cash },
    ...Object.fromEntries(["month", "week", "day"].filter((r) => r !== base.rebalance).map((r) => [`S2, deciding every ${r}`, { rebalance: r }])),
    "S2 with stops: −6%, trail after +12%": { exits: true },
    "S2 with the bear's veto": { bear_veto: 3 },
  };
  let settings = { ...initial }, cursor = settings.end, result = null, company = null, timer = null;
  const shown = { sma20: true, sma50: true, sma200: false, ema20: false, bands: false, volume: true, rsi: true, macd: false };

  // --- charts -------------------------------------------------------------------
  const options = () => ({
    autoSize: true,
    layout: { background: { color: css("--surface") }, textColor: css("--muted"), fontFamily: "inherit", attributionLogo: true,
              panes: { separatorColor: css("--line"), separatorHoverColor: css("--soft") } },
    grid: { vertLines: { color: css("--soft") }, horzLines: { color: css("--soft") } },
    rightPriceScale: { borderColor: css("--line") },
    timeScale: { borderColor: css("--line"), rightOffset: 6 },
    crosshair: { mode: LC.CrosshairMode.Normal },
    localization: { locale: "en-IN" },
  });
  const LINES = [
    ["sma20", "SMA 20", "--c1"], ["sma50", "SMA 50", "--c2"], ["sma200", "SMA 200", "--c3"], ["ema20", "EMA 20", "--c4"],
    ["bands", "Bollinger bands", "--muted"], ["volume", "Volume", "--line"], ["rsi", "RSI", "--c5"], ["macd", "MACD", "--c1"],
  ];
  let chart = null, series = {}, range = null, drawnAt = 0;

  const points = (values, upto) => {
    const out = [];
    for (let i = 0; i <= upto; i++) out.push(values[i] === null || values[i] === undefined ? { time: doc.days[i] } : { time: doc.days[i], value: values[i] });
    return out;
  };

  function drawPrices(keepRange) {
    // A chart that was only just drawn has not settled yet, so its range can't be trusted.
    if (chart && keepRange && performance.now() - drawnAt > 60) range = chart.timeScale().getVisibleLogicalRange();
    if (chart) chart.remove();
    $("chart").replaceChildren();
    chart = LC.createChart($("chart"), options());
    drawnAt = performance.now();
    series = {};
    const b = doc.bars[company], close = prepared.last[company], ink = css("--ink"), paper = css("--surface"), end = cursor;
    const line = (color, extra, pane) => chart.addSeries(LC.LineSeries,
      { color, lineWidth: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, ...extra }, pane);

    // A grey background marks the days on which the strategy was being tested.
    const shade = chart.addSeries(LC.AreaSeries, { priceScaleId: "shade", topColor: css("--shade"), bottomColor: css("--shade"), lineVisible: false,
      priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false, autoscaleInfoProvider: () => ({ priceRange: { minValue: 0, maxValue: 1 } }) });
    chart.priceScale("shade").applyOptions({ scaleMargins: { top: 0, bottom: 0 }, visible: false });
    shade.setData(doc.days.slice(0, end + 1).map((time, i) => (i >= settings.start ? { time, value: 1 } : { time })));

    if (shown.volume) {
      const v = chart.addSeries(LC.HistogramSeries, { priceScaleId: "volume", priceFormat: { type: "volume" }, priceLineVisible: false, lastValueVisible: false, color: css("--line") });
      chart.priceScale("volume").applyOptions({ scaleMargins: { top: 0.84, bottom: 0 } });
      v.setData(points(b[Q.V], end));
    }
    const candles = chart.addSeries(LC.CandlestickSeries, { upColor: paper, downColor: ink, borderUpColor: ink, borderDownColor: ink,
      wickUpColor: ink, wickDownColor: ink, priceLineColor: css("--muted") });
    candles.setData(doc.days.slice(0, end + 1).map((time, i) => (b[Q.C][i] === null ? { time }
      : { time, open: b[Q.O][i], high: b[Q.H][i], low: b[Q.L][i], close: b[Q.C][i] })));
    series.candles = candles;
    const averages = { sma20: () => Q.smaLine(close, 20), sma50: () => Q.smaLine(close, 50), sma200: () => Q.smaLine(close, 200), ema20: () => Q.emaLine(close, 20) };
    for (const [key, , color] of LINES)
      if (averages[key] && shown[key]) (series[key] = averages[key](), line(css(color)).setData(points(series[key], end)));
    if (shown.bands) {
      const band = Q.bollinger(close), style = { lineWidth: 1, lineStyle: LC.LineStyle.Dashed };
      line(css("--muted"), style).setData(points(band.up, end));
      line(css("--muted"), style).setData(points(band.low, end));
      series.bands = band;
    }
    let pane = 1;
    if (shown.rsi) {
      series.rsi = Q.rsiLine(close);
      const r = line(css("--c5"), { lastValueVisible: true, title: "RSI", autoscaleInfoProvider: () => ({ priceRange: { minValue: 10, maxValue: 90 } }) }, pane++);
      r.setData(points(series.rsi, end));
      for (const price of [30, 70]) r.createPriceLine({ price, color: css("--muted"), lineWidth: 1, lineStyle: LC.LineStyle.Dotted, axisLabelVisible: false, title: "" });
    }
    if (shown.macd) {
      series.macd = Q.macdLines(close);
      chart.addSeries(LC.HistogramSeries, { color: css("--line"), priceLineVisible: false, lastValueVisible: false }, pane).setData(points(series.macd.bars, end));
      line(css("--c1"), { title: "MACD", lastValueVisible: true }, pane).setData(points(series.macd.line, end));
      line(css("--c2"), { title: "Signal", lastValueVisible: true }, pane).setData(points(series.macd.signal, end));
      pane++;
    }
    chart.panes().forEach((p, i) => p.setStretchFactor(i === 0 ? 5 : 1.25));

    drawTrades(candles, line);
    if (keepRange && range) chart.timeScale().setVisibleLogicalRange(range);
    else showTestDays();
    chart.subscribeCrosshairMove((m) => legend(m.time ? doc.days.indexOf(m.time) : end));
    legend(end);
  }

  function showTestDays() {
    range = { from: Math.max(settings.start - 45, 0), to: Math.max(cursor, settings.start + 8) + 8 };
    chart.timeScale().setVisibleLogicalRange(range);
  }

  /** Buys, sells and their profit or loss, joined by a line. */
  function drawTrades(candles, line) {
    const ink = css("--ink"), profit = css("--profit"), loss = css("--loss"), marks = [];
    for (const f of result.fills) if (f.cid === company && f.qty > 0)
      marks.push({ time: doc.days[f.row], position: "belowBar", shape: "arrowUp", color: ink, text: `Buy ${f.qty} at ${number(f.price, 1)}`, size: 1.4 });
    const all = result.trades.concat(result.open).filter((t) => t.cid === company);
    for (const t of all) {
      const color = t.pnl >= 0 ? profit : loss;
      marks.push({ time: doc.days[t.sellRow], position: "aboveBar", shape: t.open ? "circle" : "arrowDown", color, size: t.open ? 1 : 1.4,
                   text: `${t.open ? "Holding" : "Sold"} ${signed(t.pnl)} (${percent(t.pct)})` });
      if (t.sellRow > t.buyRow)
        line(color, { lineWidth: 2, lineStyle: t.open ? LC.LineStyle.Dashed : LC.LineStyle.Solid })
          .setData([{ time: doc.days[t.buyRow], value: t.buyPrice }, { time: doc.days[t.sellRow], value: t.sellPrice }]);
    }
    marks.sort((a, b) => (a.time < b.time ? -1 : a.time > b.time ? 1 : 0));
    LC.createSeriesMarkers(candles, marks);
    const held = result.daily[result.daily.length - 1].held[company];
    if (held && held.stop)
      candles.createPriceLine({ price: held.stop[0], color: loss, lineWidth: 1, lineStyle: LC.LineStyle.Dashed, axisLabelVisible: true,
                                title: held.stop[1] === "stop_loss" ? "Stop loss" : "Trailing stop" });
  }

  function legend(i) {
    const b = doc.bars[company];
    if (i < 0 || b[Q.C][i] === null) { fill("legend", el("span", {}, el("b", {}, company), i >= 0 ? ` ${day(i)}: no trading` : "")); return; }
    const c = b[Q.C][i], before = i > 0 ? prepared.last[company][i - 1] : c, move = c / before - 1;
    const item = (name, value, color) => (value === null || value === undefined ? null
      : el("span", {}, color ? el("i", { class: "swatch", style: `background:var(${color});margin-right:4px;vertical-align:3px` }) : null, `${name} ${number(value, 1)}`));
    const at = (key) => (Array.isArray(series[key]) ? series[key][i] : null);
    fill("legend", el("span", {}, el("b", {}, company), ` ${day(i, true)}`), el("span", {}, `Open ${number(b[Q.O][i], 1)}`), el("span", {}, `High ${number(b[Q.H][i], 1)}`),
      el("span", {}, `Low ${number(b[Q.L][i], 1)}`), el("span", {}, el("b", {}, `Close ${number(c, 1)}`), " ", el("b", { class: tone(move) }, percent(move))),
      item("SMA 20", at("sma20"), "--c1"), item("SMA 50", at("sma50"), "--c2"), item("SMA 200", at("sma200"), "--c3"), item("EMA 20", at("ema20"), "--c4"), item("RSI", at("rsi"), "--c5"));
  }

  let equityChart = null;
  function drawEquity() {
    if (equityChart) equityChart.remove();
    $("equity").replaceChildren();
    equityChart = LC.createChart($("equity"), options());
    const money = { type: "custom", minMove: 1, formatter: (v) => rupees(v) }, etf = prepared.last[ETF];
    const hold = equityChart.addSeries(LC.LineSeries, { color: css("--c1"), lineWidth: 2, title: "NIFTYBEES", priceLineVisible: false, priceFormat: money });
    const mine = equityChart.addSeries(LC.LineSeries, { color: css("--ink"), lineWidth: 2, title: "Strategy", priceLineVisible: false, priceFormat: money });
    hold.setData(result.daily.map((d) => ({ time: doc.days[d.row], value: settings.cash * etf[d.row] / etf[settings.start] })));
    mine.setData(result.daily.map((d) => ({ time: doc.days[d.row], value: d.equity })));
    const byDay = new Map();
    for (const t of result.trades) byDay.set(t.sellRow, (byDay.get(t.sellRow) || 0) + t.pnl);
    LC.createSeriesMarkers(mine, [...byDay].sort((a, b) => a[0] - b[0]).map(([row, pnl]) => ({ time: doc.days[row], position: pnl >= 0 ? "aboveBar" : "belowBar",
      shape: "circle", color: css(pnl >= 0 ? "--profit" : "--loss"), size: 0.5 })));
    equityChart.timeScale().fitContent();
    const dark = document.documentElement.dataset.theme === "dark";
    $("equity-hint").textContent = `${dark ? "White" : "Black"}: the strategy. Blue: the same ${rupees(settings.cash)} left in NIFTYBEES. Dots: days on which trades were closed.`;
    const read = (d) => {
      const other = settings.cash * etf[d.row] / etf[settings.start], closed = byDay.get(d.row);
      fill("equity-legend", el("span", {}, el("b", {}, day(d.row, true))), el("span", {}, `Strategy ${rupees(d.equity)}`), el("span", {}, `NIFTYBEES ${rupees(other)}`),
        closed === undefined ? null : el("span", {}, "Closed trades ", el("b", { class: tone(closed) }, signed(closed))));
    };
    const final = result.daily[result.daily.length - 1];
    equityChart.subscribeCrosshairMove((m) => read(result.daily.find((d) => doc.days[d.row] === m.time) || final));
    read(final);
  }

  // --- the result ----------------------------------------------------------------
  function drawTiles() {
    const s = result.stats, gap = s.pct - s.index;
    const tile = (name, big, small, cls) => el("div", { class: "tile" }, el("div", { class: "name" }, name), el("div", { class: `big ${cls || ""}` }, big), el("div", { class: "small" }, small));
    fill("tiles",
      tile("Account value", rupees(s.end), `started with ${rupees(s.start)}`),
      tile("Profit or loss", `${arrow(s.gain)} ${signed(s.gain)}`, `${percent(s.pct, 2)} after costs`, tone(s.gain)),
      tile("NIFTYBEES, same days", percent(s.index, 2), `strategy ${gap >= 0 ? "ahead" : "behind"} by ${(Math.abs(gap) * 100).toFixed(2)} points`),
      tile("Finished trades", signed(s.booked), s.trades ? `${s.wins} won ${signed(s.won)}, ${s.losses} lost ${rupees(s.lost)}` : "none yet", tone(s.booked)),
      tile("Still held", signed(s.unbooked), `${plural(s.open, "holding")}, profit not yet taken`, tone(s.unbooked)),
      tile("Costs and worst fall", rupees(s.charges), `charges paid; fell ${(s.worstFall * 100).toFixed(1)}% from its peak at worst`));
  }

  function select(cid) {
    if (!doc.bars[cid]) return;
    company = cid;
    $("company").value = cid;
    drawPrices(false);
    markSelected();
    drawAnalysis();
  }
  function markSelected() {
    for (const node of document.querySelectorAll("[data-cid]")) node.classList.toggle("on", node.dataset.cid === company);
  }

  function drawBars() {
    const all = result.trades.concat(result.open).sort((a, b) => b.pnl - a.pnl);
    if (!all.length) { fill("bars", el("p", { class: "hint" }, "No trades yet.")); return; }
    const hi = Math.max(...all.map((t) => t.pnl), 0), lo = Math.min(...all.map((t) => t.pnl), 0), span = hi - lo || 1, zero = -lo / span * 100;
    fill("bars", all.map((t) => {
      const width = Math.abs(t.pnl) / span * 100, left = t.pnl >= 0 ? zero : zero - width;
      return el("button", { type: "button", class: "pnl", "data-cid": t.cid, onclick: () => select(t.cid),
                            title: `${t.cid}: bought ${day(t.buyRow)} at ${number(t.buyPrice, 2)}, ${t.open ? "now" : "sold " + day(t.sellRow) + " at"} ${number(t.sellPrice, 2)}` },
        el("span", {}, t.cid),
        el("span", { class: "track", style: `--zero:${zero}%` }, el("i", { class: `fill ${tone(t.pnl)} ${t.open ? "open" : ""}`, style: `left:${left}%;width:${width}%` })),
        el("span", { class: "amount" }, `${signed(t.pnl)} (${percent(t.pct)})`));
    }), el("div", { class: "key" }, el("span", {}, el("i", { style: "background:var(--profit)" }), "Profit"), el("span", {}, el("i", { style: "background:var(--loss)" }), "Loss"),
      el("span", {}, el("i", { style: "background:repeating-linear-gradient(45deg,var(--muted) 0 4px,var(--surface) 4px 6px)" }), "Striped: still held")));
  }

  let sort = { key: "sellRow", down: true };
  const COLUMNS = [["cid", "Company"], ["buyRow", "Bought"], ["buyPrice", "Price"], ["sellRow", "Sold"], ["sellPrice", "Price"], ["qty", "Shares"],
                   ["charges", "Costs"], ["pnl", "Profit or loss"], ["pct", "%"], ["reason", "Why it ended"]];
  function drawTrades2() {
    const rows = result.trades.concat(result.open).sort((a, b) => ((a[sort.key] < b[sort.key] ? -1 : a[sort.key] > b[sort.key] ? 1 : 0) || b.pnl - a.pnl) * (sort.down ? -1 : 1));
    const text = (k) => (k === "cid" || k === "reason" ? "text" : null);
    fill("trades",
      el("thead", {}, el("tr", {}, COLUMNS.map(([k, name]) => el("th", { class: text(k), "aria-sort": sort.key === k ? (sort.down ? "descending" : "ascending") : null },
        el("button", { type: "button", onclick: () => { sort = { key: k, down: sort.key === k ? !sort.down : true }; drawTrades2(); } }, name, sort.key === k ? (sort.down ? " ↓" : " ↑") : ""))))),
      el("tbody", {}, rows.length ? rows.map((t) => el("tr", { "data-cid": t.cid, tabindex: 0, onclick: () => select(t.cid), onkeydown: (e) => e.key === "Enter" && select(t.cid) },
        el("td", {}, t.cid), el("td", {}, day(t.buyRow)), el("td", {}, number(t.buyPrice, 2)), el("td", {}, t.open ? "–" : day(t.sellRow)),
        el("td", {}, number(t.sellPrice, 2)), el("td", {}, number(t.qty)), el("td", {}, rupees(t.charges, 0)),
        el("td", { class: tone(t.pnl) }, `${arrow(t.pnl)} ${signed(t.pnl)}`), el("td", { class: tone(t.pnl) }, percent(t.pct)), el("td", { class: "text" }, REASON[t.reason])))
        : el("tr", {}, el("td", { colspan: COLUMNS.length }, "No trades yet."))));
    const missed = result.skipped;
    $("skipped").textContent = missed.length ? `${plural(missed.length, "buy")} skipped because the opening price was above the limit: `
      + missed.slice(0, 8).map((m) => `${m.cid} on ${day(m.row)}`).join(", ") + (missed.length > 8 ? " and more." : ".") : "";
    markSelected();
  }

  // --- the desk ------------------------------------------------------------------
  function drawDesk() {
    const today = result.daily[result.daily.length - 1], d = prepared.byRow[cursor], lines = d ? d.chat.slice() : [];
    const fills = result.fills.filter((f) => f.row === cursor);
    const say = (who, text) => lines.push([who, text]);
    if (fills.length) say("Clerk", "This morning: " + fills.map((f) => `${f.qty > 0 ? "bought" : "sold"} ${Math.abs(f.qty)} ${f.cid} at ${number(f.price, 1)}`).join(", ") + ".");
    const missed = result.skipped.filter((m) => m.row === cursor);
    if (missed.length) say("Clerk", "Not bought: " + missed.map((m) => (m.stuck ? `${m.cid} (no normal trading)` : `${m.cid} opened at ${number(m.open, 1)}, above its limit of ${number(m.limit, 1)}`)).join(", ") + ".");
    for (const n of today.notes) say("Risk", n);
    if (today.vetoes.length) say("Bear", `Vetoed: ${today.vetoes.join(", ")}.`);
    if (today.orders.length) say("Clerk", "Orders for tomorrow: " + today.orders.map((o) => `${o.side === "BUY" ? "buy" : "sell"} ${o.qty} ${o.cid}`).join(", ") + ".");
    else if (settings.strategy === "S2") say("Clerk", today.decided ? "Decision day. Nothing needs to change." : "Not a decision day, so there are no new orders.");
    fill("tab-desk", el("p", { class: "hint", style: "margin-bottom:10px" }, `What each role said after the close on ${day(cursor, true)}. Every number is worked out by code. The Model and Bear lines use the month model.`),
      el("div", { class: "chat" }, lines.map(([who, text]) => el("div", { class: "line" }, el("b", {}, who), el("div", {}, text)))));
  }

  function drawAnalysis() {
    const b = doc.bars[company], d = prepared.byRow[cursor], bear = d && d.bear[company];
    if (b[Q.C][cursor] === null) { fill("tab-analysis", el("p", {}, `${company} did not trade on ${day(cursor)}.`)); return; }
    const t = Q.technicals(b, cursor), nodes = [
      el("p", { class: "hint" }, `${company} on ${day(cursor, true)}. The strategy does not use this vote count.`),
      el("p", { class: "big-word", style: "margin-top:8px" }, t.label),
      el("div", { class: "gauge", role: "img", "aria-label": `${t.buy} buy, ${t.sell} sell votes` }, el("i", { style: `left:${(t.score + 1) * 50}%` })),
      el("div", { class: "ends" }, el("span", {}, `Sell ${t.sell}`), el("span", {}, `Neutral ${t.votes.length - t.buy - t.sell}`), el("span", {}, `Buy ${t.buy}`))];
    if (company !== ETF && d) {
      const place = (h) => { const order = Q.ranked(d.scores[h]).map(([c]) => c), k = order.indexOf(company); return k < 0 ? null : [k + 1, order.length]; };
      const rows = doc.horizons.map((h) => [h, place(h)]).filter(([, p]) => p);
      if (rows.length) nodes.push(el("h2", { style: "margin-top:16px" }, "The model's ranks"),
        el("table", {}, el("tbody", {}, rows.map(([h, p]) => el("tr", {}, el("td", {}, `Next ${HORIZON[h]}`), el("td", {}, `${p[0]} of ${p[1]}`),
          el("td", {}, `${(Math.abs(d.scores[h][company]) / d.errors[h][company]).toFixed(1)}× its error`))))));
    }
    if (bear) nodes.push(el("h2", { style: "margin-top:16px" }, "The case against it"),
      el("ul", { style: "margin:6px 0 0;padding-left:18px" }, bear.top.map(([serious, text]) => el("li", {}, serious ? el("b", {}, "Serious: ") : "Watch: ", text, "."))));
    nodes.push(el("h2", { style: "margin-top:16px" }, "Votes"), el("table", {}, el("tbody", {}, t.votes.map((v) => el("tr", {}, el("td", {}, v.name), el("td", {}, `${v.value < 0 ? "−" : ""}${number(v.value, 1)}`),
      el("td", {}, v.vote > 0 ? "▲ Buy" : v.vote < 0 ? "▼ Sell" : "– Neutral"))))));
    fill("tab-analysis", nodes);
  }

  // --- settings --------------------------------------------------------------------
  const s2 = (s) => s.strategy === "S2", stops = (s) => s2(s) && s.exits, trend = (s) => s.strategy !== "S0";
  // [name, label, kind, limits, applies when]. A percentage is typed as 6 and stored as 0.06.
  const FIELDS = [
    ["Strategy", [
      ["strategy", "Strategy", "choice", { S2: "S2: best shares", S1: "S1: trend", S0: "S0: hold" }],
      ["horizon", "Rank by the next", "choice", Object.fromEntries(doc.horizons.map((h) => [h, HORIZON[h]])), s2],
      ["rebalance", "Decide every", "choice", { month: "month-end", week: "week-end", day: "day" }, s2],
      ["cash", "Starting money", "number", [1000, 100000000, 1000]],
      ["start", "First decision", "day"]]],
    ["Shares held", [
      ["n_hold", "How many", "number", [1, 30, 1], s2], ["keep_rank", "Keep while ranked", "number", [1, 50, 1], s2],
      ["max_swaps", "Most new names at once", "number", [1, 30, 1], s2], ["rebalance_band", "Resize when off by", "percent", [0, 100, 5], s2]]],
    ["Exits", [
      ["exits", "Use stops", "switch", null, s2], ["stop_loss", "Stop loss", "percent", [1, 50, 0.5], stops],
      ["trail_start", "Trail after a gain of", "percent", [1, 100, 1], stops], ["trail", "Trailing stop", "percent", [1, 50, 0.5], stops]]],
    ["Safety", [
      ["regime_days", "Trend average, days", "number", [20, 250, 10], trend], ["regime_exposure", "Invested when below it", "percent", [0, 100, 10], s2],
      ["bear_veto", "Skip at this many serious objections (0 is never)", "number", [0, 9, 1], s2], ["safety", "Cut back after big falls", "switch", null, s2]]],
    ["Trading", [
      ["slippage", "Slippage", "percent", [0, 5, 0.05]], ["cost_multiple", "Costs, times normal", "number", [0, 5, 0.5]],
      ["use_limits", "Use limit prices", "switch"], ["limit_stock", "Limit above close", "percent", [0, 10, 0.25], (s) => s2(s) && s.use_limits]]],
  ];
  const same = (a, b) => Object.keys(a).every((k) => k === "end" || k === "start" || a[k] === b[k]);
  const presetName = () => Object.keys(PRESETS).find((n) => same(settings, { ...initial, ...PRESETS[n] })) || "My own settings";

  function change(changes) {
    settings = { ...settings, ...changes };
    if (settings.start > doc.last - 1) settings.start = doc.last - 1;
    if (cursor <= settings.start) cursor = doc.last;
    drawSettings();
    refresh();
  }

  function drawSettings() {
    const name = presetName();
    const control = ([key, label, kind, limits, applies]) => {
      const id = `set-${key}`, off = applies ? !applies(settings) : false, value = settings[key];
      const read = (e) => {
        const raw = Number(e.target.value);
        if (e.target.value === "" || !Number.isFinite(raw)) { drawSettings(); return; }
        const typed = Math.min(Math.max(raw, limits[0]), limits[1]);
        const whole = limits[2] >= 1 && Number.isInteger(limits[2]) && kind === "number";
        change({ [key]: kind === "percent" ? +(typed / 100).toFixed(6) : whole ? Math.round(typed) : typed });
      };
      let input;
      if (kind === "choice") input = el("select", { id, disabled: off, onchange: (e) => change({ [key]: e.target.value }) },
        Object.entries(limits).map(([v, t]) => el("option", { value: v, selected: v === value }, t)));
      else if (kind === "day") input = el("select", { id, disabled: off, onchange: (e) => change({ [key]: Number(e.target.value) }) },
        doc.decisions.filter((d) => d.row < doc.last).map((d) => el("option", { value: d.row, selected: d.row === value }, day(d.row, true))));
      else if (kind === "switch") input = el("input", { id, type: "checkbox", checked: value, disabled: off, onchange: (e) => change({ [key]: e.target.checked }) });
      else input = el("input", { id, type: "number", min: limits[0], max: limits[1], step: limits[2], disabled: off,
                                 value: kind === "percent" ? +(value * 100).toFixed(4) : value, onchange: read });
      return el("div", { class: `row ${off ? "off" : ""}` }, el("label", { for: id }, label), input, kind === "percent" ? el("span", { class: "unit" }, "%") : null);
    };
    const changed = !Object.values(PRESETS).slice(0, 3).some((p) => same(settings, { ...initial, ...p }));
    fill("tab-settings",
      el("div", { class: "row tall" }, el("label", { for: "preset" }, "Start from"), el("select", { id: "preset", onchange: (e) => PRESETS[e.target.value] && change({ ...initial, ...PRESETS[e.target.value], start: settings.start }) },
        [...Object.keys(PRESETS), ...(name in PRESETS ? [] : [name])].map((n) => el("option", { value: n, selected: n === name }, n)))),
      changed ? el("p", { class: "warn" }, "These are not the plan's settings. Doing better in this one month is not a reason to switch. Test a change on 2015 to 2021 with “quant research trial”.") : null,
      FIELDS.map(([title, rows]) => el("fieldset", {}, el("legend", {}, title), rows.map(control))),
      el("div", { class: "two" }, el("button", { type: "button", onclick: () => change({ ...initial }) }, "Reset"),
        el("button", { type: "button", onclick: copyCommand }, "Copy as command")),
      el("p", { class: "hint", id: "copied", style: "margin-top:6px", role: "status" }));
  }

  /** The same settings, written for the Python program. */
  function command() {
    const names = { n_hold: "portfolio.n_hold", keep_rank: "portfolio.keep_rank", max_swaps: "portfolio.max_swaps", rebalance_band: "portfolio.rebalance_band",
      regime_days: "portfolio.regime_days", regime_exposure: "portfolio.regime_exposure", exits: "exits.enabled", stop_loss: "exits.stop_loss",
      trail_start: "exits.trail_start", trail: "exits.trail", slippage: "fills.slippage", use_limits: "fills.use_limits", limit_stock: "fills.limit_stock",
      bear_veto: "desk.bear_veto", safety: "safety.enabled", rebalance: "portfolio.decide" };
    const parts = Object.keys(names).filter((k) => settings[k] !== base[k]).map((k) => `--set ${names[k]}=${settings[k]}`);
    return `quant research trial --proposal P008 --what "describe the change" ${parts.join(" ")}`.trim();
  }
  async function copyCommand() {
    const text = command(), tell = (m) => { $("copied").textContent = m; };
    if (!text.includes("--set")) { tell("Nothing to test: no setting that “quant research trial” can change differs from the plan."); return; }
    try { await navigator.clipboard.writeText(text); tell("Copied. It tests these settings on 2015 to 2021 and logs the result. S0 and S1 can't be tested this way."); }
    catch { tell(text); }
  }

  // --- the longer picture ------------------------------------------------------------
  function drawLong() {
    const dev = doc.development, names = { S2: ["S2, ten shares", "--ink"], S1: ["S1, trend", "--c2"], S0: ["S0, hold NIFTYBEES", "--c1"] };
    if (!dev) { document.querySelector('[aria-label="Five year comparison"]').hidden = true; return; }
    if (drawLong.chart) drawLong.chart.remove();
    $("long").replaceChildren();
    const c = drawLong.chart = LC.createChart($("long"), options());
    for (const [k, [title, color]] of Object.entries(names))
      c.addSeries(LC.LineSeries, { color: css(color), lineWidth: 2, title: k, priceLineVisible: false, priceFormat: { type: "custom", minMove: 1, formatter: (v) => rupees(v) } })
        .setData(dev.days.map((time, i) => ({ time, value: dev.runs[k].values[i] })));
    c.timeScale().fitContent();
    const years = (new Date(dev.days[dev.days.length - 1]) - new Date(dev.days[0])) / 31557600000;
    fill("long-table", el("thead", {}, el("tr", {}, ["Strategy", "A year", "Worst fall", `${rupees(dev.cash)} became`].map((h) => el("th", {}, h)))),
      el("tbody", {}, Object.entries(names).map(([k, [title, color]]) => { const r = dev.runs[k], end = r.values[r.values.length - 1];
        return el("tr", {}, el("td", {}, el("i", { class: "swatch", style: `background:var(${color});margin-right:7px;vertical-align:3px` }), title),
          el("td", {}, percent((end / dev.cash) ** (1 / years) - 1)), el("td", {}, `−${(r.worst_fall * 100).toFixed(0)}%`), el("td", {}, rupees(end))); })));
    const top = (f) => Object.keys(names).sort((a, b) => f(dev.runs[b]) - f(dev.runs[a]))[0];
    const most = top((r) => r.values[r.values.length - 1]), deepest = top((r) => r.worst_fall);
    $("long-hint").textContent = `The plan's own settings on the years used to build the model. Changing a setting above does not change this. ${names[most][0]}, made the most${most === deepest ? ", and also fell the most" : `; ${names[deepest][0]}, fell the most`}.`;
  }

  // --- replay ----------------------------------------------------------------------
  function show(row) {
    cursor = Math.min(Math.max(row, settings.start + 1), doc.last);
    refresh(true);
  }
  function stop() { clearInterval(timer); timer = null; $("play").textContent = "Play"; }
  function play() {
    if (timer) { stop(); return; }
    if (cursor >= doc.last) show(settings.start + 1);
    $("play").textContent = "Pause";
    timer = setInterval(() => { if (cursor >= doc.last) stop(); else show(cursor + 1); }, Number($("speed").value));
  }

  function story() {
    const f = result.fills.filter((x) => x.row === cursor), sold = result.trades.filter((t) => t.sellRow === cursor), parts = [];
    const bought = f.filter((x) => x.qty > 0);
    if (bought.length) parts.push(`Bought ${bought.map((x) => x.cid).join(", ")}.`);
    for (const t of sold) parts.push(`Sold ${t.cid} for ${signed(t.pnl)} (${percent(t.pct)}): ${REASON[t.reason].toLowerCase()}.`);
    const today = result.daily[result.daily.length - 1], before = result.daily[result.daily.length - 2], change = before ? today.equity - before.equity : 0;
    parts.push(`The account ${change >= 0 ? "gained" : "lost"} ${rupees(Math.abs(change))} on the day.`);
    $("story").textContent = `${day(cursor)}: ${parts.join(" ")}`;
  }

  function refresh(keepRange) {
    result = Q.run(prepared, { ...settings, end: cursor });
    const traded = new Set(result.trades.concat(result.open).map((t) => t.cid));
    if (!company || !(traded.has(company) || $("company").dataset.picked)) {
      const best = result.trades.slice().sort((a, b) => Math.abs(b.pnl) - Math.abs(a.pnl))[0] || result.open.slice().sort((a, b) => Math.abs(b.pnl) - Math.abs(a.pnl))[0];
      company = best ? best.cid : ETF;
      keepRange = false;
    }
    const names = Object.keys(doc.bars).sort(), option = (c) => el("option", { value: c, selected: c === company }, c);
    fill("company", el("optgroup", { label: "Traded" }, names.filter((c) => traded.has(c)).map(option)), el("optgroup", { label: "Not traded" }, names.filter((c) => !traded.has(c)).map(option)));
    const range = $("cursor");
    range.min = settings.start + 1; range.max = doc.last; range.value = cursor;
    $("today").textContent = day(cursor, true);
    const n = cursor - settings.start, s = result.stats;
    $("notice").textContent = (doc.made_up ? "DEMO: every company and every price here is made up, so no result means anything. " : "") + `${plural(n, "trading day")} and ${plural(s.trades, "finished trade")}: far too few to show whether a strategy works. Use this to see how it behaves, not to choose settings.`;
    drawTiles(); drawPrices(keepRange === true); drawEquity(); drawBars(); drawTrades2(); drawDesk(); drawAnalysis(); story();
  }

  // --- start -------------------------------------------------------------------------
  function theme(name) {
    document.documentElement.dataset.theme = name;
    $("theme").textContent = name === "dark" ? "Light" : "Dark";
  }
  // simulator.html#strategy=S1&theme=dark&day=2026-12-04&company=TCS opens with those settings.
  const asked = Object.fromEntries(new URLSearchParams(location.hash.slice(1)));
  for (const [k, v] of Object.entries(asked)) {
    if (k === "start") settings.start = Math.max(doc.days.indexOf(v), doc.first);
    else if (typeof initial[k] === "number" && Number.isFinite(Number(v))) settings[k] = Number(v);
    else if (typeof initial[k] === "boolean") settings[k] = v === "true";
    else if (typeof initial[k] === "string") settings[k] = v;
  }
  if (doc.bars[asked.company]) { company = asked.company; $("company").dataset.picked = "1"; }
  if (asked.day) cursor = Math.max(doc.days.indexOf(asked.day), settings.start + 1);
  theme(asked.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
  $("theme").onclick = () => { theme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"); refresh(true); drawLong(); };
  $("subtitle").textContent = doc.made_up ? "Demo of the real engine on 16 invented companies with invented prices. NIFTYBEES here is an invented fund too." : `Real prices for the ${doc.universe.replace("NIFTY", "NIFTY ")}, ${day(doc.first, true)} to ${day(doc.last, true)}, made-up money.`
    + (doc.learned ? ` By then the month model had learned from ${number(doc.learned["1m"].lessons)} trading days, ${pretty(doc.learned["1m"].first, true)} to ${pretty(doc.learned["1m"].newest, true)}. Later days join once their month is over.` : "");
  $("source").textContent = doc.made_up ? `Prices: ${doc.source}. The code and the rules are the real ones. To run it on real prices, follow the README at github.com/aryadubey10/nifty-quant.` : `Prices: ${doc.source}, adjusted for splits and demergers. Scores: model “${doc.model}”, settings ${doc.config_hash}. Days from ${pretty(doc.holdout[0], true)} to ${pretty(doc.holdout[1], true)} are locked for the final exam, so the test can only start after them. Older candles are shown for context only.`;

  const ok = (doc.check || []).map((c) => { const r = Q.run(prepared, { ...base, ...c.settings }); return Math.abs(r.stats.end - c.end) < 0.01 && r.fills.length === c.fills; });
  $("check").textContent = !ok.length ? "Not checked against Python" : ok.every(Boolean) ? "✓ Matches the Python engine" : "✕ Differs from the Python engine";

  fill("overlays", LINES.map(([key, name, color]) => el("label", {}, el("input", { type: "checkbox", checked: shown[key], onchange: (e) => { shown[key] = e.target.checked; drawPrices(true); } }),
    el("i", { class: "swatch", style: `background:var(${color})` }), name)));
  $("company").onchange = (e) => { e.target.dataset.picked = "1"; select(e.target.value); };
  $("fit").onclick = showTestDays;
  $("back").onclick = () => { stop(); show(cursor - 1); };
  $("forward").onclick = () => { stop(); show(cursor + 1); };
  $("play").onclick = play;
  $("speed").onchange = () => { if (timer) { stop(); play(); } };
  $("cursor").oninput = (e) => { stop(); show(Number(e.target.value)); };
  document.addEventListener("keydown", (e) => {
    if (e.target.matches("input, select, button, textarea")) return;
    if (e.key === " ") { e.preventDefault(); play(); }
    if (e.key === "ArrowLeft") { stop(); show(cursor - 1); }
    if (e.key === "ArrowRight") { stop(); show(cursor + 1); }
  });
  for (const tab of document.querySelectorAll("[role=tab]")) tab.onclick = () => {
    for (const t of document.querySelectorAll("[role=tab]")) {
      t.setAttribute("aria-selected", t === tab);
      $(`tab-${t.dataset.tab}`).hidden = t !== tab;
    }
  };
  $("csv").onclick = () => {
    const rows = [["company", "bought", "buy_price", "sold", "sell_price", "shares", "costs", "profit", "profit_pct", "reason"],
      ...result.trades.concat(result.open).map((t) => [t.cid, doc.days[t.buyRow], t.buyPrice.toFixed(2), t.open ? "" : doc.days[t.sellRow], t.sellPrice.toFixed(2), t.qty, t.charges.toFixed(2), t.pnl.toFixed(2), (t.pct * 100).toFixed(2), t.reason])];
    const a = el("a", { href: URL.createObjectURL(new Blob([rows.map((r) => r.join(",")).join("\n") + "\n"], { type: "text/csv" })), download: "simulator_trades.csv" });
    a.click();
    URL.revokeObjectURL(a.href);
  };
  drawSettings();
  refresh();
  drawLong();
})();
