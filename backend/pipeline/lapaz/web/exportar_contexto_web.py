"""Exporta las capas de contexto del Paso 1 y el contrato de evidencia para el sitio del gemelo (frontend/gemelo/data/).

No toca lo que genera exportar_gemelo_web.py (celdas, recomendacion, edificios). Genera:
  contexto_tandeo.geojson     281 colonias de tandeo de SAPA La Paz (dias de servicio, horario, fuente de agua)
  contexto_uga.geojson        UGA del POERBCS 2026 que tocan La Paz, con sus criterios
  contexto_criterios.json     texto de los criterios usados por esas UGA (clave -> actividad, criterio)
  contexto_acuiferos.geojson  acuiferos que tocan La Paz con su disponibilidad (DOF 2023)
  contexto_red_vial.pmtiles   red vial INEGI 2025 recortada a La Paz
  evidencia.json              catalogo vigente del piloto con su contrato de evidencia (paquete 2.2)
  contexto_meta.json          capas, versiones y huellas usadas

Uso: python exportar_contexto_web.py [carpeta_salida]     (por omision <repo>/frontend/gemelo/data)
"""
import sys, json, hashlib, datetime, pathlib

import geopandas as gpd, pandas as pd, shapely, pyogrio
from google.cloud import bigquery

REPO = pathlib.Path(__file__).resolve().parents[4]
OUT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "frontend/gemelo/data"
OUT.mkdir(parents=True, exist_ok=True)
DS = "bcs2050.twin_lapaz"
LIDS = {
    "tandeo": "03-003_agua_tandeo-colonias_sapa-lapaz_20261207",
    "uga": "03-003_ordenamiento_ordenamiento-ecologico-uga_gob-bcs_20261027",
    "uga_criterios": "03_ordenamiento_uga-criterios-poerbcs_gob-bcs_20260121",
    "criterios": "03_ordenamiento_criterios-regulacion-poerbcs_gob-bcs_20260121",
    "acuiferos": "03-003_agua_acuiferos_conagua_20231109",
    "red_vial": "03-003_movilidad_red-vial_inegi_2025",
}
bq = bigquery.Client(project="bcs2050")


def q(sql, params=()):
    return [dict(r.items()) for r in bq.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=list(params))).result()]


def capa(lid):
    r = q(f"SELECT layer_id, version, tabla_bq, huella_contenido FROM `{DS}.gov_layer_catalog` WHERE layer_id=@l AND estado='vigente' "
          "ORDER BY version DESC LIMIT 1", [bigquery.ScalarQueryParameter("l", "STRING", lid)])
    if not r:
        sys.exit(f"ALTO: {lid} no esta vigente en el catalogo del piloto.")
    return r[0]


def geojson(nombre, filas, props):
    feats = [{"type": "Feature", "properties": {k: f.get(k) for k in props}, "geometry": json.loads(f["g"])} for f in filas]
    p = OUT / nombre
    p.write_text(json.dumps({"type": "FeatureCollection", "features": feats}, ensure_ascii=False, separators=(",", ":"),
                            default=str), encoding="utf-8")
    print(f"{nombre}: {len(feats)} elementos, {p.stat().st_size / 1e6:.2f} MB")


C = {k: capa(v) for k, v in LIDS.items()}

# ------------------------------------------------------------- 1. tandeo SAPA
filas = q(f"""SELECT CAST(nombre AS STRING) nombre, CAST(dias AS STRING) dias, CAST(horario_inicio AS STRING) hora_ini,
                     CAST(horario_fin AS STRING) hora_fin, CAST(suministro AS STRING) suministro,
                     ST_ASGEOJSON(ST_SIMPLIFY(geometry, 3)) g FROM `{C['tandeo']['tabla_bq']}`""")
for f in filas:
    d = (f["dias"] or "").replace("'", "").strip()
    f["n_dias"] = 0 if d in ("", "NA") else len([x for x in d.split(",") if x.strip()])
    f["dias"] = "Sin tandeo programado" if d in ("", "NA") else d.replace(",", ", ")
    f["horario"] = "" if (f["hora_ini"] or "").startswith("00:00") and (f["hora_fin"] or "").startswith("00:00") else \
        f"{(f['hora_ini'] or '')[:5]} a {(f['hora_fin'] or '')[:5]}"
    f["sin_red"] = (f["suministro"] or "").upper() == "SIN RED"
geojson("contexto_tandeo.geojson", filas, ["nombre", "dias", "n_dias", "horario", "suministro", "sin_red"])

