"""Exporta los datos del gemelo La Paz para el sitio estatico (frontend/gemelo/data/).

Genera:
  celdas.json          celdas zonificadas con indicadores crudos + recomendacion v0.1 (para recalcular escenarios)
  config.json          pesos, umbrales y compatibilidad del framework (escenario base = v0.1)
  recomendacion.pmtiles  copia del PMTiles gold de la recomendacion (todas las celdas)
  edificios.pmtiles    huellas Overture con altura para el 3D (z13-15)
  meta.json            versiones, huellas y fecha de exportacion

Uso: python exportar_gemelo_web.py [carpeta_salida] [fecha_motor] [version_motor]
     carpeta_salida por omision: <repo>/frontend/gemelo/data
"""
import sys, os, json, hashlib, datetime, pathlib

import pandas as pd, geopandas as gpd, shapely, pyogrio
from google.cloud import bigquery, storage

REPO = pathlib.Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "backend/pipeline/lapaz/planeacion"))
import motor_sql  # noqa: E402

OUT = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "frontend/gemelo/data"
FECHA = sys.argv[2] if len(sys.argv) > 2 else "20261203"
VER = sys.argv[3] if len(sys.argv) > 3 else "v01"
OUT.mkdir(parents=True, exist_ok=True)
PROY, BUCKET, DS = "bcs2050", "bcs2050-twin-lapaz-piloto", "bcs2050.twin_lapaz"
LID_REC = f"03-003_planeacion_recomendacion-h3r9_twin_{FECHA}"
LID_IND = f"03-003_planeacion_indicadores-h3r9_twin_{FECHA}"
LID_EDI = "03-003_cartografia_edificios_overture_20261118"

bq = bigquery.Client(project=PROY)
gcs = storage.Client(project=PROY)
pil = gcs.bucket(BUCKET)


def sha256_archivo(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def cat(lid, ver=None):
    sql = f"SELECT * FROM `{DS}.gov_layer_catalog` WHERE layer_id=@l AND zona='gold' AND estado='vigente'"
    r = list(bq.query(sql, job_config=bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("l", "STRING", lid)])).result())
    r = [x for x in r if ver is None or x.version == ver]
    if not r:
        sys.exit(f"ALTO: {lid} {ver or ''} no esta vigente en el catalogo.")
    return r[0]


c_rec, c_ind, c_edi = cat(LID_REC, VER), cat(LID_IND, VER), cat(LID_EDI)

# ------------------------------------------------------------- 1. celdas zonificadas
sql = f"""
SELECT i.h3_r9 AS h3, i.zu, i.zona_uso, i.zona_instrumento AS instrumento,
  ARRAY_LENGTH(i.f2_motivos) > 0 AS f2, ARRAY_LENGTH(i.f3_motivos) > 0 AS f3,
  i.n_predios, i.remanente_predial_m2, i.n_baldios, i.c1_remanente_m2, i.c1_frac_baldio,
  i.tandeo_dias_semana AS tandeo, i.d_tanque_m AS d_tanque, i.d_vial_m AS d_vial, i.n_equip_1200 AS n_equip,
  i.n_ue_500 AS n_ue, i.n_721_1000 AS n_721, i.d_playa_m AS d_playa, i.pob_1000 AS pob, i.d_costa_m AS d_costa,
  i.d_cauce_m AS d_cauce, i.d_sensible_m AS d_sensible,
  r.recomendacion AS reco_v01, r.robustez AS rob_v01
FROM `{c_ind.tabla_bq}` i JOIN `{c_rec.tabla_bq}` r USING (h3_r9)
WHERE i.zu IS NOT NULL OR ARRAY_LENGTH(i.f2_motivos) > 0 OR ARRAY_LENGTH(i.f3_motivos) > 0
"""
D = pd.DataFrame([dict(r.items()) for r in bq.query(sql).result()])  # sin depender de db-dtypes
D = D[D["zu"].notna()].reset_index(drop=True)  # el motor web recalcula solo celdas zonificadas
for c in ("c1_remanente_m2", "c1_frac_baldio", "tandeo", "d_tanque", "d_vial", "d_playa", "d_costa", "d_cauce",
          "d_sensible", "remanente_predial_m2", "rob_v01"):
    D[c] = D[c].astype("float64").round(6)
cols = list(D.columns)
filas = [[None if (isinstance(v, float) and v != v) else (v.item() if hasattr(v, "item") else v) for v in fila]
         for fila in D.itertuples(index=False, name=None)]
