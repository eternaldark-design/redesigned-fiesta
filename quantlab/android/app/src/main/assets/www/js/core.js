/*
 * quantlab core (JavaScript): port del motor de backtest de Python para UN activo.
 *
 * Debe reproducir exactamente a src/quantlab/backtest/engine.py, costs.py, metrics.py
 * y a las estrategias ma_cross / spectral_interference / always_long.
 * La prueba android/tests/core.test.js lo compara con resultados "golden" de Python.
 *
 * Convención (sin look-ahead): la señal del cierre de t se mantiene durante el
 * retorno de t+1 (execution_lag = 1).
 */
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.QCore = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const PPY = 365;

  // Presets de costos: SUPUESTOS ilustrativos, iguales a COST_PRESETS de Python.
  const COST_PRESETS = {
    flat_phase1: { label: "Fijo fase 1 (10 + 10 bps)", commission_bps: 10, half_spread_bps: 10, vol_slippage_coef: 0, min_fee_usd: 0, asset_half_spread_bps: {} },
    global_exchange_taker: { label: "Exchange internacional (taker)", commission_bps: 10, half_spread_bps: 5, vol_slippage_coef: 0.03, min_fee_usd: 0, asset_half_spread_bps: { "BTC-USD": 1, "ETH-USD": 2 } },
    local_broker_retail: { label: "App/bróker minorista (spread ~1 %)", commission_bps: 50, half_spread_bps: 50, vol_slippage_coef: 0.05, min_fee_usd: 1, asset_half_spread_bps: {} },
  };
  const DEFAULT_DAILY_VOL = 0.05;

  // ------------------------------------------------------------------ utilidades
  function returns(p) {
    const r = new Array(p.length).fill(0);
    for (let t = 1; t < p.length; t++) r[t] = p[t] / p[t - 1] - 1;
    return r;
  }
  // Retornos con NaN en t=0 (como pct_change antes de fillna)
  function returnsNaN(p) {
    const r = returns(p);
    r[0] = NaN;
    return r;
  }
  function rollingMean(x, w) {
    const out = new Array(x.length).fill(NaN);
    for (let t = w - 1; t < x.length; t++) {
      let s = 0, ok = true;
      for (let i = t - w + 1; i <= t; i++) { if (!Number.isFinite(x[i])) { ok = false; break; } s += x[i]; }
      if (ok) out[t] = s / w;
    }
    return out;
  }
  function rollingStd(x, w) {
    const out = new Array(x.length).fill(NaN);
    for (let t = w - 1; t < x.length; t++) {
      let s = 0, ok = true;
      for (let i = t - w + 1; i <= t; i++) { if (!Number.isFinite(x[i])) { ok = false; break; } s += x[i]; }
      if (!ok) continue;
      const m = s / w;
      let v = 0;
      for (let i = t - w + 1; i <= t; i++) v += (x[i] - m) * (x[i] - m);
      out[t] = Math.sqrt(v / (w - 1));
    }
    return out;
  }
  function mean(a) { let s = 0; for (const v of a) s += v; return s / a.length; }
  function std(a) { const m = mean(a); let v = 0; for (const x of a) v += (x - m) * (x - m); return Math.sqrt(v / (a.length - 1)); }

  // ------------------------------------------------------------------ estrategias
  function maCross(p, { fast = 20, slow = 100 }) {
    if (fast >= slow) throw new Error("fast debe ser menor que slow");
    const f = rollingMean(p, fast), s = rollingMean(p, slow);
    return p.map((_, t) => (Number.isFinite(s[t]) && f[t] > s[t] ? 1 : 0));
  }

  /* Interferencia espectral: ver docs/modelos_cuanticos.md
   * x = ln P − EMA_L(ln P); c_k(t) = λ c_k(t−1) + (1−λ) x(t) e^{−iω t}; a_k = 2 c_k e^{iω t}
   * V = |Σa|² / (K Σ|a|²); Δx̂ = Re Σ a_k (e^{iω} − 1); z = Δx̂ / RMS_móvil(Δx̂) */
  function spectralDecompose(p, prm) {
    const { periods = [10, 20, 40], memory = 2.0, trend_span = 60, norm_window = 60 } = prm;
    const n = p.length, K = periods.length;
    const alpha = 2 / (trend_span + 1);
    const x = new Array(n);
    let ema = Math.log(p[0]);
    for (let t = 0; t < n; t++) {
      const lp = Math.log(p[t]);
      if (t > 0) ema = alpha * lp + (1 - alpha) * ema;
      x[t] = lp - ema;
    }
    const psiRe = new Array(n).fill(0), psiIm = new Array(n).fill(0), inten = new Array(n).fill(0), dx = new Array(n).fill(0);
    for (const T of periods) {
      const w = (2 * Math.PI) / T, lam = Math.exp(-1 / (memory * T));
      const cw = Math.cos(w) - 1, sw = Math.sin(w);
      let cRe = 0, cIm = 0;
      for (let t = 0; t < n; t++) {
        const ct = Math.cos(w * t), st = Math.sin(w * t);
        // z = x e^{-iωt}
        cRe = lam * cRe + (1 - lam) * x[t] * ct;
        cIm = lam * cIm - (1 - lam) * x[t] * st;
        // a = 2 c e^{iωt}
        const aRe = 2 * (cRe * ct - cIm * st), aIm = 2 * (cRe * st + cIm * ct);
        psiRe[t] += aRe; psiIm[t] += aIm;
        inten[t] += aRe * aRe + aIm * aIm;
        dx[t] += aRe * cw - aIm * sw; // Re[a (e^{iω} − 1)]
      }
    }
    const vis = inten.map((s, t) => (s > 0 ? (psiRe[t] ** 2 + psiIm[t] ** 2) / (K * s) : 0));
    const ms = rollingMean(dx.map((v) => v * v), norm_window);
    const z = dx.map((v, t) => v / Math.sqrt(ms[t]));
    return { x, psi: psiRe, dx, visibility: vis, z };
  }

  function spectral(p, prm) {
    const { periods = [10, 20, 40], trend_span = 60, norm_window = 60, entry_threshold = 0, min_coherence = 0, trend_filter = false } = prm;
    if (periods.some((T) => T <= 2)) throw new Error("Los periodos deben ser > 2 barras");
    const warmup = Math.floor(Math.max(trend_span, norm_window, 2 * Math.max(...periods)));
    const n = p.length;
    const sig = new Array(n).fill(0);
    if (n <= warmup) return sig;
    const d = spectralDecompose(p, prm);
    for (let t = warmup; t < n; t++) {
      let ok = d.z[t] > entry_threshold && d.visibility[t] >= min_coherence;
      if (trend_filter) ok = ok && d.x[t] > 0;
      sig[t] = ok ? 1 : 0;
    }
    return sig;
  }

  function alwaysLong(p) { return p.map(() => 1); }

  const STRATEGIES = { ma_cross: maCross, spectral: spectral, always_long: alwaysLong };

  // ------------------------------------------------------------------ motor
  function defaultConfig() {
    return { initial_capital: 10000, commission_bps: 10, slippage_bps: 10, target_vol: 0.4, vol_lookback: 30,
             max_leverage: 1.0, sizing: "vol_target", cost_model: null };
  }

  function targetWeights(sig, p, cfg) {
    const n = p.length;
    if (cfg.sizing === "none") return sig.map((s) => Math.min(Math.max(s, 0), 1));
    const vol = rollingStd(returnsNaN(p), cfg.vol_lookback).map((v) => v * Math.sqrt(PPY));
    const w = new Array(n);
    for (let t = 0; t < n; t++) {
      const s = Math.min(Math.max(sig[t], 0), 1);
      const scale = Math.min(cfg.target_vol / vol[t], cfg.max_leverage);
      const v = s * scale;
      w[t] = Number.isFinite(v) ? v : 0;
    }
    return w.map((v) => Math.min(v, 1)); // tope de exposición bruta = 1
  }

  function costRates(p, cfg, asset) {
    const n = p.length;
    const cm = cfg.cost_model ? COST_PRESETS[cfg.cost_model] : null;
    if (!cm) return new Array(n).fill((cfg.commission_bps + cfg.slippage_bps) / 1e4);
    const sd = rollingStd(returnsNaN(p), cfg.vol_lookback);
    const hs = asset in cm.asset_half_spread_bps ? cm.asset_half_spread_bps[asset] : cm.half_spread_bps;
    const out = new Array(n);
    for (let t = 0; t < n; t++) {
      let sigma = t > 0 ? sd[t - 1] : NaN; // shift(1): solo pasado
      if (!Number.isFinite(sigma)) sigma = DEFAULT_DAILY_VOL;
      out[t] = (cm.commission_bps + hs + cm.vol_slippage_coef * sigma * 1e4) / 1e4;
    }
    return out;
  }

  function runBacktest(p, sig, cfg, asset) {
    cfg = Object.assign(defaultConfig(), cfg || {});
    const n = p.length;
    const r = returns(p);
    const target = targetWeights(sig, p, cfg);
    const held = new Array(n).fill(0);
    for (let t = 1; t < n; t++) held[t] = target[t - 1];
    const gross = held.map((h, t) => h * r[t]);
    const trade = new Array(n).fill(0);
    let prevDrift = 0;
    for (let t = 0; t < n; t++) {
      trade[t] = held[t] - prevDrift;
      const denom = 1 + gross[t];
      prevDrift = denom !== 0 ? (held[t] * (1 + r[t])) / denom : 0;
    }
    const rates = costRates(p, cfg, asset);
    const cm = cfg.cost_model ? COST_PRESETS[cfg.cost_model] : null;
    const minFee = cm ? cm.min_fee_usd : 0;
    const commRate = cm ? cm.commission_bps / 1e4 : 0;
    const costs = new Array(n), net = new Array(n), equity = new Array(n);
    if (minFee <= 0) {
      let eq = cfg.initial_capital;
      for (let t = 0; t < n; t++) {
        costs[t] = Math.abs(trade[t]) * rates[t];
        net[t] = gross[t] - costs[t];
        eq = eq * (1 + net[t]);
        equity[t] = eq;
      }
    } else {
      let prev = cfg.initial_capital;
      for (let t = 0; t < n; t++) {
        const traded = Math.abs(trade[t]) > 1e-9;
        let usd = 0;
        if (traded) {
          const commUsd = Math.max(Math.abs(trade[t]) * commRate * prev, minFee);
          usd = commUsd + (Math.abs(trade[t]) * rates[t] - Math.abs(trade[t]) * commRate) * prev;
        }
        costs[t] = prev > 0 ? usd / prev : 0;
        net[t] = gross[t] - costs[t];
        prev = Math.max(prev * (1 + net[t]), 0);
        equity[t] = prev;
      }
    }
    const trades = [];
    for (let t = 0; t < n; t++) if (Math.abs(trade[t]) > 1e-9) trades.push({ t, delta: trade[t], price: p[t > 0 ? t - 1 : 0], weight: held[t] });
    return { returns: net, gross, equity, weights: held, target, trade, costs, trades };
  }

  function buyAndHold(p, cfg, asset) {
    cfg = Object.assign(defaultConfig(), cfg || {});
    const cm = cfg.cost_model ? COST_PRESETS[cfg.cost_model] : null;
    let entry;
    if (cm) {
      const hs = asset in cm.asset_half_spread_bps ? cm.asset_half_spread_bps[asset] : cm.half_spread_bps;
      const rate = (cm.commission_bps + hs) / 1e4;
      entry = rate * cfg.initial_capital + Math.max(0, cm.min_fee_usd - (cm.commission_bps / 1e4) * cfg.initial_capital);
    } else entry = ((cfg.commission_bps + cfg.slippage_bps) / 1e4) * cfg.initial_capital;
    const units = (cfg.initial_capital - entry) / p[0];
    const equity = p.map((v) => units * v);
    // El costo de entrada aparece en el primer retorno (igual que en Python)
    const ret = equity.map((e, t) => (t === 0 ? e / cfg.initial_capital - 1 : e / equity[t - 1] - 1));
    const weights = p.map((_, t) => (t === 0 ? 0 : 1));
    const costs = p.map((_, t) => (t === 0 ? entry / cfg.initial_capital : 0));
    return { returns: ret, equity, weights, costs, trades: [{ t: 0, delta: 1, price: p[0], weight: 1 }] };
  }

  // ------------------------------------------------------------------ métricas
  function drawdown(eq) {
    let peak = -Infinity;
    return eq.map((v) => { peak = Math.max(peak, v); return v / peak - 1; });
  }

  function metrics(res, from = 0, to = null) {
    to = to === null ? res.returns.length - 1 : to;
    const r = res.returns.slice(from, to + 1);
    const n = r.length;
    if (n < 2) return { n_bars: n };
    let eq = 1;
    const curve = r.map((x) => (eq *= 1 + x));
    const years = n / PPY;
    const total = curve[n - 1] - 1;
    const cagr = curve[n - 1] > 0 ? Math.pow(curve[n - 1], 1 / years) - 1 : -1;
    const sd = std(r);
    const sharpe = sd > 0 ? (mean(r) / sd) * Math.sqrt(PPY) : 0;
    const mdd = Math.min(...drawdown(curve));
    const w = res.weights.slice(from, to + 1);
    const nTrades = res.trades.filter((tr) => tr.t >= from && tr.t <= to).length;
    const costSum = res.costs.slice(from, to + 1).reduce((a, b) => a + b, 0);
    return {
      total_return: total, cagr, ann_vol: sd * Math.sqrt(PPY), sharpe, max_drawdown: mdd,
      n_trades: nTrades, exposure_time: w.filter((x) => Math.abs(x) > 1e-9).length / n,
      avg_exposure: mean(w.map(Math.abs)), cost_drag_annual: costSum / years, years, n_bars: n,
    };
  }

  // ------------------------------------------------------------------ indicadores técnicos
  const sma = (x, w) => rollingMean(x, w);
  // EMA con adjust=False (igual que pandas): e0 = x0; e_t = α x_t + (1 − α) e_{t−1}, α = 2/(span+1)
  function ema(x, span) {
    const a = 2 / (span + 1), out = new Array(x.length);
    let e = x[0];
    for (let t = 0; t < x.length; t++) { e = t ? a * x[t] + (1 - a) * e : x[0]; out[t] = e; }
    return out;
  }
  // RSI de Wilder (media exponencial con α = 1/n), primer valor cuando hay n cambios
  function rsi(close, n = 14) {
    const out = new Array(close.length).fill(NaN);
    const a = 1 / n;
    let g = 0, l = 0;
    for (let t = 1; t < close.length; t++) {
      const d = close[t] - close[t - 1];
      const up = Math.max(d, 0), dn = Math.max(-d, 0);
      if (t === 1) { g = up; l = dn; } else { g = (1 - a) * g + a * up; l = (1 - a) * l + a * dn; }
      if (t >= n) out[t] = l === 0 ? (g === 0 ? NaN : 100) : 100 - 100 / (1 + g / l);
    }
    return out;
  }
  // Agrupa velas diarias en semanas (lunes a domingo) o meses; la fecha es el primer día disponible del período
  function toPeriod(dates, o, h, l, c, v, kind = "W") {
    const P = { dates: [], o: [], h: [], l: [], c: [], v: [], idx: [] };
    let key = null;
    for (let i = 0; i < dates.length; i++) {
      let k;
      if (kind === "M") k = dates[i].slice(0, 7);
      else { const d = new Date(dates[i] + "T00:00:00Z"); k = new Date(d.getTime() - ((d.getUTCDay() + 6) % 7) * 864e5).toISOString().slice(0, 10); }
      if (k !== key) {
        key = k;
        P.dates.push(dates[i]); P.o.push(o[i]); P.h.push(h[i]); P.l.push(l[i]); P.c.push(c[i]); P.v.push(v[i]); P.idx.push(i);
      } else {
        const j = P.dates.length - 1;
        P.h[j] = Math.max(P.h[j], h[i]); P.l[j] = Math.min(P.l[j], l[i]); P.c[j] = c[i]; P.v[j] += v[i]; P.idx[j] = i;
      }
    }
    return P;
  }
  const toWeekly = (dates, o, h, l, c, v) => toPeriod(dates, o, h, l, c, v, "W");

  // Bandas de Bollinger: media de n ± k desviaciones estándar (poblacional, como en las plataformas de gráficos)
  function bollinger(x, n = 20, k = 2) {
    const m = rollingMean(x, n), up = new Array(x.length).fill(NaN), lo = new Array(x.length).fill(NaN);
    for (let t = n - 1; t < x.length; t++) {
      let v = 0; for (let i = t - n + 1; i <= t; i++) v += (x[i] - m[t]) ** 2;
      const sd = Math.sqrt(v / n);
      up[t] = m[t] + k * sd; lo[t] = m[t] - k * sd;
    }
    return { mid: m, upper: up, lower: lo };
  }
  // MACD: EMA(12) − EMA(26), señal = EMA(9) del MACD, histograma = diferencia
  function macd(x, fast = 12, slow = 26, sig = 9) {
    const f = ema(x, fast), s = ema(x, slow);
    const line = x.map((_, t) => f[t] - s[t]);
    const signal = ema(line, sig);
    return { macd: line, signal, hist: line.map((v, t) => v - signal[t]) };
  }
  // Velas Heikin Ashi (suavizadas): solo para visualizar, nunca para calcular resultados
  function heikinAshi(o, h, l, c) {
    const n = c.length, O = new Array(n), C = new Array(n), H = new Array(n), L = new Array(n);
    for (let t = 0; t < n; t++) {
      C[t] = (o[t] + h[t] + l[t] + c[t]) / 4;
      O[t] = t ? (O[t - 1] + C[t - 1]) / 2 : (o[0] + c[0]) / 2;
      H[t] = Math.max(h[t], O[t], C[t]); L[t] = Math.min(l[t], O[t], C[t]);
    }
    return { o: O, h: H, l: L, c: C };
  }

  // ------------------------------------------------------------------ QAOA (vector de estado)
  function bitstrings(n) {
    const out = [];
    for (let b = 0; b < 1 << n; b++) { const z = []; for (let i = 0; i < n; i++) z.push((b >> i) & 1); out.push(z); }
    return out;
  }

  function quboCosts(mu, cov, k, q = 1.0) {
    const n = mu.length;
    let maxMu = 0, maxCov = 0;
    for (let i = 0; i < n; i++) { maxMu = Math.max(maxMu, Math.abs(mu[i])); for (let j = 0; j < n; j++) maxCov = Math.max(maxCov, Math.abs(cov[i][j])); }
    const P = 2 * (maxMu + q * maxCov) + 1e-9;
    return bitstrings(n).map((z) => {
      let v = 0, ret = 0, cnt = 0;
      for (let i = 0; i < n; i++) { if (!z[i]) continue; cnt++; ret += mu[i]; for (let j = 0; j < n; j++) if (z[j]) v += cov[i][j]; }
      return (q * v) / (k * k) - ret / k + P * (cnt - k) * (cnt - k);
    });
  }

  // Estado QAOA de profundidad p: Π e^{-iβ Σ X} e^{-iγ C} |+>^n  (costos normalizados a [0, 1])
  function qaoaState(gammas, betas, cn, n) {
    const N = 1 << n;
    let re = new Float64Array(N).fill(1 / Math.sqrt(N)), im = new Float64Array(N);
    for (let l = 0; l < gammas.length; l++) {
      for (let b = 0; b < N; b++) {
        const a = -gammas[l] * cn[b], c = Math.cos(a), s = Math.sin(a);
        const r0 = re[b], i0 = im[b];
        re[b] = r0 * c - i0 * s; im[b] = r0 * s + i0 * c;
      }
      const cb = Math.cos(betas[l]), sb = Math.sin(betas[l]);
      for (let q = 0; q < n; q++) {
        const bit = 1 << q;
        for (let b = 0; b < N; b++) {
          if (b & bit) continue;
          const b1 = b | bit;
          const r0 = re[b], i0 = im[b], r1 = re[b1], i1 = im[b1];
          // [[c, -i s], [-i s, c]]
          re[b] = cb * r0 + sb * i1; im[b] = cb * i0 - sb * r1;
          re[b1] = sb * i0 + cb * r1; im[b1] = -sb * r0 + cb * i1;
        }
      }
    }
    const prob = new Float64Array(N);
    for (let b = 0; b < N; b++) prob[b] = re[b] * re[b] + im[b] * im[b];
    return prob;
  }

  // QAOA p=1 con búsqueda en grilla (γ, β): determinista y suficiente para N <= 10
  function qaoaP1(costs, n, grid = 40) {
    let lo = Infinity, hi = -Infinity;
    for (const c of costs) { lo = Math.min(lo, c); hi = Math.max(hi, c); }
    const cn = costs.map((c) => (hi > lo ? (c - lo) / (hi - lo) : 0));
    let best = null;
    for (let i = 0; i < grid; i++) for (let j = 0; j < grid; j++) {
      const g = ((i + 0.5) / grid) * 2 * Math.PI, b = ((j + 0.5) / grid) * Math.PI;
      const prob = qaoaState([g], [b], cn, n);
      let e = 0; for (let k = 0; k < prob.length; k++) e += prob[k] * cn[k];
      if (!best || e < best.energy) best = { energy: e, gamma: g, beta: b, prob };
    }
    return best;
  }

  return { PPY, COST_PRESETS, STRATEGIES, returns, rollingMean, rollingStd, maCross, spectral, spectralDecompose,
           alwaysLong, runBacktest, sma, ema, rsi, toWeekly, toPeriod, bollinger, macd, heikinAshi, buyAndHold, metrics, drawdown, quboCosts, qaoaState, qaoaP1, bitstrings, mean, std };
});
