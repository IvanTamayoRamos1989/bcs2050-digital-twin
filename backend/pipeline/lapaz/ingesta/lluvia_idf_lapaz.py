"""Piloto gemelo La Paz - Punto 4: lluvia de diseno (curvas intensidad-duracion-periodo de retorno) v1.

Metodo (documentado y reproducible; todo con datos abiertos via Earth Engine):
  1. Lluvia maxima anual en 24 h: CHIRPS diario (UCSB-CHG/CHIRPS/DAILY, 1981-2025), promedio en 3 km alrededor del
     centro de La Paz. Correccion de intervalo fijo a 24 h moviles: x 1.13 (Hershfield / OMM).
  2. Ajuste Gumbel por momentos -> P24(T) para T = 2, 5, 10, 25, 50, 100 anos.
  3. Relacion 1 h / 24 h: IMERG V07 (NASA/GPM_L3/IMERG_V07, 2001-2025) da la intensidad maxima anual de 30 min.
     P60 = P30 / (0.54*30^0.25 - 0.50) (Bell, 1969); R = mediana anual de P60/P24 (CHIRPS, mismos anos).
  4. P60(T) = R * P24(T). Duraciones 5-120 min con Bell: P(t,T) = (0.54 t^0.25 - 0.50) P60(T).
     3, 6 y 12 h: interpolacion log-log entre P(2 h) y P(24 h). Intensidad = P / duracion.
Limitaciones: estimacion satelital; los productos de satelite subestiman picos convectivos y ciclonicos.
Calibrar contra las isoyetas SCT y la estacion SMN 3074 (La Paz) antes de usar en diseno de obra.

Publica en el piloto (silver): 03-003_agua_lluvia-idf_twin_<fecha> v01 y los maximos anuales como anexo.
Uso: python lluvia_idf_lapaz.py <commit_git> <carpeta_corrida>
"""
import sys, os, json, math, hashlib, datetime, statistics
import pandas as pd
from google.cloud import bigquery, storage

COMMIT, RUN_DIR = sys.argv[1], sys.argv[2]
os.makedirs(RUN_DIR, exist_ok=True)
SCRIPT = "backend/pipeline/lapaz/ingesta/lluvia_idf_lapaz.py"
PROY, BUCKET, DS = "bcs2050", "bcs2050-twin-lapaz-piloto", "bcs2050.twin_lapaz"
HOY_S = datetime.date.today().strftime("%Y%m%d")
LID = f"03-003_agua_lluvia-idf_twin_{HOY_S}"
PUNTO = (-110.3105, 24.1426)   # centro de La Paz (lon, lat)
RADIO_M = 3000
T_RET = (2, 5, 10, 25, 50, 100)
DUR_MIN = (5, 10, 15, 30, 60, 120, 180, 360, 720, 1440)
FACTOR_24H = 1.13

bq = bigquery.Client(project=PROY)
pil = storage.Client(project=PROY).bucket(BUCKET)


def q(sql, params=()):
    return list(bq.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=list(params))).result())


def P(n, t, v):
    return bigquery.ScalarQueryParameter(n, t, v)


if q(f"SELECT 1 FROM `{DS}.gov_layer_catalog` WHERE layer_id=@l", [P("l", "STRING", LID)]):
    sys.exit(f"ALTO: {LID} ya esta registrada.")

import ee  # noqa: E402
ee.Initialize(project=PROY)
zona = ee.Geometry.Point(PUNTO).buffer(RADIO_M)


def maximos(col_id, banda, y0, y1, escala, factor):
    """Maximo anual (un getInfo por ano para no rebasar el limite de tiempo de Earth Engine)."""
    col = ee.ImageCollection(col_id).select(banda)
    out = {}
    for y in range(y0, y1 + 1):
        img = col.filterDate(f"{y}-01-01", f"{y + 1}-01-01")
        v = img.max().reduceRegion(ee.Reducer.mean(), zona, escala, bestEffort=True).get(banda).getInfo()
        if v is not None:
            out[y] = float(v) * factor
        print(f"   {col_id.split('/')[-1]} {y}: {'-' if v is None else round(float(v) * factor, 1)}")
    return out


print("Earth Engine: CHIRPS diario 1981-2025 ...")
p24 = maximos("UCSB-CHG/CHIRPS/DAILY", "precipitation", 1981, 2025, 5566, FACTOR_24H)
print("Earth Engine: IMERG V07 30 min 2001-2025 ...")
i30 = maximos("NASA/GPM_L3/IMERG_V07", "precipitation", 2001, 2025, 11132, 1.0)   # mm/h
if len(p24) < 25 or len(i30) < 15:
    sys.exit(f"ALTO: serie corta (CHIRPS {len(p24)} anos, IMERG {len(i30)} anos).")

bell = lambda t: 0.54 * t ** 0.25 - 0.50
p60_obs = {y: (v * 0.5) / bell(30) for y, v in i30.items()}
ratios = [p60_obs[y] / p24[y] for y in p60_obs if y in p24 and p24[y] > 5]
R = statistics.median(ratios)

m, s = statistics.mean(p24.values()), statistics.stdev(p24.values())
kt = lambda T: -(math.sqrt(6) / math.pi) * (0.5772 + math.log(math.log(T / (T - 1))))
filas = []
for T in T_RET:
    P24 = m + kt(T) * s
    P60 = R * P24
    P120 = bell(120) * P60
    for d in DUR_MIN:
        if d <= 120:
            Pd = bell(d) * P60
        elif d < 1440:
            Pd = math.exp(math.log(P120) + (math.log(P24) - math.log(P120)) *
                          (math.log(d) - math.log(120)) / (math.log(1440) - math.log(120)))
        else:
            Pd = P24
        filas.append(dict(periodo_retorno_anios=T, duracion_min=d, lluvia_mm=round(Pd, 2),
                          intensidad_mm_h=round(Pd / (d / 60), 2)))
