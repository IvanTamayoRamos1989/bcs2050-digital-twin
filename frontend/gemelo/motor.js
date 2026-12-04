/* Motor de planeación La Paz — réplica en JavaScript del SQL v0.1 (motor_sql.py).
   Mismas reglas: F1 compatibilidad, F2/F3 filtros, F4 consolidado, percentil entre candidatas,
   puntaje = Σ peso·indicador / Σ pesos disponibles, umbral, completitud, desempate por nombre de tipo.
   Monte Carlo con PRNG semillado (reproducible en el navegador; no idéntico bit a bit al de BigQuery). */
(function (root) {
  "use strict";
  const TIPOS = ["vivienda", "comercio", "turismo", "equipamiento"];
  const CRIT = ["C1", "C2", "C3", "C4", "C5", "C6", "C7"];
  const X_POR_TIPO = {
    vivienda: ["x1", "x2", "x3", "x4g", "x5d", "x6", "x7"],
    comercio: ["x1", "x2", "x3", "x4g", "x5d", "x6", "x7"],
    turismo: ["x1", "x2", "x3", "x4t", "x5d", "x6", "x7"],
    equipamiento: ["x1", "x2", "x3", "x4g", "x5e", "x6", "x7"],
  };
  const DESARROLLO = new Set(TIPOS);

  // PERCENT_RANK de BigQuery: (rango-1)/(n-1), empates con el rango menor; n=1 -> 0.
  function percentRank(vals, idx, invertir) {
    const pares = [];
    for (const i of idx) if (vals[i] !== null && vals[i] !== undefined) pares.push([vals[i], i]);
    const out = new Map();
    const n = pares.length;
    if (!n) return out;
    pares.sort((a, b) => a[0] - b[0]);
    let rango = 0;
    for (let j = 0; j < n; j++) {
      if (j === 0 || pares[j][0] !== pares[j - 1][0]) rango = j;
      const p = n > 1 ? rango / (n - 1) : 0;
      out.set(pares[j][1], invertir ? 1 - p : p);
    }
    return out;
  }

  function normPesos(w) {
    const r = {};
    for (const t of TIPOS) {
      const s = CRIT.reduce((a, c) => a + Math.max(0, +w[t][c] || 0), 0);
      r[t] = CRIT.map((c) => (s > 0 ? Math.max(0, +w[t][c] || 0) / s : 0));
    }
    return r;
  }

  function puntaje(wArr, xs) {
    let num = 0, den = 0;
    for (let i = 0; i < 7; i++) {
      const x = xs[i];
      if (x < 0) continue;
      num += wArr[i] * x;
      den += wArr[i];
    }
    return { s: den > 0 ? num / den : null, k: den };
  }

  // PRNG y muestreo Dirichlet (Marsaglia-Tsang)
  function mulberry32(a) {
    return function () {
      a |= 0; a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  function normal(rnd) {
    let u = 0, v = 0;
    while (u === 0) u = rnd();
    while (v === 0) v = rnd();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  }
  function gamma(k, rnd) {
    if (k < 1) return gamma(k + 1, rnd) * Math.pow(rnd() || 1e-12, 1 / k);
    const d = k - 1 / 3, c = 1 / Math.sqrt(9 * d);
    for (;;) {
      let x, v;
      do { x = normal(rnd); v = 1 + c * x; } while (v <= 0);
      v = v * v * v;
      const u = rnd();
      if (u < 1 - 0.0331 * x * x * x * x) return d * v;
      if (Math.log(u) < 0.5 * x * x + d * (1 - v + Math.log(v))) return d * v;
    }
  }
  function dirichlet(w, alpha, rnd) {
    const g = w.map((wi) => (wi > 0 ? gamma(alpha * wi, rnd) : 0));
    const s = g.reduce((a, b) => a + b, 0);
    return g.map((gi) => (s > 0 ? gi / s : 0));
  }

  /* celdas: arreglo de objetos {h3, zu, f2, f3, n_predios, remanente_predial_m2, n_baldios, c1_remanente_m2,
       c1_frac_baldio, tandeo, d_tanque, d_vial, n_equip, n_ue, n_721, d_playa, pob, d_costa, d_cauce, d_sensible}
     esc: {pesos:{tipo:{C1..C7}}, umbral, completitud_min, compat:{zu:{cat, vivienda, comercio, turismo, equipamiento}},
       mc_corridas, mc_alpha, semilla} */
  function correr(celdas, esc) {
    const N = celdas.length;
    const W = normPesos(esc.pesos);
    const base = new Array(N);
    const cand = [];
    for (let i = 0; i < N; i++) {
      const c = celdas[i];
      const regla = c.zu == null ? null : esc.compat[c.zu];
      const cat = c.zu == null ? "sin_zonificacion" : regla ? regla.cat : "sin_regla_compatibilidad";
      const f4 = c.n_predios > 0 && (c.remanente_predial_m2 || 0) <= 0 && (c.n_baldios || 0) === 0;
      base[i] = { cat, regla, f4 };
      if (cat === "desarrollable" && !c.f2 && !c.f3 && !f4) cand.push(i);
    }
    const col = (k) => celdas.map((c) => (c[k] === undefined ? null : c[k]));
    const pr = {
      rem: percentRank(col("c1_remanente_m2"), cand, false),
      bald: percentRank(col("c1_frac_baldio"), cand, false),
      tandeo: percentRank(col("tandeo"), cand, false),
      tanque: percentRank(col("d_tanque"), cand, true),
      vial: percentRank(col("d_vial"), cand, true),
      equip: percentRank(col("n_equip"), cand, false),
      ue: percentRank(col("n_ue"), cand, false),
      p721: percentRank(col("n_721"), cand, false),
      playa: percentRank(col("d_playa"), cand, true),
      pob: percentRank(col("pob"), cand, false),
      costa: percentRank(col("d_costa"), cand, false),
      cauce: percentRank(col("d_cauce"), cand, false),
      sens: percentRank(col("d_sensible"), cand, false),
    };
    const g = (m, i) => (m.has(i) ? m.get(i) : null);

    const res = new Array(N);
    for (let i = 0; i < N; i++) res[i] = { reco: null, motivo: null };
    const xsCand = new Map();
    for (const i of cand) {
      const pRem = g(pr.rem, i), pBald = g(pr.bald, i), pT = g(pr.tandeo, i), pK = g(pr.tanque, i);
      const pEq = g(pr.equip, i), pPob = g(pr.pob, i);
      const x = {
        x1: pRem == null ? -1 : pBald == null ? pRem : (pRem + pBald) / 2,
        x2: pT == null && pK == null ? -1 : pT == null ? pK : pK == null ? pT : (pT + pK) / 2,
        x3: (g(pr.vial, i) + pEq) / 2,
        x4g: g(pr.ue, i),
        x4t: (g(pr.p721, i) + g(pr.playa, i)) / 2,
        x5d: pPob,
        x5e: (pPob + (1 - pEq)) / 2,
        x6: (g(pr.costa, i) + g(pr.cauce, i)) / 2,
        x7: g(pr.sens, i),
      };
      xsCand.set(i, x);
      const r = base[i].regla;
      const tipos = [];
      for (const t of TIPOS) {
        if (!r[t]) continue;
        const xs = X_POR_TIPO[t].map((k) => x[k]);
        const p = puntaje(W[t], xs);
        if (p.s !== null) tipos.push({ tipo: t, s: p.s, k: p.k, xs });
      }
      tipos.sort((a, b) => b.s - a.s || (a.tipo < b.tipo ? -1 : 1));
      res[i].tipos = tipos;
    }

    for (let i = 0; i < N; i++) {
      const c = celdas[i], b = base[i], r = res[i];
      const top = r.tipos && r.tipos[0];
      if (c.f2 || c.f3) { r.reco = "conservacion"; r.motivo = c.f2 ? "F2 área protegida" : "F3 ecosistema crítico"; }
      else if (b.cat === "sin_zonificacion") { r.reco = "sin_zonificacion"; r.motivo = "sin zonificación"; }
      else if (b.cat === "restrictiva") { r.reco = "conservacion"; r.motivo = "F1 norma restrictiva"; }
      else if (b.cat === "vialidad" || b.cat === "agropecuario") { r.reco = b.cat; r.motivo = "F1 uso fuera de los tipos"; }
      else if (b.cat === "sin_regla_compatibilidad") { r.reco = b.cat; r.motivo = "F1 zona sin regla"; }
      else if (b.f4) { r.reco = "consolidado"; r.motivo = "F4 consolidado"; }
      else if (!top || top.k < esc.completitud_min) { r.reco = "datos_insuficientes"; r.motivo = "completitud baja"; }
      else if (top.s < esc.umbral) { r.reco = "conservacion"; r.motivo = "ningún tipo supera el umbral"; }
      else {
        r.reco = top.tipo; r.motivo = "puntaje más alto";
        r.s = top.s; r.k = top.k;
        r.segundo = r.tipos[1] ? r.tipos[1].tipo : null;
        r.margen = r.tipos[1] ? top.s - r.tipos[1].s : null;
        const w = W[top.tipo];
        r.aportes = CRIT.map((cr, j) => ({ criterio: cr, aporte: top.xs[j] < 0 ? null : (w[j] * top.xs[j]) / top.k }))
          .filter((a) => a.aporte !== null).sort((a, b) => b.aporte - a.aporte);
      }
    }

    // Robustez: fracción de corridas en que gana el tipo recomendado (solo si hay rival)
    const n = esc.mc_corridas || 0;
    if (n > 0) {
      const rnd = mulberry32(esc.semilla || 20261203);
      const corridas = [];
      for (let k = 0; k < n; k++) {
        const wk = {};
        for (const t of TIPOS) wk[t] = dirichlet(W[t], esc.mc_alpha || 50, rnd);
        corridas.push(wk);
      }
      for (const i of cand) {
        const r = res[i];
        if (!DESARROLLO.has(r.reco) || r.tipos.length < 2) continue;
        let gana = 0;
        for (const wk of corridas) {
          let best = null, bs = -Infinity;
          for (const tt of r.tipos) {
            const s = puntaje(wk[tt.tipo], tt.xs).s;
            if (s > bs || (s === bs && tt.tipo < best)) { bs = s; best = tt.tipo; }
          }
          if (best === r.reco) gana++;
        }
        r.robustez = gana / n;
      }
    }
    return { res, n_candidatas: cand.length, pesos_norm: W };
  }

  function resumen(res) {
    const m = {};
    for (const r of res) m[r.reco] = (m[r.reco] || 0) + 1;
    return m;
  }

  const api = { TIPOS, CRIT, correr, resumen, percentRank, normPesos };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.Motor = api;
})(this);