# ------------------------------------------------------------- 2. UGA POERBCS + criterios
uga = q(f"""WITH u AS (SELECT CAST(clave_uga AS STRING) clave_uga, nombre_uga, clasificac,
                          LPAD(SPLIT(CAST(clave_uga AS STRING), '_')[OFFSET(0)], 2, '0') uga_num, geometry
                   FROM `{C['uga']['tabla_bq']}`),
              k AS (SELECT uga_num, COUNTIF(tipo='general') n_gen, COUNTIF(tipo='especifico') n_esp,
                           ARRAY_AGG(IF(tipo='especifico', clave_criterio, NULL) IGNORE NULLS ORDER BY clave_criterio) esp
                    FROM `{C['uga_criterios']['tabla_bq']}` GROUP BY uga_num)
         SELECT u.clave_uga, u.nombre_uga, u.clasificac, u.uga_num, IFNULL(k.n_gen, 0) n_gen, IFNULL(k.n_esp, 0) n_esp,
                IFNULL(k.esp, []) esp, ST_ASGEOJSON(ST_SIMPLIFY(u.geometry, 20)) g
         FROM u LEFT JOIN k USING (uga_num)""")
POL = {"PT": "Protección", "PR": "Preservación", "AS": "Aprovechamiento sustentable", "CO": "Conservación", "RE": "Restauración"}
usados = set()
for f in uga:
    suf = (f["clasificac"] or "")[-2:]
    f["politica"] = POL.get(suf, f["clasificac"])
    f["pol"] = suf
    usados |= set(f["esp"])
    f["esp"] = ",".join(f["esp"])
geojson("contexto_uga.geojson", uga, ["clave_uga", "nombre_uga", "uga_num", "politica", "pol", "n_gen", "n_esp", "esp"])
crit = q(f"SELECT clave, actividad, criterio FROM `{C['criterios']['tabla_bq']}` WHERE clave IN UNNEST(@c)",
         [bigquery.ArrayQueryParameter("c", "STRING", sorted(usados))])
(OUT / "contexto_criterios.json").write_text(json.dumps(
    {r["clave"]: [r["actividad"] or "", (r["criterio"] or "")[:600]] for r in crit}, ensure_ascii=False), encoding="utf-8")
print(f"contexto_criterios.json: {len(crit)} criterios")

# ------------------------------------------------------------- 3. acuiferos
filas = q(f"""SELECT CAST(clv_acui AS STRING) clave, nom_acui nombre, SAFE_CAST(dma_positi AS FLOAT64) dma_pos,
                     SAFE_CAST(dma_negati AS FLOAT64) dma_neg, SAFE_CAST(recarga_to AS FLOAT64) recarga,
                     ST_ASGEOJSON(ST_SIMPLIFY(geometry, 50)) g FROM `{C['acuiferos']['tabla_bq']}`""")
for f in filas:
    f["deficit"] = bool(f["dma_neg"] and f["dma_neg"] > 0)
    f["disponibilidad_hm3"] = round(-(f["dma_neg"] or 0) if f["deficit"] else (f["dma_pos"] or 0), 3)
geojson("contexto_acuiferos.geojson", filas, ["clave", "nombre", "disponibilidad_hm3", "deficit", "recarga"])

# ------------------------------------------------------------- 4. red vial (PMTiles)
if "PMTiles" not in pyogrio.list_drivers(write=True):
    sys.exit("ALTO: pyogrio sin driver PMTiles (GDAL >= 3.8).")
rv = pd.DataFrame(q(f"""SELECT CAST(tipo_vial AS STRING) tipo, CAST(nombre AS STRING) nombre, CAST(carriles AS STRING) carriles,
                               CAST(cond_pav AS STRING) pavimento, ST_ASTEXT(geometry) wkt FROM `{C['red_vial']['tabla_bq']}`"""))
G = gpd.GeoDataFrame(rv.drop(columns="wkt"), geometry=shapely.from_wkt(rv["wkt"].values), crs=4326)
dst = OUT / "contexto_red_vial.pmtiles"
if dst.exists():
    dst.unlink()
pyogrio.write_dataframe(G, dst, driver="PMTiles", layer="red_vial",
                        dataset_options={"MINZOOM": "9", "MAXZOOM": "15", "NAME": LIDS["red_vial"]})
print(f"contexto_red_vial.pmtiles: {len(G):,} tramos, {dst.stat().st_size / 1e6:.2f} MB")

# ------------------------------------------------------------- 5. contrato de evidencia
ev = q(f"""SELECT layer_id, version, zona, tema, fuente, autor_institucional autor, fecha_corte, n_features, origen, tipo_valor,
                  papel_legal, estado_revision, nota_evidencia nota FROM `{DS}.v_catalogo_evidencia` ORDER BY tema, layer_id, version""")
(OUT / "evidencia.json").write_text(json.dumps(ev, ensure_ascii=False, default=str), encoding="utf-8")
print(f"evidencia.json: {len(ev)} capas")

# ------------------------------------------------------------- 6. meta
arch = ["contexto_tandeo.geojson", "contexto_uga.geojson", "contexto_criterios.json", "contexto_acuiferos.geojson",
        "contexto_red_vial.pmtiles", "evidencia.json"]
meta = {"exportado_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "capas": {k: {"layer_id": v["layer_id"], "version": v["version"], "huella_contenido": v["huella_contenido"]} for k, v in C.items()},
        "archivos": {a: hashlib.sha256((OUT / a).read_bytes()).hexdigest() for a in arch}}
(OUT / "contexto_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"LISTO: capas de contexto en {OUT}")
