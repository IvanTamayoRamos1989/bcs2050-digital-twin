"""Generador del SQL del motor de planeación La Paz (v0.1).

Lee framework/planeacion_lapaz_v0.1.yaml y framework/compatibilidad_zona_tipo.csv y produce:
  - el script de BigQuery que crea las tablas gold del piloto (modo "prod"), o
  - una consulta de solo lectura que devuelve un resumen (modo "test").
Cambiar pesos, umbrales o compatibilidades = editar los archivos de framework/ y volver a correr.
"""
from __future__ import annotations

import csv
import hashlib
import pathlib

import yaml

AQUI = pathlib.Path(__file__).resolve().parent
LAPAZ = AQUI.parent
TIPOS = ["vivienda", "comercio", "turismo", "equipamiento"]
CRIT = ["C1", "C2", "C3", "C4", "C5", "C6", "C7"]

# Capas de origen por criterio y filtro (layer_id del lake / piloto) para la explicación.
CAPAS = {
    "C1": ["03-003_catastro_predios-depurados_twin_20261201", "03-003_catastro_predios-construccion_twin_20261201",
           "03-003_cartografia_edificios_overture_20261118", "03-003_ordenamiento_zonificacion_lapaz-visor_20261030"],
    "C2": ["03-003_agua_tandeo_lapaz-visor_20261030", "03_agua_tanques-agua_inegi_20261108"],
    "C3": ["03_movilidad_red-vial_inegi_2025", "03_equipamiento_elementos-urbanos_inegi_20261108",
           "03-003_equipamiento_parques_lapaz-visor_20261030", "03_economia_unidades-economicas_inegi_20261027"],
    "C4": ["03_economia_unidades-economicas_inegi_20261027", "03_mar-costa_tipo-costa-playas_osm_20261124"],
    "C5": ["03_poblacion_densidad-manzana_inegi_2020", "03_equipamiento_elementos-urbanos_inegi_20261108"],
    "C6": ["03_mar-costa_tipo-costa-linea-costa_osm_20261124", "03_agua_hidrografia-corrientes-canales_inegi_20261108"],
    "C7": ["03_conservacion_anp_conanp_20261027", "03_conservacion_manglares_semarnat_2020",
           "03_conservacion_humedales_semarnat_2020", "03_conservacion_sitios-prioritarios_semarnat_20261124",
           "03_ordenamiento_ordenamiento-ecologico-uga_gob-bcs_20261027"],
    "F1": ["03-003_ordenamiento_zonificacion_lapaz-visor_20261030"],
    "F2": ["03_conservacion_zonificacion-anp_conanp_20240422", "03_ordenamiento_ordenamiento-ecologico-uga_gob-bcs_20261027"],
    "F3": ["03_conservacion_manglares_semarnat_2020", "03_conservacion_humedales_semarnat_2020",
           "03_conservacion_ramsar_conagua_20261124"],
    "F4": ["03-003_catastro_predios-depurados_twin_20261201"],
}

# Indicador que usa cada tipo en cada criterio (C4 y C5 dependen del tipo).
X_POR_TIPO = {
    "vivienda":     ["x1", "x2", "x3", "x4g", "x5d", "x6", "x7"],
    "comercio":     ["x1", "x2", "x3", "x4g", "x5d", "x6", "x7"],
    "turismo":      ["x1", "x2", "x3", "x4t", "x5d", "x6", "x7"],
    "equipamiento": ["x1", "x2", "x3", "x4g", "x5e", "x6", "x7"],
}


def cargar(framework_yaml: str = "framework/planeacion_lapaz_v0.1.yaml"):
    p_yaml = LAPAZ / framework_yaml
    cfg = yaml.safe_load(p_yaml.read_text(encoding="utf-8"))
    p_csv = LAPAZ / cfg["filtros"]["F1_norma"]["tabla"]
    with p_csv.open(encoding="utf-8") as f:
        compat = list(csv.DictReader(f))
    h = hashlib.sha256()
    for p in (p_yaml, p_csv, AQUI / "sql/01_indicadores.tmpl.sql", pathlib.Path(__file__)):
        h.update(p.read_bytes())
    return cfg, compat, h.hexdigest()


def _q(s: str) -> str:
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _arr(xs):
    return "[" + ", ".join(_q(x) for x in xs) + "]"


