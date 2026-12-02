"""Piloto gemelo La Paz - Gold malla H3 r9 v02: predios grandes repartidos por superficie.

Cambio respecto de v01: un predio que no cabe completo en la celda de su punto interior se reparte entre las celdas que
toca, con peso = superficie de interseccion / superficie intersectada total (los pesos suman 1, se conservan los totales).
Afecta: area_predios_m2, area_baldios_m2, potencial_predial_m2, remanente_predial_m2, declarado_prorrateado_m2.
Nuevas: n_predios_parciales (predios repartidos que tocan la celda) y pct_cubierto_catastro.
Los conteos n_predios, n_baldios, n_predios_vacios_con_potencial, n_construccion_no_declarada y n_declarado_atipico
siguen por punto interior (cada predio cuenta una vez). Edificios y zonificacion sin cambio (se toman de v01).

Uso: python gold_malla_h3_lapaz_v02.py <commit_git> <carpeta_corrida>
"""
import sys, os, json, hashlib, datetime
import numpy as np, pandas as pd, geopandas as gpd, shapely, h3
from shapely import box
from google.cloud import bigquery, storage

COMMIT, RUN_DIR = sys.argv[1], sys.argv[2]
os.makedirs(RUN_DIR, exist_ok=True)

SCRIPT = "backend/pipeline/lapaz/gold/gold_malla_h3_lapaz_v02.py"
PROY, BUCKET, DS = "bcs2050", "bcs2050-twin-lapaz-piloto", "bcs2050.twin_lapaz"
GEO, CRS_M, RES = "03-003", "EPSG:6372", 9
LID = "03-003_planeacion_malla-h3-r9_twin_20261201"
VER = "v02"
URI = f"gs://{BUCKET}/gold/geo/planeacion/malla-h3-r9/{GEO}/{LID}/{VER}/{LID}_{VER}.parquet"
TABLA = f"{DS}.gold_geo__03_003__planeacion__malla_h3_r9__twin__20261201__{VER}"