idf = pd.DataFrame(filas)
idf["metodo"] = "CHIRPS P24 Gumbel x1.13 + IMERG R(1h/24h) + Bell; 3-12 h log-log"
idf["r_1h_24h"] = round(R, 3)
idf["revisado"] = False
anual = pd.DataFrame([{"anio": y, "p24_chirps_mm": round(p24.get(y, float("nan")), 2),
                       "i30_imerg_mm_h": round(i30[y], 2) if y in i30 else None} for y in sorted(p24)])
print(f"P24: media {m:.1f} mm, desv {s:.1f} mm, {len(p24)} anos | R(1h/24h) = {R:.3f} ({len(ratios)} anos)")
print(idf.pivot(index="duracion_min", columns="periodo_retorno_anios", values="intensidad_mm_h").to_string())

# ------------------------------------------------------------------ publicar (silver del piloto)
geo, tema, sub, fuente, fecha = LID.split("_")
tabla = f"{DS}.silver_tab__{geo}__{tema}__{sub}__{fuente}__{fecha}__v01".replace("-", "_")
uri = f"gs://{BUCKET}/silver/tab/{tema}/{sub}/{geo}/{LID}/v01/{LID}_v01.parquet"
uri_anual = uri.replace("_v01.parquet", "_v01_maximos_anuales.parquet")
if pil.blob(uri.replace(f"gs://{BUCKET}/", "")).exists():
    sys.exit(f"ALTO: ya existe {uri}")
loc, loc_a = os.path.join(RUN_DIR, f"{LID}_v01.parquet"), os.path.join(RUN_DIR, f"{LID}_v01_maximos_anuales.parquet")
idf.to_parquet(loc, index=False)
anual.to_parquet(loc_a, index=False)
hc = hashlib.sha256(open(loc, "rb").read()).hexdigest()
pil.blob(uri.replace(f"gs://{BUCKET}/", "")).upload_from_filename(loc)
pil.blob(uri_anual.replace(f"gs://{BUCKET}/", "")).upload_from_filename(loc_a)
bq.load_table_from_uri(uri, tabla, job_config=bigquery.LoadJobConfig(
    source_format=bigquery.SourceFormat.PARQUET, write_disposition="WRITE_EMPTY")).result()
lim = (f"Estimacion satelital v1 (CHIRPS {min(p24)}-{max(p24)}, IMERG {min(i30)}-{max(i30)}), punto {PUNTO} radio "
       f"{RADIO_M} m. Subestima picos; calibrar con isoyetas SCT y estacion SMN 3074 antes de diseno. "
       f"Maximos anuales en {uri_anual}.")
q(f"""INSERT INTO `{DS}.gov_layer_catalog` (layer_id, version, estado, clase, geografia, cve_ent, cve_mun, tema, subtema,
      fuente, autor_institucional, fecha_corte, crs_original, n_features, tipo_geometria, bbox, sha256_bronze,
      huella_geometria, huella_contenido, huella_version, capas_hermanas, uri_silver, tabla_bq, licencia, limitaciones,
      registrado_en, registro_id, zona)
      VALUES (@l, 'v01', 'vigente', 'tab', @geo, '03', '003', @tema, @sub, @fte, 'BCS2050 (derivado de CHIRPS e IMERG)',
      @fc, NULL, @n, NULL, ST_GEOGPOINT(@x, @y), [], NULL, @hc, @hv, [], @uri, @tabla,
      'CHIRPS: dominio publico; IMERG: NASA, uso libre', @lim, CURRENT_TIMESTAMP(), @rid, 'silver')""",
  [P("l", "STRING", LID), P("geo", "STRING", geo), P("tema", "STRING", tema), P("sub", "STRING", sub),
   P("fte", "STRING", fuente), P("fc", "STRING", HOY_S), P("n", "INT64", len(idf)), P("x", "FLOAT64", PUNTO[0]),
   P("y", "FLOAT64", PUNTO[1]), P("hc", "STRING", hc),
   P("hv", "STRING", hashlib.sha256(f"{LID}|v01|{hc}".encode()).hexdigest()), P("uri", "STRING", uri),
   P("tabla", "STRING", tabla), P("lim", "STRING", lim), P("rid", "STRING", f"{LID}#silver#{hc[:12]}")])
for origen, desc in (("earthengine://UCSB-CHG/CHIRPS/DAILY", "maximo anual diario 1981-2025, media en buffer 3 km"),
                     ("earthengine://NASA/GPM_L3/IMERG_V07", "maximo anual de intensidad 30 min 2001-2025")):
    q(f"""INSERT INTO `{DS}.gov_linaje` (layer_id, version, sha256_origen, uri_origen, transformacion, script, commit_git,
          ejecutado_en) VALUES (@l, 'v01', @s, @u, @t, @sc, @c, CURRENT_TIMESTAMP())""",
      [P("l", "STRING", LID), P("s", "STRING", hashlib.sha256(origen.encode()).hexdigest()), P("u", "STRING", origen),
       P("t", "STRING", desc), P("sc", "STRING", SCRIPT), P("c", "STRING", COMMIT)])
json.dump({"layer_id": LID, "tabla": tabla, "r_1h_24h": R, "anios_chirps": len(p24), "anios_imerg": len(i30),
           "p24_media": m, "p24_desv": s}, open(os.path.join(RUN_DIR, "qa_lluvia_idf.json"), "w"), indent=2)
print(f"Listo: {len(idf)} filas -> {tabla}")