with open(OUT / "celdas.json", "w", encoding="utf-8") as f:
    json.dump({"cols": cols, "rows": filas}, f, ensure_ascii=False, separators=(",", ":"))
print(f"celdas.json: {len(D):,} celdas zonificadas")

# ------------------------------------------------------------- 2. configuracion base (= v0.1)
cfg, compat, huella_fw = motor_sql.cargar()
config = {
    "nombre": f"Base v0.1 ({cfg['version']})",
    "framework_sha256": huella_fw,
    "pesos": cfg["pesos"],
    "umbral": cfg["umbral_recomendacion"],
    "completitud_min": cfg["completitud_minima"],
    "mc_corridas": 200, "mc_alpha": cfg["montecarlo"]["dirichlet_concentracion"], "semilla": 20261203,
    "compat": {r["zona_uso_normalizado"]: {"cat": r["categoria"], "vivienda": r["vivienda"] == "1",
                                           "comercio": r["comercio"] == "1", "turismo": r["turismo"] == "1",
                                           "equipamiento": r["equipamiento"] == "1", "nota": r["nota"]}
               for r in compat},
    "estado_criterios": cfg.get("estado_criterios", {}),
}
with open(OUT / "config.json", "w", encoding="utf-8") as f:
    json.dump(config, f, ensure_ascii=False, indent=1)

# ------------------------------------------------------------- 3. PMTiles de la recomendacion (copia del gold)
uri_pm = c_rec.uri_silver[:-len(".parquet")] + ".pmtiles"
blob = pil.blob(uri_pm.replace(f"gs://{BUCKET}/", ""))
if not blob.exists():
    sys.exit(f"ALTO: no existe {uri_pm}; corre antes planeacion/pmtiles_recomendacion.py")
blob.download_to_filename(OUT / "recomendacion.pmtiles")
print("recomendacion.pmtiles copiado")

# ------------------------------------------------------------- 4. PMTiles de edificios para el 3D
if "PMTiles" not in pyogrio.list_drivers(write=True):
    sys.exit("ALTO: pyogrio sin driver PMTiles (GDAL >= 3.8).")
pq = OUT / "_edificios.parquet"
pil.blob(c_edi.uri_silver.replace(f"gs://{BUCKET}/", "")).download_to_filename(pq)
if sha256_archivo(pq) != c_edi.huella_contenido:
    sys.exit("ALTO: el parquet de edificios no coincide con su huella_contenido.")
E = gpd.read_parquet(pq)
E = (E.set_crs(4326) if E.crs is None else E).to_crs(4326)
alt = pd.to_numeric(E.get("altura_m"), errors="coerce")
niv = pd.to_numeric(E.get("niveles_est"), errors="coerce")
E = gpd.GeoDataFrame({
    "h": alt.fillna(niv * 3.0).fillna(3.0).clip(lower=2.5, upper=150).round(1),
    "niv": niv.round(0),
    "excede": E.get("excede_niveles_norma", False).fillna(False).astype(bool),
    "ligera": E.get("estructura_ligera_probable", False).fillna(False).astype(bool),
    "zona_uso": E.get("zona_uso"),
}, geometry=E.geometry.values, crs=4326)
E = E[E.geometry.notna() & ~E.geometry.is_empty]
dst = OUT / "edificios.pmtiles"
if dst.exists():
    dst.unlink()
pyogrio.write_dataframe(E, dst, driver="PMTiles", layer="edificios",
                        dataset_options={"MINZOOM": "13", "MAXZOOM": "15", "NAME": LID_EDI,
                                         "MAX_SIZE": "5000000", "MAX_FEATURES": "500000"})
pq.unlink()
print(f"edificios.pmtiles: {len(E):,} edificios")

# ------------------------------------------------------------- 5. meta
meta = {
    "exportado_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
    "capas": {k: {"layer_id": c.layer_id, "version": c.version, "huella_contenido": c.huella_contenido}
              for k, c in (("recomendacion", c_rec), ("indicadores", c_ind), ("edificios", c_edi))},
    "framework": {"version": cfg["version"], "sha256": huella_fw},
    "archivos": {p.name: {"bytes": p.stat().st_size, "sha256": sha256_archivo(p)} for p in OUT.iterdir() if p.is_file()},
}
with open(OUT / "meta.json", "w", encoding="utf-8") as f:
    json.dump(meta, f, ensure_ascii=False, indent=1)
print(json.dumps({k: v["bytes"] for k, v in meta["archivos"].items()}, indent=1))
print(f"LISTO: datos del sitio en {OUT}. Arrastra la carpeta frontend/gemelo a Netlify.")