def _indicadores(cfg, solo_zonificadas: bool, feat_from: str | None = None) -> str:
    if feat_from:
        return f"feat AS (SELECT * FROM `{feat_from}`)"
    t = (AQUI / "sql/01_indicadores.tmpl.sql").read_text(encoding="utf-8")
    r, tp = cfg["radios_m"], cfg["topes_m"]
    t = t.format(malla=cfg["malla"], r_equip=r["equipamiento"], r_ue=r["unidades_economicas"],
                 r_721=r["alojamiento_721"], r_pob=r["poblacion"], tope_tanque=tp["tanque"], tope_vial=tp["vial"],
                 tope_playa=tp["playa"], tope_costa=tp["costa"], tope_cauce=tp["cauce"], tope_sensible=tp["sensible"])
    if solo_zonificadas:
        t = t.replace("WHERE NOT fuera_municipio", "WHERE NOT fuera_municipio AND zona_uso IS NOT NULL", 1)
    cuerpo = t[t.index("WITH") + len("WITH"):]
    i = cuerpo.rindex("\nSELECT\n  c.*")
    return cuerpo[:i].rstrip().rstrip(",") + ",\nfeat AS (" + cuerpo[i:] + "\n)"


def _score(tipo: str, w: dict, wvar: str | None = None) -> tuple[str, str]:
    """Devuelve (puntaje, completitud) como expresiones SQL. Indicador faltante = -1."""
    num, den = [], []
    for i, (c, x) in enumerate(zip(CRIT, X_POR_TIPO[tipo])):
        wi = f"{wvar}[OFFSET({i})]" if wvar else repr(float(w[c]))
        num.append(f"{wi} * IF({x} < 0, 0, {x})")
        den.append(f"{wi} * IF({x} < 0, 0, 1)")
    d = " + ".join(den)
    return f"SAFE_DIVIDE({' + '.join(num)}, {d})", d


