"""Piloto gemelo La Paz - PMTiles de la recomendacion del motor de planeacion para el visor.

Lee el parquet gold registrado (verifica huella_contenido), aplana los atributos utiles para el visor y escribe
un .pmtiles con GDAL (driver PMTiles, GDAL >= 3.8, incluido en pyogrio). Lo sube junto al parquet, en la misma
carpeta de version; no sobrescribe.

Uso: python pmtiles_recomendacion.py <carpeta_corrida> [layer_id] [version]
"""
import sys, os, json, hashlib, datetime

import pandas as pd, geopandas as gpd, shapely, pyogrio
from google.cloud import bigquery, storage

RUN_DIR = sys.argv[1]
LID = sys.argv[2] if len(sys.argv) > 2 else "03-003_planeacion_recomendacion-h3r9_twin_20261203"
VER = sys.argv[3] if len(sys.argv) > 3 else "v01"
os.makedirs(RUN_DIR, exist_ok=True)
PROY, BUCKET, DS = "bcs2050", "bcs2050-twin-lapaz-piloto", "bcs2050.twin_lapaz"
MINZOOM, MAXZOOM = 9, 14

if "PMTiles" not in pyogrio.list_drivers(write=True):
    sys.exit(f"ALTO: el GDAL de pyogrio ({pyogrio.__gdal_version_string__}) no escribe PMTiles. "
             "Actualiza: & $Py -m pip install -U pyogrio  (requiere GDAL >= 3.8)")

bq = bigquery.Client(project=PROY)
gcs = storage.Client(project=PROY)
pil = gcs.bucket(BUCKET)


def sha256_archivo(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


cat = list(bq.query(f"SELECT uri_silver, huella_contenido FROM `{DS}.gov_layer_catalog` "
                    f"WHERE layer_id='{LID}' AND version='{VER}' AND zona='gold' AND estado='vigente'").result())
if not cat:
    sys.exit(f"ALTO: {LID} {VER} no esta vigente en el catalogo.")
uri_pq = cat[0].uri_silver
uri_pm = uri_pq[:-len(".parquet")] + ".pmtiles"
if pil.blob(uri_pm.replace(f"gs://{BUCKET}/", "")).exists():
    sys.exit(f"ALTO: ya existe {uri_pm}; no se sobrescribe.")

local_pq = os.path.join(RUN_DIR, "_in_recomendacion.parquet")
pil.blob(uri_pq.replace(f"gs://{BUCKET}/", "")).download_to_filename(local_pq)
if sha256_archivo(local_pq) != cat[0].huella_contenido:
    sys.exit("ALTO: el parquet no coincide con su huella_contenido.")

D = pd.read_parquet(local_pq)
g = D["geometry"]
geom = shapely.from_wkb(g.values) if isinstance(g.dropna().iloc[0], (bytes, bytearray)) else shapely.from_wkt(g.values)


def top(x, i):
    try:
        return x[i]["criterio"]
    except Exception:
        return None


A = pd.DataFrame({
    "h3": D["h3_r9"], "reco": D["recomendacion"], "motivo": D["motivo"], "segundo": D["segundo_tipo"],
    "margen": D["margen"], "robustez": D["robustez"], "p05": D["puntaje_p05"], "p95": D["puntaje_p95"],
    "completitud": D["completitud"], "n_tipos": D["n_tipos_compatibles"],
    "s_viv": D["puntaje_vivienda"], "s_com": D["puntaje_comercio"], "s_tur": D["puntaje_turismo"],
    "s_equ": D["puntaje_equipamiento"],
    "crit1": D["top3_criterios"].map(lambda x: top(x, 0)), "crit2": D["top3_criterios"].map(lambda x: top(x, 1)),
    "crit3": D["top3_criterios"].map(lambda x: top(x, 2)),
    "zona_uso": D["zona_uso"], "instrumento": D["zona_instrumento"], "c1_fuente": D["c1_fuente"],
})
G = gpd.GeoDataFrame(A, geometry=geom, crs=4326)
for c in ("margen", "robustez", "p05", "p95", "completitud", "s_viv", "s_com", "s_tur", "s_equ"):
    G[c] = G[c].astype("float64").round(3)

local_pm = os.path.join(RUN_DIR, os.path.basename(uri_pm))
if os.path.exists(local_pm):
    os.remove(local_pm)
pyogrio.write_dataframe(
    G, local_pm, driver="PMTiles", layer="recomendacion",
    dataset_options={"MINZOOM": str(MINZOOM), "MAXZOOM": str(MAXZOOM), "NAME": LID,
                     "DESCRIPTION": f"Motor de planeacion La Paz {VER} (framework 0.1-provisional)",
                     "MAX_SIZE": "5000000", "MAX_FEATURES": "500000"})
info = pyogrio.read_info(local_pm, layer="recomendacion")
hc = sha256_archivo(local_pm)
pil.blob(uri_pm.replace(f"gs://{BUCKET}/", "")).upload_from_filename(local_pm, content_type="application/vnd.pmtiles")

qa = {"layer_id": LID, "version": VER, "uri_pmtiles": uri_pm, "sha256": hc, "bytes": os.path.getsize(local_pm),
      "celdas": int(len(G)), "zoom": [MINZOOM, MAXZOOM], "gdal": pyogrio.__gdal_version_string__,
      "features_leidas_pmtiles": info.get("features"), "fin_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()}
run = os.path.basename(os.path.normpath(RUN_DIR))
qa_local = os.path.join(RUN_DIR, "qa_pmtiles_recomendacion.json")
json.dump(qa, open(qa_local, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
pil.blob(f"trabajo/corridas/{run}/qa_pmtiles_recomendacion.json").upload_from_filename(qa_local)
os.remove(local_pq)
print(json.dumps(qa, ensure_ascii=False, indent=2))
print(f"LISTO: PMTiles en {uri_pm}. Copia local: {local_pm} (arrastrala a https://pmtiles.io para verla)")
