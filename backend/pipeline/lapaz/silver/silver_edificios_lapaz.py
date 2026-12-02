"""Piloto gemelo La Paz - Silver: edificios Overture y alturas Open Buildings 2.5D.

Escribe SOLO en el entorno del piloto (gs://bcs2050-twin-lapaz-piloto, bcs2050.twin_lapaz)
siguiendo las reglas del data lake: rutas, layer_id, vNN, registro_id, catalogo, linaje y rechazos.
El data lake (bcs2050-lake-*, silver_geo, gold_geo, gov_control) es solo lectura.

Uso: python silver_edificios_lapaz.py <overture.parquet> <ob_2023.tif> <commit_git> <carpeta_corrida>
"""
import sys, os, json, hashlib, datetime
import numpy as np, pandas as pd, geopandas as gpd, shapely, rasterio
from rasterio.windows import Window
from rasterio.features import geometry_mask
from rasterio import shutil as rio_shutil
from shapely import wkt, box
from pyproj import Geod
from google.cloud import bigquery, storage

ovt_path, tif_path, COMMIT, RUN_DIR = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
os.makedirs(RUN_DIR, exist_ok=True)

SCRIPT = "backend/pipeline/lapaz/silver/silver_edificios_lapaz.py"
PROY, BUCKET, DS = "bcs2050", "bcs2050-twin-lapaz-piloto", "bcs2050.twin_lapaz"
SHA_OVT = "679b1937693be9c94450bae1a46ff4c2bad42d367fbe8c20b3a593c9f9261302"
SHA_TIF = "4f84847c4f8f9ce313a78cc6d1a987a4c6e190299b6a545b8ec323c2ce966c6b"
URI_OVT = f"gs://{BUCKET}/bronze/origen=F10/entrega=2026-12-01/sha256={SHA_OVT}/overture_buildings_lapaz-bbox_2026-11-18.0.parquet"
URI_TIF = f"gs://{BUCKET}/bronze/origen=F10/entrega=2026-12-01/sha256={SHA_TIF}/ob-temporal-2023_lapaz-bbox_altura-x2.tif"
MUN_TABLA = "bcs2050.silver_geo.03__cartografia__limite_municipal__inegi__2025__v01"
AREA_MIN_M2 = 4.0
GEO, CVE_ENT, CVE_MUN = "03-003", "03", "003"