def construir(cfg, compat, huella: str, modo: str = "test", fecha: str = "20261203", version: str = "v01",
              corridas: int | None = None, feat_from: str | None = None) -> str:
    mc = cfg["montecarlo"]
    n_runs = corridas or mc["corridas"]
    alpha = float(mc["dirichlet_concentracion"])
    seed = mc["semilla"]
    umbral, cmin = float(cfg["umbral_recomendacion"]), float(cfg["completitud_minima"])
    pesos = cfg["pesos"]

    filas_compat = ",\n    ".join(
        f"STRUCT({_q(r['zona_uso_normalizado'])} AS zu, {_q(r['categoria'])} AS cat, "
        f"{r['vivienda'] == '1'} AS ok_vivienda, {r['comercio'] == '1'} AS ok_comercio, "
        f"{r['turismo'] == '1'} AS ok_turismo, {r['equipamiento'] == '1'} AS ok_equipamiento)"
        for r in compat)
    filas_w = ",\n    ".join(f"STRUCT({_q(t)} AS tipo, [{', '.join(repr(float(pesos[t][c])) for c in CRIT)}] AS w)"
                             for t in TIPOS)

    sc = {t: _score(t, pesos[t]) for t in TIPOS}
    sc_mc = {t: _score(t, pesos[t], f"w_{t}") for t in TIPOS}

    def pr(col, inv=False):
        e = f"PERCENT_RANK() OVER (PARTITION BY {col} IS NULL ORDER BY {col})"
        e = f"(1 - {e})" if inv else e
        return f"IF({col} IS NULL, NULL, {e})"

    sep = " ,\n    "
    sel_puntajes = sep.join(f"IF(c.ok_{t}, {sc[t][0]}, NULL) AS s_{t}, IF(c.ok_{t}, {sc[t][1]}, NULL) AS k_{t}" for t in TIPOS)
    sel_mc = sep.join(f"IF(p.s_{t} IS NULL, -1, {sc_mc[t][0]}) AS m_{t}" for t in TIPOS)
    capas_sql = ", ".join(f"STRUCT({_q(k)} AS criterio, {_arr(v)} AS capas)" for k, v in CAPAS.items())

    cte = f"""WITH
{_indicadores(cfg, solo_zonificadas=(modo == 'test'), feat_from=feat_from)},
compat AS (
  SELECT * FROM UNNEST([
    {filas_compat}
  ])
),
base AS (
  SELECT f.*,
    CASE WHEN f.zu IS NULL THEN 'sin_zonificacion' ELSE IFNULL(k.cat, 'sin_regla_compatibilidad') END AS cat,
    IFNULL(k.ok_vivienda, FALSE) AS ok_vivienda, IFNULL(k.ok_comercio, FALSE) AS ok_comercio,
    IFNULL(k.ok_turismo, FALSE) AS ok_turismo, IFNULL(k.ok_equipamiento, FALSE) AS ok_equipamiento,
    ARRAY_LENGTH(f.f2_motivos) > 0 AS f2, ARRAY_LENGTH(f.f3_motivos) > 0 AS f3,
    (f.n_predios > 0 AND IFNULL(f.remanente_predial_m2, 0) <= 0 AND IFNULL(f.n_baldios, 0) = 0) AS f4
  FROM feat f LEFT JOIN compat k USING (zu)
),
-- Universo de normalización: celdas desarrollables que pasan F2, F3 y F4
cand AS (SELECT * FROM base WHERE cat = 'desarrollable' AND NOT f2 AND NOT f3 AND NOT f4),
pr AS (
  SELECT h3_r9,
    {pr('c1_remanente_m2')} AS p_rem, {pr('c1_frac_baldio')} AS p_bald,
    {pr('tandeo_dias_semana')} AS p_tandeo, {pr('d_tanque_m', True)} AS p_tanque,
    {pr('d_vial_m', True)} AS p_vial, {pr('n_equip_1200')} AS p_equip,
    {pr('n_ue_500')} AS p_ue, {pr('n_721_1000')} AS p_721, {pr('d_playa_m', True)} AS p_playa,
    {pr('pob_1000')} AS p_pob,
    {pr('d_costa_m')} AS p_costa, {pr('d_cauce_m')} AS p_cauce,
    {pr('d_sensible_m')} AS p_sens
  FROM cand
),
-- Indicadores 0-1 por criterio; -1 = sin dato
ind AS (
  SELECT h3_r9,
    CASE WHEN p_rem IS NULL THEN -1 WHEN p_bald IS NULL THEN p_rem ELSE (p_rem + p_bald) / 2 END AS x1,
    CASE WHEN p_tandeo IS NULL AND p_tanque IS NULL THEN -1 WHEN p_tandeo IS NULL THEN p_tanque
         WHEN p_tanque IS NULL THEN p_tandeo ELSE (p_tandeo + p_tanque) / 2 END AS x2,
    (p_vial + p_equip) / 2 AS x3,
    p_ue AS x4g,
    (p_721 + p_playa) / 2 AS x4t,
    p_pob AS x5d,
    (p_pob + (1 - p_equip)) / 2 AS x5e,
    (p_costa + p_cauce) / 2 AS x6,
    p_sens AS x7
  FROM pr
),
puntajes AS (
  SELECT c.h3_r9, i.* EXCEPT (h3_r9),
    {sel_puntajes}
  FROM cand c JOIN ind i USING (h3_r9)
),
orden AS (
  SELECT p.h3_r9, ARRAY_AGG(STRUCT(t.tipo, t.s, t.k) ORDER BY t.s DESC, t.tipo) AS r
  FROM puntajes p, UNNEST([
      {", ".join(f"STRUCT({_q(t)} AS tipo, p.s_{t} AS s, p.k_{t} AS k)" for t in TIPOS)}
    ]) t
  WHERE t.s IS NOT NULL
  GROUP BY p.h3_r9
),
ranking AS (SELECT p.*, o.r FROM puntajes p JOIN orden o USING (h3_r9)),
reco AS (
  SELECT b.h3_r9, b.h3_r8, b.h3_r7, b.zona_instrumento, b.zona_clave, b.zona_uso, b.cat AS categoria_norma,
    b.f2_motivos, b.f3_motivos, b.f4, b.c1_fuente,
    r.r[SAFE_OFFSET(0)] AS top1, r.r[SAFE_OFFSET(1)] AS top2, r.r AS r_tipos,
    r.* EXCEPT (h3_r9, r),
    CASE
      WHEN b.f2 OR b.f3 THEN 'conservacion'
      WHEN b.cat = 'sin_zonificacion' THEN 'sin_zonificacion'
      WHEN b.cat = 'restrictiva' THEN 'conservacion'
      WHEN b.cat IN ('vialidad', 'agropecuario', 'sin_regla_compatibilidad') THEN b.cat
      WHEN b.f4 THEN 'consolidado'
      WHEN r.r[SAFE_OFFSET(0)].k < {cmin} THEN 'datos_insuficientes'
      WHEN r.r[SAFE_OFFSET(0)].s < {umbral} THEN 'conservacion'
      ELSE r.r[SAFE_OFFSET(0)].tipo
    END AS recomendacion,
    CASE
      WHEN b.f2 THEN 'F2 area protegida'
      WHEN b.f3 THEN 'F3 ecosistema critico'
      WHEN b.cat = 'sin_zonificacion' THEN 'sin instrumento de zonificacion en la celda'
      WHEN b.cat = 'restrictiva' THEN 'F1 norma restrictiva'
      WHEN b.cat IN ('vialidad', 'agropecuario') THEN 'F1 uso fuera de los tipos'
      WHEN b.cat = 'sin_regla_compatibilidad' THEN 'F1 zona sin regla en compatibilidad_zona_tipo.csv'
      WHEN b.f4 THEN 'F4 predio consolidado'
      WHEN r.r[SAFE_OFFSET(0)].k < {cmin} THEN 'completitud < {cmin}'
      WHEN r.r[SAFE_OFFSET(0)].s < {umbral} THEN 'ningun tipo supera el umbral {umbral}'
      ELSE 'puntaje mas alto'
    END AS motivo
  FROM base b LEFT JOIN ranking r USING (h3_r9)
),
-- Monte Carlo: pesos ~ Dirichlet(alpha * w) por tipo y corrida (gamma por Wilson-Hilferty, u ~ hash reproducible)
wbase AS (
  SELECT * FROM UNNEST([
    {filas_w}
  ])
),
u AS (
  SELECT r, b.tipo, i, b.w[OFFSET(i)] AS w0,
    (MOD(ABS(FARM_FINGERPRINT(FORMAT('%s|%d|%s|%d|a', {_q(seed)}, r, b.tipo, i))), 1000000) + 0.5) / 1000000 AS u1,
    (MOD(ABS(FARM_FINGERPRINT(FORMAT('%s|%d|%s|%d|b', {_q(seed)}, r, b.tipo, i))), 1000000) + 0.5) / 1000000 AS u2
  FROM UNNEST(GENERATE_ARRAY(1, {n_runs})) r, wbase b, UNNEST(GENERATE_ARRAY(0, 6)) i
),
gam AS (
  SELECT r, tipo, i,
    IF(w0 = 0, 0, GREATEST(1e-9, ({alpha} * w0) * POW(GREATEST(0, 1 - 1 / (9 * {alpha} * w0)
      + SQRT(-2 * LN(u1)) * COS(2 * ACOS(-1) * u2) * SQRT(1 / (9 * {alpha} * w0))), 3))) AS g
  FROM u
),
wrun AS (
  SELECT r,
    {", ".join(f"ARRAY_AGG(IF(tipo = {_q(t)}, gn, NULL) IGNORE NULLS ORDER BY i) AS w_{t}" for t in TIPOS)}
  FROM (SELECT r, tipo, i, g / SUM(g) OVER (PARTITION BY r, tipo) AS gn FROM gam)
  GROUP BY r
),
mc_celda AS (
  SELECT p.h3_r9, w.r,
    {sel_mc}
  FROM puntajes p
  JOIN (SELECT h3_r9 FROM reco WHERE recomendacion IN ({", ".join(_q(t) for t in TIPOS)})) d USING (h3_r9)
  CROSS JOIN wrun w
),
mc AS (
  SELECT m.h3_r9,
    AVG(IF(CASE GREATEST({", ".join(f"m_{t}" for t in TIPOS)})
      {" ".join(f"WHEN m_{t} THEN {_q(t)}" for t in TIPOS)} END = rc.recomendacion, 1, 0)) AS robustez,
    APPROX_QUANTILES(CASE rc.recomendacion {" ".join(f"WHEN {_q(t)} THEN m_{t}" for t in TIPOS)} END, 20) AS q
  FROM mc_celda m JOIN reco rc USING (h3_r9)
  GROUP BY m.h3_r9
),
capas AS (SELECT * FROM UNNEST([{capas_sql}])),
contrib AS (
  SELECT rc.h3_r9, rc.recomendacion AS tipo, c.criterio, c.ord, c.peso, c.x,
    IF(c.x < 0, NULL, c.peso * c.x / NULLIF(rc.top1.k, 0)) AS aporte,
    IF(c.x < 0, NULL, c.peso / NULLIF(rc.top1.k, 0)) AS peso_reescalado
  FROM reco rc,
  UNNEST(CASE rc.recomendacion
    {" ".join(
        f"WHEN {_q(t)} THEN [" + ", ".join(
            f"STRUCT({_q(c)} AS criterio, {k} AS ord, {float(pesos[t][c])} AS peso, rc.{x} AS x)"
            for k, (c, x) in enumerate(zip(CRIT, X_POR_TIPO[t]))) + "]"
        for t in TIPOS)}
  END) c
  WHERE rc.recomendacion IN ({", ".join(_q(t) for t in TIPOS)})
),
explic AS (
  SELECT h3_r9,
    ARRAY_AGG(STRUCT(criterio, ROUND(aporte, 4) AS aporte) ORDER BY aporte DESC LIMIT 3) AS top3_criterios
  FROM contrib WHERE aporte IS NOT NULL GROUP BY h3_r9
),
final AS (
  SELECT rc.h3_r9, rc.h3_r8, rc.h3_r7,
    rc.recomendacion, rc.motivo,
    IF(rc.recomendacion IN ({", ".join(_q(t) for t in TIPOS)}), ROUND(rc.top1.s - rc.top2.s, 4), NULL) AS margen,
    rc.top2.tipo AS segundo_tipo,
    {", ".join(f"ROUND(rc.s_{t}, 4) AS puntaje_{t}" for t in TIPOS)},
    ROUND(rc.top1.k, 4) AS completitud,
    ARRAY_LENGTH(rc.r_tipos) AS n_tipos_compatibles,
    IF(rc.top2.tipo IS NULL, NULL, ROUND(mc.robustez, 4)) AS robustez,
    ROUND(mc.q[OFFSET(1)], 4) AS puntaje_p05, ROUND(mc.q[OFFSET(19)], 4) AS puntaje_p95,
    e.top3_criterios,
    rc.categoria_norma, rc.zona_instrumento, rc.zona_clave, rc.zona_uso,
    rc.f2_motivos, rc.f3_motivos, rc.f4 AS f4_consolidado, rc.c1_fuente,
    {_q(cfg['version'])} AS framework_version, {_q(huella)} AS framework_sha256
  FROM reco rc LEFT JOIN mc USING (h3_r9) LEFT JOIN explic e USING (h3_r9)
)"""

    if modo == "cte":
        return cte
    if modo == "test":
        return cte + """
SELECT recomendacion, motivo, COUNT(*) AS celdas,
  ROUND(AVG(margen), 3) AS margen_prom, ROUND(AVG(robustez), 3) AS robustez_prom,
  COUNTIF(robustez >= 0.8) AS robustez_alta, ROUND(AVG(completitud), 3) AS completitud_prom
FROM final GROUP BY 1, 2 ORDER BY celdas DESC"""

    raise ValueError("usa construir_prod() para el modo prod")