bq = bigquery.Client(project=PROY)
gcs = storage.Client(project=PROY)
pil = gcs.bucket(BUCKET)
qa = {"run": os.path.basename(RUN_DIR), "commit_git": COMMIT, "script": SCRIPT, "h3_version": h3.__version__,
      "inicio_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()}


def sha256_archivo(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def sha256_txt(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def q(sql, params=()):
    return list(bq.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=list(params))).result())


def P(n, t, v):
    return bigquery.ScalarQueryParameter(n, t, v)


def bajar(uri, local):
    b, ruta = uri.replace("gs://", "").split("/", 1)
    gcs.bucket(b).blob(ruta).download_to_filename(local)
    return sha256_archivo(local)


def a_bool(serie):
    return serie.astype("string").str.strip().str.lower().isin(["true", "1", "si", "t"]).fillna(False).astype(bool)


# ------------------------------------------------------------- 0. guardas e insumos
if q(f"SELECT 1 FROM `{DS}.gov_layer_catalog` WHERE layer_id=@l AND version=@v AND zona='gold'",
     [P("l", "STRING", LID), P("v", "STRING", VER)]):
    sys.exit(f"ALTO: {LID} {VER} ya esta registrada; no se duplica.")
cat = {(r.layer_id, r.version): r for r in q(
    f"SELECT * FROM `{DS}.gov_layer_catalog` WHERE zona='gold' AND estado='vigente'")}
m1 = cat.get((LID, "v01"))
p_t = cat.get(("03-003_catastro_predios-construccion_twin_20261201", "v02"))
if not m1 or not p_t:
    sys.exit("ALTO: no encuentro malla v01 o resumen de predios v02 vigentes.")
l_p = q("SELECT uri_silver, sha256_bronze FROM `bcs2050.gov_control.layer_catalog` WHERE zona='gold' AND estado='vigente' "
        "AND version='v01' AND layer_id='03-003_catastro_predios_lapaz-visor_20261030'")[0]

ins = {}
for k, uri in (("malla", m1.uri_silver), ("resumen", p_t.uri_silver), ("pred", l_p.uri_silver)):
    local = os.path.join(RUN_DIR, f"_in_{k}.parquet")
    ins[k] = (local, bajar(uri, local), uri)
if ins["malla"][1] != m1.huella_contenido or ins["resumen"][1] != p_t.huella_contenido:
    sys.exit("ALTO: malla v01 o resumen v02 no coinciden con su huella_contenido.")
print("Insumos descargados y verificados")

G = gpd.read_parquet(ins["malla"][0])
G = (G.set_crs(4326) if G.crs is None else G).to_crs(4326).reset_index(drop=True)
R = pd.read_parquet(ins["resumen"][0])
PR = gpd.read_parquet(ins["pred"][0])
PR = (PR.set_crs(4326) if PR.crs is None else PR).to_crs(4326).reset_index(drop=True)
if "source_feature_id" in PR.columns and PR["source_feature_id"].is_unique:
    PR["predio_uid"] = PR["source_feature_id"].astype(str)
else:
    PR["predio_uid"] = "fila_" + PR.index.astype(str)
PR = PR[PR.geometry.notna() & ~PR.geometry.is_empty].reset_index(drop=True)

# ------------------------------------------------------------- 1. celda por punto y contencion
pts = shapely.point_on_surface(PR.geometry.values)
PR["h3"] = [h3.latlng_to_cell(y, x, RES) for x, y in zip(shapely.get_x(pts), shapely.get_y(pts))]
hi_de = pd.Series(np.arange(len(G)), index=G["h3_r9"].values)
if not PR["h3"].isin(hi_de.index).all():
    sys.exit("ALTO: hay predios cuya celda no esta en la malla v01.")
PR["hi"] = hi_de.loc[PR["h3"].values].values

H6 = G[["geometry"]].to_crs(CRS_M)
P6 = PR[["geometry"]].to_crs(CRS_M)
inv = ~P6.is_valid
if inv.any():
    P6.loc[inv, "geometry"] = shapely.make_valid(P6.loc[inv, "geometry"].values)
hg = H6.geometry.values
pg = P6.geometry.values
contenido = shapely.contains(hg[PR["hi"].values], pg)
qa["predios_contenidos_en_su_celda"] = int(contenido.sum())
qa["predios_repartidos"] = int((~contenido).sum())
print(f"Predios contenidos: {contenido.sum():,}; a repartir: {(~contenido).sum():,}")

# ------------------------------------------------------------- 2. pesos por superficie
idx_r = np.where(~contenido)[0]
pares = gpd.sjoin(gpd.GeoDataFrame({"pi": idx_r}, geometry=pg[idx_r], crs=CRS_M),
                  gpd.GeoDataFrame({"hi": np.arange(len(hg))}, geometry=hg, crs=CRS_M),
                  predicate="intersects", how="inner")[["pi", "hi"]].reset_index(drop=True)
pares["a"] = shapely.area(shapely.intersection(pg[pares.pi.values], hg[pares.hi.values]))
pares = pares[pares.a > 0]
pares["w"] = pares.a / pares.groupby("pi")["a"].transform("sum")
sin_pares = np.setdiff1d(idx_r, pares.pi.unique())
W = pd.concat([
    pd.DataFrame({"pi": np.where(contenido)[0], "hi": PR["hi"].values[contenido], "w": 1.0}),
    pares[["pi", "hi", "w"]],
    pd.DataFrame({"pi": sin_pares, "hi": PR["hi"].values[sin_pares], "w": 1.0}),
], ignore_index=True)
W["predio_uid"] = PR["predio_uid"].values[W.pi.values]
W["parcial"] = W.pi.isin(idx_r) & (W.w < 1)
qa["celdas_por_predio_repartido_max"] = int(pares.groupby("pi").size().max()) if len(pares) else 0

# ------------------------------------------------------------- 3. agregados predio -> celda
RP = R[R["predio_uid"].astype(str).isin(set(PR["predio_uid"]))].copy()
RP["predio_uid"] = RP["predio_uid"].astype(str)
num = lambda c: pd.to_numeric(RP[c], errors="coerce").fillna(0) if c in RP.columns else pd.Series(0.0, index=RP.index)
RP["_area"] = num("area_predio_m2")
RP["_pot"] = num("potencial_construccion_m2")
RP["_rem"] = (RP["_pot"] - num("construido_est_m2")).clip(lower=0)
RP["_area_baldio"] = np.where(a_bool(RP["baldio"]) if "baldio" in RP.columns else False, RP["_area"], 0.0)
RP["_dec"] = num("declarado_prorrateado_m2")
VALS = ["_area", "_area_baldio", "_pot", "_rem", "_dec"]
X = W.merge(RP[["predio_uid"] + VALS], on="predio_uid", how="inner")
for c in VALS:
    X[c] = X[c] * X["w"]
ag = X.groupby("hi").agg(area_predios_m2=("_area", "sum"), area_baldios_m2=("_area_baldio", "sum"),
                          potencial_predial_m2=("_pot", "sum"), remanente_predial_m2=("_rem", "sum"),
                          declarado_prorrateado_m2=("_dec", "sum"), n_predios_parciales=("parcial", "sum"))
ag = ag.reindex(np.arange(len(G))).fillna(0)

tot_antes = {c: float(G[c].sum()) for c in ("area_predios_m2", "area_baldios_m2", "potencial_predial_m2",
                                             "remanente_predial_m2", "declarado_prorrateado_m2")}
for c in tot_antes:
    G[c] = ag[c].values.round(2)
G["n_predios_parciales"] = ag["n_predios_parciales"].values.astype("int64")
G["pct_cubierto_catastro"] = np.minimum(1, G["area_predios_m2"] / G["area_hex_m2"]).round(4)
G["asignacion_predios"] = "punto_interior_o_reparto_por_superficie"

# ------------------------------------------------------------- 4. cuadre (totales conservados)
chk = {}
for c, v in tot_antes.items():
    nuevo = float(G[c].sum())
    chk[c] = {"v01": round(v, 1), "v02": round(nuevo, 1)}
    if abs(nuevo - v) > max(1.0, 1e-6 * abs(v)):
        sys.exit(f"ALTO: no se conserva el total de {c}: {chk[c]}")
chk["celdas"] = int(len(G))
chk["celdas_con_predios_v01"] = int((G["n_predios"] > 0).sum())
chk["celdas_con_superficie_predial_v02"] = int((G["area_predios_m2"] > 0).sum())
qa["cuadre"] = chk

# ------------------------------------------------------------- 5. publicar
local = os.path.join(RUN_DIR, os.path.basename(URI))
G.to_parquet(local, index=False)
hc = sha256_archivo(local)
blob = pil.blob(URI.replace(f"gs://{BUCKET}/", ""))
if blob.exists():
    sys.exit(f"ALTO: ya existe {URI}; las versiones no se sobrescriben.")
blob.upload_from_filename(local)

stg_local = os.path.join(RUN_DIR, "_bq_staging.parquet")
pd.DataFrame(G.drop(columns="geometry")).assign(geometry_wkt=shapely.to_wkt(G.geometry.values)).to_parquet(stg_local, index=False)
ruta = f"tmp/bq_staging/{qa['run']}/malla.parquet"
pil.blob(ruta).upload_from_filename(stg_local)
stg_tab = f"{DS}._stg_{qa['run']}_malla".replace("-", "_")
bq.load_table_from_uri(f"gs://{BUCKET}/{ruta}", stg_tab, job_config=bigquery.LoadJobConfig(
    source_format=bigquery.SourceFormat.PARQUET, write_disposition="WRITE_EMPTY")).result()
q(f"CREATE TABLE `{TABLA}` CLUSTER BY h3_r7, h3_r8 AS SELECT * EXCEPT(geometry_wkt), "
  f"ST_GEOGFROMTEXT(geometry_wkt, make_valid => TRUE) AS geometry FROM `{stg_tab}`")
bq.delete_table(stg_tab)
pil.blob(ruta).delete()
os.remove(stg_local)

minx, miny, maxx, maxy = G.total_bounds
limit = (m1.limitaciones + " v02: los predios que no caben en la celda de su punto interior se reparten entre las celdas que "
         "tocan por superficie de interseccion (pesos suman 1; totales conservados) en area_predios_m2, area_baldios_m2, "
         "potencial_predial_m2, remanente_predial_m2 y declarado_prorrateado_m2. Los conteos n_* siguen por punto interior. "
         "El reparto supone potencial uniforme dentro del predio. pct_cubierto_catastro = area_predios_m2 / area de la celda.")
q(f"""INSERT INTO `{DS}.gov_layer_catalog`
  (layer_id, version, estado, clase, geografia, cve_ent, cve_mun, tema, subtema, fuente, autor_institucional, fecha_corte,
   crs_original, n_features, tipo_geometria, bbox, sha256_bronze, huella_geometria, huella_contenido, huella_version,
   capas_hermanas, uri_silver, tabla_bq, licencia, limitaciones, registrado_en, registro_id, zona)
  VALUES (@l, @v, 'vigente', 'geo', @geo, '03', '003', 'planeacion', 'malla-h3-r9', 'twin', @autor, @fecha, 'EPSG:4326',
   @n, 'Polygon', ST_GEOGFROMTEXT(@bbox, make_valid => TRUE), @shab, @hg, @hc, @hv, @herm, @uri, @tabla, @lic, @limit,
   CURRENT_TIMESTAMP(), @rid, 'gold')""",
  [P("l", "STRING", LID), P("v", "STRING", VER), P("geo", "STRING", GEO), P("autor", "STRING", m1.autor_institucional),
   P("fecha", "STRING", m1.fecha_corte), P("n", "INT64", int(len(G))), P("bbox", "STRING", box(minx, miny, maxx, maxy).wkt),
   bigquery.ArrayQueryParameter("shab", "STRING", list(m1.sha256_bronze or [])), P("hg", "STRING", m1.huella_geometria),
   P("hc", "STRING", hc), P("hv", "STRING", sha256_txt(f"{LID}|{VER}|{hc}")),
   bigquery.ArrayQueryParameter("herm", "STRING", []), P("uri", "STRING", URI), P("tabla", "STRING", TABLA),
   P("lic", "STRING", m1.licencia), P("limit", "STRING", limit), P("rid", "STRING", f"{LID}#gold#{hc[:12]}")])
for k, transf in (("malla", "Malla v01: celdas, edificios y zonificacion sin cambio; se recalculan los agregados de predios."),
                  ("resumen", "Valores por predio (potencial, remanente, declarado, baldio) repartidos por peso de superficie."),
                  ("pred", "Geometria de predios para contencion en celda y superficie de interseccion (EPSG:6372).")):
    q(f"""INSERT INTO `{DS}.gov_linaje` (layer_id, version, sha256_origen, uri_origen, transformacion, script, commit_git,
          ejecutado_en) VALUES (@l, @v, @s, @u, @t, @sc, @c, CURRENT_TIMESTAMP())""",
      [P("l", "STRING", LID), P("v", "STRING", VER), P("s", "STRING", ins[k][1]), P("u", "STRING", ins[k][2]),
       P("t", "STRING", transf), P("sc", "STRING", SCRIPT), P("c", "STRING", COMMIT)])
q(f"""UPDATE `{DS}.gov_layer_catalog` SET estado='superseded', limitaciones=CONCAT(IFNULL(limitaciones,''), @nota)
      WHERE layer_id=@l AND version='v01' AND zona='gold'""",
  [P("l", "STRING", LID), P("nota", "STRING", " Reemplazada por v02 (predios grandes repartidos por superficie). Los objetos de v01 se conservan.")])
print(f"Gold malla H3 v02: {len(G):,} celdas -> {URI}")

# ------------------------------------------------------------- 6. calidad
qa["malla_v02"] = {
    "celdas_con_superficie_predial": int((G["area_predios_m2"] > 0).sum()),
    "celdas_con_potencial_predial": int((G["potencial_predial_m2"] > 0).sum()),
    "celdas_cubiertas_catastro_50pct": int((G["pct_cubierto_catastro"] >= 0.5).sum()),
    "celdas_con_edificios_sin_superficie_predial": int(((G["n_edificios"] > 0) & (G["area_predios_m2"] == 0)).sum()),
    "potencial_predial_max_celda_km2": round(float(G["potencial_predial_m2"].max()) / 1e6, 3),
}
qa["fin_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
qa_local = os.path.join(RUN_DIR, "qa_malla_h3_v02.json")
json.dump(qa, open(qa_local, "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
pil.blob(f"trabajo/corridas/{qa['run']}/qa_malla_h3_v02.json").upload_from_filename(qa_local)
for f in os.listdir(RUN_DIR):
    if f.startswith("_in_"):
        os.remove(os.path.join(RUN_DIR, f))
print(json.dumps({k: v for k, v in qa.items() if k not in ("run", "commit_git", "script", "inicio_utc", "fin_utc")},
                 ensure_ascii=False, indent=2, default=str))
print("LISTO: malla H3 v02 registrada; v01 marcada como superseded")
