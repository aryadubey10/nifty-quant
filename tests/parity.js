// Runs sim/engine.js with each settings object it is given and prints the results as JSON.
const fs = require("fs");
const engine = require("../sim/engine.js");
const { doc, cases } = JSON.parse(fs.readFileSync(process.argv[2], "utf8"));
const prepared = engine.prepare(doc);
const out = cases.map((changes) => {
  const r = engine.run(prepared, { ...engine.defaults(doc), ...changes });
  return { equity: r.daily.map((d) => d.equity), fills: r.fills, trades: r.trades, open: r.open,
           skipped: r.skipped.map((s) => [s.row, s.cid]), stats: r.stats };
});
const etf = doc.bars[doc.etf][engine.C];
console.log(JSON.stringify({ runs: out, rsi: engine.rsiLine(etf), sma: engine.smaLine(etf, 20), ema: engine.emaLine(etf, 20),
  macd: engine.macdLines(etf), bands: engine.bollinger(etf), technicals: engine.technicals(doc.bars[doc.etf], etf.length - 1) }));
