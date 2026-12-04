-- Motor de planeación La Paz v0.1 · Etapa 1: indicadores crudos por celda H3 r9
-- Fuente base: twin_lapaz.gold_geo__03_003__planeacion__malla_h3_r9__twin__20261201__v03
-- Unidad: celda H3 r9 (decisión del estado 2026-12-03; el framework prevé predio, se migra después)
-- Todas las distancias son euclidianas sobre el centroide de la celda (proxy; la red peatonal real va en v0.2 con cityseer/r5py).
WITH
malla AS (
  SELECT * FROM `{malla}`
  WHERE NOT fuera_municipio
),
celdas AS (
  SELECT
    h3_r9, h3_r8, h3_r7, ST_GEOGPOINT(lon, lat) AS pt, area_hex_m2,
    zona_instrumento, zona_clave, zona_uso, zona_restrictiva_tipo,
    pct_zonificado, pct_restrictiva, pct_interes_paisajistico,
    REGEXP_REPLACE(NORMALIZE(LOWER(TRIM(zona_uso)), NFD), r'\pM', '') AS zu,
    n_predios, n_baldios, area_predios_m2, area_baldios_m2,
    remanente_predial_m2, potencial_normativo_m2, construido_est_m2
  FROM malla
),
-- F2 · áreas protegidas restrictivas (zona núcleo ANP, UGA con política de protección _PT)
f2 AS (
  SELECT DISTINCT c.h3_r9, 'anp_zona_nucleo' AS motivo
  FROM celdas c JOIN `bcs2050.silver_geo.03__conservacion__zonificacion_anp__conanp__20240422__v01` z
    ON ST_INTERSECTS(c.pt, z.geometry)
  WHERE STARTS_WITH(UPPER(z.nombre_zn), 'ZONA NUCLEO')
  UNION DISTINCT
  SELECT DISTINCT c.h3_r9, 'uga_proteccion'
  FROM celdas c JOIN `bcs2050.silver_geo.03__ordenamiento__ordenamiento_ecologico_uga__gob_bcs__20261027__v01` u
    ON ST_INTERSECTS(c.pt, u.geometry)
  WHERE REGEXP_CONTAINS(u.clasificac, r'_PT$')
),
-- F3 · ecosistemas críticos
f3 AS (
  SELECT DISTINCT c.h3_r9, 'manglar' AS motivo FROM celdas c
  JOIN `bcs2050.silver_geo.03__conservacion__manglares__semarnat__2020__v01` g ON ST_INTERSECTS(c.pt, g.geometry)
  UNION DISTINCT
  SELECT DISTINCT c.h3_r9, 'humedal' FROM celdas c
  JOIN `bcs2050.silver_geo.03__conservacion__humedales__semarnat__2020__v01` g ON ST_INTERSECTS(c.pt, g.geometry)
  UNION DISTINCT
  SELECT DISTINCT c.h3_r9, 'ramsar' FROM celdas c
  JOIN `bcs2050.silver_geo.03__conservacion__ramsar__conagua__20261124__v01` g ON ST_INTERSECTS(c.pt, g.geometry)
),
filtros AS (
  SELECT h3_r9,
    ARRAY_AGG(DISTINCT IF(src='F2', motivo, NULL) IGNORE NULLS) AS f2_motivos,
    ARRAY_AGG(DISTINCT IF(src='F3', motivo, NULL) IGNORE NULLS) AS f3_motivos
  FROM (SELECT h3_r9, motivo, 'F2' src FROM f2 UNION ALL SELECT h3_r9, motivo, 'F3' FROM f3)
  GROUP BY h3_r9
),
-- C2 · agua: días de tandeo por semana (centroide en polígono de tandeo)
tandeo AS (
  SELECT c.h3_r9,
    AVG(LEAST(7.0, ARRAY_LENGTH(REGEXP_EXTRACT_ALL(t.dias, r'\d+')) * 7.0 / 31.0)) AS tandeo_dias_semana
  FROM celdas c JOIN `bcs2050.silver_geo.03_003__agua__tandeo__lapaz_visor__20261030__v01` t
    ON ST_INTERSECTS(c.pt, t.geometry)
  WHERE REGEXP_CONTAINS(t.dias, r'\d')
  GROUP BY c.h3_r9
),
d_tanque AS (
  SELECT c.h3_r9, MIN(ST_DISTANCE(c.pt, t.geometry)) AS d_tanque_m
  FROM celdas c JOIN `bcs2050.silver_geo.03__agua__tanques_agua__inegi__20261108__v01` t
    ON ST_DWITHIN(c.pt, t.geometry, {tope_tanque})
  GROUP BY c.h3_r9
),
-- C3 · accesibilidad: distancia a la red vial y equipamiento a 1,200 m (~15 min a pie)
d_vial AS (
  SELECT c.h3_r9, MIN(ST_DISTANCE(c.pt, v.geometry)) AS d_vial_m
  FROM celdas c JOIN `bcs2050.silver_geo.03__movilidad__red_vial__inegi__2025__v01` v
    ON ST_DWITHIN(c.pt, v.geometry, {tope_vial})
  GROUP BY c.h3_r9
),
equip_pts AS (
  SELECT ST_CENTROID(geometry) g FROM `bcs2050.silver_geo.03__equipamiento__elementos_urbanos__inegi__20261108__v01`
  UNION ALL SELECT ST_CENTROID(geometry) FROM `bcs2050.silver_geo.03_003__equipamiento__parques__lapaz_visor__20261030__v01`
  UNION ALL SELECT geometry FROM `bcs2050.silver_geo.03__economia__unidades_economicas__inegi__20261027__v01`
    WHERE cve_mun = '003' AND (STARTS_WITH(codigo_act, '611') OR STARTS_WITH(codigo_act, '621') OR STARTS_WITH(codigo_act, '622'))
),
n_equip AS (
  SELECT c.h3_r9, COUNT(*) AS n_equip_1200
  FROM celdas c JOIN equip_pts e ON ST_DWITHIN(c.pt, e.g, {r_equip})
  GROUP BY c.h3_r9
),
-- C4 · contexto económico
ue AS (
  SELECT geometry g, STARTS_WITH(codigo_act, '721') AS es_721
  FROM `bcs2050.silver_geo.03__economia__unidades_economicas__inegi__20261027__v01` WHERE cve_mun = '003'
),
n_ue AS (
  SELECT c.h3_r9,
    COUNTIF(ST_DWITHIN(c.pt, u.g, {r_ue})) AS n_ue_500,
    COUNTIF(u.es_721 AND ST_DWITHIN(c.pt, u.g, {r_721})) AS n_721_1000
  FROM celdas c JOIN ue u ON ST_DWITHIN(c.pt, u.g, GREATEST({r_ue}, {r_721}))
  GROUP BY c.h3_r9
),
d_playa AS (
  SELECT c.h3_r9, MIN(ST_DISTANCE(c.pt, p.geometry)) AS d_playa_m
  FROM celdas c JOIN `bcs2050.silver_geo.03__mar_costa__tipo_costa_playas__osm__20261124__v01` p
    ON ST_DWITHIN(c.pt, p.geometry, {tope_playa})
  GROUP BY c.h3_r9
),
-- C5 · población a 1 km (manzanas INEGI 2020, por centroide)
manz AS (
  SELECT ST_CENTROID(geometry) g, pobtot FROM `bcs2050.silver_geo.03__poblacion__densidad_manzana__inegi__2020__v01`
  WHERE pobtot > 0
),
pob AS (
  SELECT c.h3_r9, SUM(m.pobtot) AS pob_1000
  FROM celdas c JOIN manz m ON ST_DWITHIN(c.pt, m.g, {r_pob})
  GROUP BY c.h3_r9
),
-- C6 · riesgo (parcial): costa y cauces. Falta cota (DEM) y acumulación de escurrimiento.
d_costa AS (
  SELECT c.h3_r9, MIN(ST_DISTANCE(c.pt, l.geometry)) AS d_costa_m
  FROM celdas c JOIN `bcs2050.silver_geo.03__mar_costa__tipo_costa_linea_costa__osm__20261124__v01` l
    ON ST_DWITHIN(c.pt, l.geometry, {tope_costa})
  GROUP BY c.h3_r9
),
d_cauce AS (
  SELECT c.h3_r9, MIN(ST_DISTANCE(c.pt, r.geometry)) AS d_cauce_m
  FROM celdas c JOIN `bcs2050.silver_geo.03__agua__hidrografia_corrientes_canales__inegi__20261108__v01` r
    ON ST_DWITHIN(c.pt, r.geometry, {tope_cauce})
  GROUP BY c.h3_r9
),
-- C7 · ambiente: distancia a ANP, manglar, humedal, sitio prioritario o UGA de preservación (_PR)
sensibles AS (
  SELECT geometry g FROM `bcs2050.silver_geo.03__conservacion__anp__conanp__20261027__v01`
  UNION ALL SELECT geometry FROM `bcs2050.silver_geo.03__conservacion__manglares__semarnat__2020__v01`
  UNION ALL SELECT geometry FROM `bcs2050.silver_geo.03__conservacion__humedales__semarnat__2020__v01`
  UNION ALL SELECT geometry FROM `bcs2050.silver_geo.03__conservacion__sitios_prioritarios__semarnat__20261124__v01`
  UNION ALL SELECT geometry FROM `bcs2050.silver_geo.03__ordenamiento__ordenamiento_ecologico_uga__gob_bcs__20261027__v01`
    WHERE REGEXP_CONTAINS(clasificac, r'_PR$')
),
d_sensible AS (
  SELECT c.h3_r9, MIN(ST_DISTANCE(c.pt, s.g)) AS d_sensible_m
  FROM celdas c JOIN sensibles s ON ST_DWITHIN(c.pt, s.g, {tope_sensible})
  GROUP BY c.h3_r9
)
SELECT
  c.*,
  IFNULL(f.f2_motivos, []) AS f2_motivos,
  IFNULL(f.f3_motivos, []) AS f3_motivos,
  -- C1: remanente predial si hay catastro; si no, remanente normativo (potencial de zonificación menos lo construido)
  CASE WHEN c.n_predios > 0 THEN c.remanente_predial_m2
       WHEN c.potencial_normativo_m2 IS NOT NULL THEN GREATEST(0, c.potencial_normativo_m2 - IFNULL(c.construido_est_m2, 0))
  END AS c1_remanente_m2,
  CASE WHEN c.n_predios > 0 THEN 'predial' WHEN c.potencial_normativo_m2 IS NOT NULL THEN 'normativo' END AS c1_fuente,
  SAFE_DIVIDE(c.area_baldios_m2, c.area_predios_m2) AS c1_frac_baldio,
  t.tandeo_dias_semana,
  IFNULL(dt.d_tanque_m, {tope_tanque}) AS d_tanque_m,
  IFNULL(dv.d_vial_m, {tope_vial}) AS d_vial_m,
  IFNULL(ne.n_equip_1200, 0) AS n_equip_1200,
  IFNULL(nu.n_ue_500, 0) AS n_ue_500,
  IFNULL(nu.n_721_1000, 0) AS n_721_1000,
  IFNULL(dp.d_playa_m, {tope_playa}) AS d_playa_m,
  IFNULL(p.pob_1000, 0) AS pob_1000,
  IFNULL(dc.d_costa_m, {tope_costa}) AS d_costa_m,
  IFNULL(dr.d_cauce_m, {tope_cauce}) AS d_cauce_m,
  IFNULL(ds.d_sensible_m, {tope_sensible}) AS d_sensible_m
FROM celdas c
LEFT JOIN filtros f USING (h3_r9)
LEFT JOIN tandeo t USING (h3_r9)
LEFT JOIN d_tanque dt USING (h3_r9)
LEFT JOIN d_vial dv USING (h3_r9)
LEFT JOIN n_equip ne USING (h3_r9)
LEFT JOIN n_ue nu USING (h3_r9)
LEFT JOIN d_playa dp USING (h3_r9)
LEFT JOIN pob p USING (h3_r9)
LEFT JOIN d_costa dc USING (h3_r9)
LEFT JOIN d_cauce dr USING (h3_r9)
LEFT JOIN d_sensible ds USING (h3_r9)