def construir_prod(cfg, compat, huella: str, fecha: str, version: str) -> dict:
    """Tres sentencias: indicadores crudos (cruces espaciales una sola vez), recomendación y contribuciones."""
    t_ind = f"bcs2050.twin_lapaz.gold_tab__03_003__planeacion__indicadores_h3r9__twin__{fecha}__{version}"
    t_rec = f"bcs2050.twin_lapaz.gold_geo__03_003__planeacion__recomendacion_h3r9__twin__{fecha}__{version}"
    t_con = f"bcs2050.twin_lapaz.gold_tab__03_003__planeacion__contribuciones_h3r9__twin__{fecha}__{version}"
    cab = f"-- Motor de planeación La Paz {cfg['version']} · framework sha256 {huella}\n-- Generado por motor_sql.py; no editar a mano.\n"
    ind = cab + f"CREATE TABLE `{t_ind}`\nCLUSTER BY h3_r9 AS\nWITH\n{_indicadores(cfg, solo_zonificadas=False)}\nSELECT * EXCEPT (pt) FROM feat"
    cte = construir(cfg, compat, huella, modo="cte", feat_from=t_ind)
    rec = cab + f"CREATE TABLE `{t_rec}`\nCLUSTER BY recomendacion, h3_r9 AS\n{cte}\nSELECT f.*, m.geometry\nFROM final f JOIN `{cfg['malla']}` m USING (h3_r9)"
    con = cab + (f"CREATE TABLE `{t_con}`\nCLUSTER BY h3_r9 AS\n{cte}\n"
                 "SELECT c.h3_r9, c.tipo, c.criterio, c.peso, ROUND(c.peso_reescalado, 4) AS peso_reescalado,\n"
                 "  ROUND(IF(c.x < 0, NULL, c.x), 4) AS indicador, ROUND(c.aporte, 4) AS aporte, k.capas,\n"
                 f"  {_q(huella)} AS framework_sha256\nFROM contrib c JOIN capas k USING (criterio)")
    return {"indicadores": (t_ind, ind), "recomendacion": (t_rec, rec), "contribuciones": (t_con, con)}

if __name__ == "__main__":
    import sys
    cfg, compat, huella = cargar()
    modo = sys.argv[1] if len(sys.argv) > 1 else "test"
    corr = int(sys.argv[2]) if len(sys.argv) > 2 else None
    if modo == "prod":
        for k, (t, q) in construir_prod(cfg, compat, huella, "20261203", "v01").items():
            print(q + ";\n")
    else:
        print(construir(cfg, compat, huella, modo=modo, corridas=corr))