bq = bigquery.Client(project=PROY)
gcs = storage.Client(project=PROY).bucket(BUCKET)
geod = Geod(ellps="WGS84")
qa = {"run": os.path.basename(RUN_DIR), "commit_git": COMMIT, "script": SCRIPT,
      "inicio_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()}


# ----------------------------------------------------------------- utilidades
def sha256_archivo(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def sha256_txt(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def nombres(zona, clase, tema, subtema, fuente, fecha, version, ext):
    layer_id = f"{GEO}_{tema}_{subtema}_{fuente}_{fecha}"
    uri = f"gs://{BUCKET}/{zona}/{clase}/{tema}/{subtema}/{GEO}/{layer_id}/{version}/{layer_id}_{version}.{ext}"
    u = lambda s: s.replace("-", "_")
    tabla = f"{DS}.{zona}_{clase}__{u(GEO)}__{u(tema)}__{u(subtema)}__{u(fuente)}__{fecha}__{version}"
    return layer_id, uri, tabla


def q(sql, params=()):
    cfg = bigquery.QueryJobConfig(query_parameters=list(params))
    return list(bq.query(sql, job_config=cfg).result())


def P(nombre, tipo, valor):
    return bigquery.ScalarQueryParameter(nombre, tipo, valor)


def ya_registrada(layer_id, version, zona):
    r = q(f"SELECT COUNT(*) n FROM `{DS}.gov_layer_catalog` WHERE layer_id=@l AND version=@v AND zona=@z",
          [P("l", "STRING", layer_id), P("v", "STRING", version), P("z", "STRING", zona)])
    return r[0].n > 0


def subir(local, uri):
    blob = gcs.blob(uri.replace(f"gs://{BUCKET}/", ""))
    if blob.exists():
        sys.exit(f"ALTO: ya existe {uri}; las versiones no se sobrescriben.")
    blob.upload_from_filename(local)


def registrar_catalogo(c):
    q(f"""INSERT INTO `{DS}.gov_layer_catalog`
      (layer_id, version, estado, clase, geografia, cve_ent, cve_mun, tema, subtema, fuente, autor_institucional,
       fecha_corte, crs_original, n_features, tipo_geometria, bbox, sha256_bronze, huella_geometria, huella_contenido,
       huella_version, capas_hermanas, uri_silver, tabla_bq, licencia, limitaciones, registrado_en, registro_id, zona)
      VALUES (@layer_id, @version, 'vigente', @clase, @geografia, @cve_ent, @cve_mun, @tema, @subtema, @fuente, @autor,
       @fecha_corte, @crs, @n, @tipo_geom, ST_GEOGFROMTEXT(@bbox, make_valid => TRUE), @sha_bronze, @hg, @hc, @hv,
       @hermanas, @uri, @tabla, @licencia, @limitaciones, CURRENT_TIMESTAMP(), @registro_id, @zona)""",
      [P("layer_id", "STRING", c["layer_id"]), P("version", "STRING", c["version"]), P("clase", "STRING", c["clase"]),
       P("geografia", "STRING", GEO), P("cve_ent", "STRING", CVE_ENT), P("cve_mun", "STRING", CVE_MUN),
       P("tema", "STRING", c["tema"]), P("subtema", "STRING", c["subtema"]), P("fuente", "STRING", c["fuente"]),
       P("autor", "STRING", c["autor"]), P("fecha_corte", "STRING", c["fecha_corte"]), P("crs", "STRING", c["crs"]),
       P("n", "INT64", c["n"]), P("tipo_geom", "STRING", c["tipo_geom"]), P("bbox", "STRING", c["bbox_wkt"]),
       bigquery.ArrayQueryParameter("sha_bronze", "STRING", c["sha_bronze"]),
       P("hg", "STRING", c["hg"]), P("hc", "STRING", c["hc"]), P("hv", "STRING", c["hv"]),
       bigquery.ArrayQueryParameter("hermanas", "STRING", c.get("hermanas", [])),
       P("uri", "STRING", c["uri"]), P("tabla", "STRING", c["tabla"]), P("licencia", "STRING", c["licencia"]),
       P("limitaciones", "STRING", c["limitaciones"]), P("registro_id", "STRING", c["registro_id"]),
       P("zona", "STRING", c["zona"])])


def registrar_linaje(layer_id, version, origenes, transformacion):
    for sha, uri in origenes:
        q(f"""INSERT INTO `{DS}.gov_linaje` (layer_id, version, sha256_origen, uri_origen, transformacion, script,
              commit_git, ejecutado_en) VALUES (@l, @v, @s, @u, @t, @sc, @c, CURRENT_TIMESTAMP())""",
          [P("l", "STRING", layer_id), P("v", "STRING", version), P("s", "STRING", sha), P("u", "STRING", uri),
           P("t", "STRING", transformacion), P("sc", "STRING", SCRIPT), P("c", "STRING", COMMIT)])


def registrar_rechazo(capa, uri, sha, regla, detalle, n):
    q(f"""INSERT INTO `{DS}.gov_rechazos` (capa, uri_origen, sha256_origen, regla, detalle, n_features_afectadas,
          script, commit_git, ejecutado_en) VALUES (@c, @u, @s, @r, @d, @n, @sc, @cm, CURRENT_TIMESTAMP())""",
      [P("c", "STRING", capa), P("u", "STRING", uri), P("s", "STRING", sha), P("r", "STRING", regla),
       P("d", "STRING", detalle), P("n", "INT64", int(n)), P("sc", "STRING", SCRIPT), P("cm", "STRING", COMMIT)])


# ------------------------------------------------------ 0. integridad y guardas
for p, s in ((ovt_path, SHA_OVT), (tif_path, SHA_TIF)):
    if sha256_archivo(p) != s:
        sys.exit(f"ALTO: el sha256 de {p} no coincide con bronze.")
print("sha256 verificado contra bronze")

LID_E, URI_E, TAB_E = nombres("silver", "geo", "cartografia", "edificios", "overture", "20261118", "v01", "parquet")
LID_R, URI_R, _ = nombres("silver", "ras", "cartografia", "altura-edificios", "google-ob-temporal", "2023", "v01", "tif")
for lid in (LID_E, LID_R):
    if ya_registrada(lid, "v01", "silver"):
        sys.exit(f"ALTO: {lid} v01 ya esta registrada en silver; no se duplica.")

# ------------------------------------------------------------ 1. limite municipal
mrow = q(f"SELECT ST_ASTEXT(geometry) AS wkt FROM `{MUN_TABLA}` WHERE CVEGEO = '03003'")[0]
mun = wkt.loads(mrow.wkt)
shapely.prepare(mun)
cat_mun = q("SELECT sha256_bronze, uri_silver FROM `bcs2050.gov_control.layer_catalog` "
            "WHERE layer_id = '03_cartografia_limite-municipal_inegi_2025' AND zona = 'silver' AND estado = 'vigente'")[0]
ORIGEN_MUN = (cat_mun.sha256_bronze[0], cat_mun.uri_silver)

# ------------------------------------------------ 2. A1 silver edificios Overture
gdf = gpd.read_parquet(ovt_path).set_crs(4326, allow_override=True)
n_entrada = len(gdf)
dentro = shapely.contains(mun, gdf.representative_point().values)
e = gdf[dentro].copy()
n_fuera = int((~dentro).sum())

e["area_m2"] = [abs(geod.geometry_area_perimeter(g)[0]) for g in e.geometry.values]
chicos = e["area_m2"] < AREA_MIN_M2
n_chicos = int(chicos.sum())
e = e[~chicos].copy()


def fuentes(s):
    try:
        return [d.get("dataset") for d in s]
    except Exception:
        return []


lst = e["sources"].apply(fuentes)
e = gpd.GeoDataFrame({
    "overture_id": e["id"].values,
    "fuente_primaria": lst.apply(lambda x: x[0] if x else None).values,
    "fuentes": lst.apply(lambda x: "|".join(dict.fromkeys([v for v in x if v]))).values,
    "height": e["height"].values,
    "num_floors": e["num_floors"].values,
    "class": e["class"].values,
    "subtype": e["subtype"].values,
    "area_m2": e["area_m2"].round(2).values,
    "cve_ent": CVE_ENT, "cve_mun": CVE_MUN,
}, geometry=e.geometry.values, crs=4326)

local_e = os.path.join(RUN_DIR, os.path.basename(URI_E))
e.to_parquet(local_e, index=False)
hc_e = sha256_archivo(local_e)
hg_e = sha256_txt("".join(sorted(hashlib.sha256(w).hexdigest() for w in shapely.to_wkb(e.geometry.values))))
subir(local_e, URI_E)

# Tabla BigQuery: carga por WKT y conversion a GEOGRAPHY (make_valid)
stg_local = os.path.join(RUN_DIR, "_bq_staging_edificios.parquet")
pd.DataFrame(e.drop(columns="geometry")).assign(geometry_wkt=shapely.to_wkt(e.geometry.values)).to_parquet(stg_local, index=False)
stg_uri = f"gs://{BUCKET}/tmp/bq_staging/{qa['run']}/edificios.parquet"
gcs.blob(stg_uri.replace(f"gs://{BUCKET}/", "")).upload_from_filename(stg_local)
stg_tab = f"{DS}._stg_{qa['run']}_edificios".replace("-", "_")
bq.load_table_from_uri(stg_uri, stg_tab, job_config=bigquery.LoadJobConfig(
    source_format=bigquery.SourceFormat.PARQUET, write_disposition="WRITE_EMPTY")).result()
q(f"CREATE TABLE `{TAB_E}` AS SELECT * EXCEPT(geometry_wkt), "
  f"ST_GEOGFROMTEXT(geometry_wkt, make_valid => TRUE) AS geometry FROM `{stg_tab}`")
bq.delete_table(stg_tab)
gcs.blob(stg_uri.replace(f"gs://{BUCKET}/", "")).delete()

minx, miny, maxx, maxy = e.total_bounds
registrar_catalogo({
    "layer_id": LID_E, "version": "v01", "clase": "geo", "tema": "cartografia", "subtema": "edificios",
    "fuente": "overture", "autor": "Overture Maps Foundation (OpenStreetMap, Microsoft ML Buildings, Google Open Buildings)",
    "fecha_corte": "20261118", "crs": "OGC:CRS84", "n": int(len(e)), "tipo_geom": "MultiPolygon|Polygon",
    "bbox_wkt": box(minx, miny, maxx, maxy).wkt, "sha_bronze": [SHA_OVT], "hg": hg_e, "hc": hc_e,
    "hv": sha256_txt(f"{LID_E}|v01|{hc_e}"), "uri": URI_E, "tabla": TAB_E, "licencia": "ODbL 1.0",
    "registro_id": f"{LID_E}#{SHA_OVT[:12]}", "zona": "silver",
    "limitaciones": (f"Release Overture 2026-11-18.0 recortado al municipio de La Paz (INEGI 2025) por punto interior: "
                     f"se conservan edificios completos, sin cortar geometrias; {n_fuera} edificios del rectangulo quedan fuera. "
                     f"Se descartan {n_chicos} huellas menores a {AREA_MIN_M2} m2 (ver gov_rechazos). Huellas mayoritariamente de "
                     f"modelos de aprendizaje automatico (Google, Microsoft); solo 3 traen height y 701 num_floors en el rectangulo. "
                     f"area_m2 con pyproj.Geod (WGS84). Huellas de la capa con algoritmo del piloto: homologar con las utilidades "
                     f"del lake antes de promover."),
})
registrar_linaje(LID_E, "v01", [(SHA_OVT, URI_OVT), ORIGEN_MUN],
                 "Lectura GeoParquet Overture; recorte por punto interior dentro del limite municipal INEGI 2025 (03003); "
                 f"descarte de huellas < {AREA_MIN_M2} m2; fuentes aplanadas (fuente_primaria, fuentes); area_m2 Geod WGS84; "
                 "carga a BigQuery via WKT con ST_GEOGFROMTEXT(make_valid).")
if n_chicos:
    registrar_rechazo(LID_E, URI_OVT, SHA_OVT, f"area_min_{int(AREA_MIN_M2)}m2",
                      f"Huellas con area Geod menor a {AREA_MIN_M2} m2 dentro del municipio", n_chicos)
qa["edificios"] = {"entrada_rectangulo": n_entrada, "fuera_municipio": n_fuera, "descartados_area_min": n_chicos,
                   "silver_final": int(len(e)), "uri": URI_E, "tabla": TAB_E,
                   "por_fuente": e["fuente_primaria"].value_counts().to_dict()}
print(f"Silver edificios: {len(e):,} registros -> {URI_E}")

# -------------------------------------------- 3. A2 silver raster de alturas
src = rasterio.open(tif_path)
m6372 = gpd.GeoSeries([mun], crs=4326).to_crs(src.crs).iloc[0]
bx0, by0, bx1, by1 = m6372.bounds
r0, c0 = src.index(bx0, by1)
r1, c1 = src.index(bx1, by0)
r0, c0 = max(0, r0), max(0, c0)
r1, c1 = min(src.height - 1, r1), min(src.width - 1, c1)
w = Window(c0, r0, c1 - c0 + 1, r1 - r0 + 1)
prof = src.profile.copy()
prof.update(driver="GTiff", width=int(w.width), height=int(w.height), transform=src.window_transform(w),
            nodata=255, tiled=True, blockxsize=512, blockysize=512, compress="deflate", BIGTIFF="IF_SAFER")
tmp_tif = os.path.join(RUN_DIR, "_tmp_altura_recorte.tif")
B = 4096
con_edificio = 0
with rasterio.open(tmp_tif, "w", **prof) as dst:
    for rr in range(0, int(w.height), B):
        for cc in range(0, int(w.width), B):
            sub = Window(cc, rr, min(B, int(w.width) - cc), min(B, int(w.height) - rr))
            a = src.read(1, window=Window(c0 + cc, r0 + rr, sub.width, sub.height))
            fuera = geometry_mask([m6372], out_shape=a.shape, transform=dst.window_transform(sub))
            a = np.where(fuera, 255, a).astype(np.uint8)
            con_edificio += int(((a > 0) & (a < 255)).sum())
            dst.write(a, 1, window=sub)
    dst.scales, dst.offsets = (0.5,), (0.0,)
    dst.set_band_description(1, "altura_m_x2")
    dst.update_tags(1, unidad="m", escala="altura_m = valor * 0.5", valores="0 = sin edificio; 255 = fuera del municipio")

local_r = os.path.join(RUN_DIR, os.path.basename(URI_R))
rio_shutil.copy(tmp_tif, local_r, driver="COG", compress="DEFLATE", BIGTIFF="IF_SAFER")
os.remove(tmp_tif)
hc_r = sha256_archivo(local_r)
with rasterio.open(local_r) as cog:
    hg_r = sha256_txt(f"{cog.crs}|{tuple(cog.transform)}|{cog.width}x{cog.height}")
subir(local_r, URI_R)

registrar_catalogo({
    "layer_id": LID_R, "version": "v01", "clase": "ras", "tema": "cartografia", "subtema": "altura-edificios",
    "fuente": "google-ob-temporal", "autor": "Google Research - Open Buildings", "fecha_corte": "2023",
    "crs": "EPSG:6372", "n": None, "tipo_geom": None, "bbox_wkt": mun.envelope.wkt, "sha_bronze": [SHA_TIF],
    "hg": hg_r, "hc": hc_r, "hv": sha256_txt(f"{LID_R}|v01|{hc_r}"), "uri": URI_R, "tabla": None,
    "licencia": "CC BY 4.0", "registro_id": f"{LID_R}#{SHA_TIF[:12]}", "zona": "silver",
    "limitaciones": ("Open Buildings 2.5D Temporal, ano 2023, exportado de Earth Engine en EPSG:6372 a 4 m y recortado al "
                     "municipio de La Paz (INEGI 2025). Valor uint8 = altura en metros x 2 (scale_factor 0.5); 0 = sin edificio; "
                     "255 = fuera del municipio. Google reporta error absoluto medio de 1.5 m. Contraste del piloto contra 241 "
                     "edificios con num_floors de Overture: correlacion 0.79 y diferencia absoluta mediana 5.5 m; el raster "
                     "subestima edificios de mas de 2 pisos. Cobertura: 94.96 % de los edificios del municipio con altura en la "
                     "vecindad de 4 m (97.8 % en la ciudad de La Paz). Huellas con algoritmo del piloto: homologar con el lake."),
})
registrar_linaje(LID_R, "v01", [(SHA_TIF, URI_TIF), ORIGEN_MUN],
                 "Recorte por ventana al rectangulo del municipio y enmascarado fuera del limite INEGI 2025 (nodata 255); "
                 "sin remuestreo; COG DEFLATE con scale_factor 0.5 en metadatos.")
qa["raster"] = {"uri": URI_R, "ancho": int(w.width), "alto": int(w.height), "pixeles_con_edificio": con_edificio}
print(f"Silver raster: {int(w.width)} x {int(w.height)} px -> {URI_R}")

# ------------------------------------------------------------------- 4. reporte
qa["fin_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
qa_local = os.path.join(RUN_DIR, "qa_silver.json")
json.dump(qa, open(qa_local, "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
gcs.blob(f"trabajo/corridas/{qa['run']}/qa_silver.json").upload_from_filename(qa_local)
print(json.dumps(qa, ensure_ascii=False, indent=2, default=str))
print("LISTO: silver de edificios y alturas registrado en el piloto")
