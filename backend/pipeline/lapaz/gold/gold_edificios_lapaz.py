"""Piloto gemelo La Paz - Gold: edificios con altura, niveles, predio y zona, y resumen de construccion por predio.

Escribe SOLO en el entorno del piloto (gs://bcs2050-twin-lapaz-piloto, bcs2050.twin_lapaz) con las reglas del lake.
Lee en solo lectura: silver del piloto (edificios, alturas) y gold del lake (predios y zonificacion de La Paz).

Uso: python gold_edificios_lapaz.py <commit_git> <carpeta_corrida>
"""
import sys, os, json, hashlib, datetime
import numpy as np, pandas as pd, geopandas as gpd, shapely, rasterio
from rasterio.windows import Window
from rasterio.features import rasterize
from shapely import box
from google.cloud import bigquery, storage

COMMIT, RUN_DIR = sys.argv[1], sys.argv[2]
os.makedirs(RUN_DIR, exist_ok=True)

SCRIPT = "backend/pipeline/lapaz/gold/gold_edificios_lapaz.py"
PROY, BUCKET, DS = "bcs2050", "bcs2050-twin-lapaz-piloto", "bcs2050.twin_lapaz"
GEO, CVE_ENT, CVE_MUN = "03-003", "03", "003"
ALTURA_NIVEL_M = 3.0
CRS_M = "EPSG:6372"

bq = bigquery.Client(project=PROY)
gcs_cli = storage.Client(project=PROY)
gcs = gcs_cli.bucket(BUCKET)
qa = {"run": os.path.basename(RUN_DIR), "commit_git": COMMIT, "script": SCRIPT,
      "inicio_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
      "parametros": {"altura_nivel_m": ALTURA_NIVEL_M, "crs_metrico": CRS_M}}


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
    return list(bq.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=list(params))).result())


def P(n, t, v):
    return bigquery.ScalarQueryParameter(n, t, v)


def ya_registrada(layer_id, version, zona):
    return q(f"SELECT COUNT(*) n FROM `{DS}.gov_layer_catalog` WHERE layer_id=@l AND version=@v AND zona=@z",
             [P("l", "STRING", layer_id), P("v", "STRING", version), P("z", "STRING", zona)])[0].n > 0


def bajar(uri, local):
    b, ruta = uri.replace("gs://", "").split("/", 1)
    gcs_cli.bucket(b).blob(ruta).download_to_filename(local)
    return sha256_archivo(local)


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


def cargar_bq_geo(gdf, tabla, etiqueta):
    stg_local = os.path.join(RUN_DIR, f"_bq_staging_{etiqueta}.parquet")
    pd.DataFrame(gdf.drop(columns="geometry")).assign(geometry_wkt=shapely.to_wkt(gdf.geometry.values)).to_parquet(stg_local, index=False)
    stg_ruta = f"tmp/bq_staging/{qa['run']}/{etiqueta}.parquet"
    gcs.blob(stg_ruta).upload_from_filename(stg_local)
    stg_tab = f"{DS}._stg_{qa['run']}_{etiqueta}".replace("-", "_")
    bq.load_table_from_uri(f"gs://{BUCKET}/{stg_ruta}", stg_tab, job_config=bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.PARQUET, write_disposition="WRITE_EMPTY")).result()
    q(f"CREATE TABLE `{tabla}` AS SELECT * EXCEPT(geometry_wkt), "
      f"ST_GEOGFROMTEXT(geometry_wkt, make_valid => TRUE) AS geometry FROM `{stg_tab}`")
    bq.delete_table(stg_tab)
    gcs.blob(stg_ruta).delete()
    os.remove(stg_local)


def cargar_bq_tab(local, tabla):
    ruta = f"tmp/bq_staging/{qa['run']}/{os.path.basename(local)}"
    gcs.blob(ruta).upload_from_filename(local)
    bq.load_table_from_uri(f"gs://{BUCKET}/{ruta}", tabla, job_config=bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.PARQUET, write_disposition="WRITE_EMPTY")).result()
    gcs.blob(ruta).delete()


# ------------------------------------------------------------- 0. guardas
LID_E, URI_E, TAB_E = nombres("gold", "geo", "cartografia", "edificios", "overture", "20261118", "v01", "parquet")
LID_T, URI_T, TAB_T = nombres("gold", "tab", "catastro", "predios-construccion", "twin", "20261201", "v01", "parquet")
for lid in (LID_E, LID_T):
    if ya_registrada(lid, "v01", "gold"):
        sys.exit(f"ALTO: {lid} v01 ya esta registrada en gold; no se duplica.")

# ------------------------------------------------- 1. insumos (solo lectura)
sil = {r.layer_id: r for r in q(f"SELECT layer_id, uri_silver, huella_contenido, sha256_bronze FROM `{DS}.gov_layer_catalog` "
                                 "WHERE zona='silver' AND estado='vigente' AND version='v01'")}
s_e = sil["03-003_cartografia_edificios_overture_20261118"]
s_r = sil["03-003_cartografia_altura-edificios_google-ob-temporal_2023"]
lake = {r.layer_id: r for r in q("SELECT layer_id, uri_silver, sha256_bronze FROM `bcs2050.gov_control.layer_catalog` "
                                 "WHERE zona='gold' AND estado='vigente' AND cve_mun='003'")}
l_p = lake["03-003_catastro_predios_lapaz-visor_20261030"]
l_z = lake["03-003_ordenamiento_zonificacion_lapaz-visor_20261030"]

ins = {}
for nombre, uri in (("edif", s_e.uri_silver), ("ras", s_r.uri_silver), ("pred", l_p.uri_silver), ("zon", l_z.uri_silver)):
    local = os.path.join(RUN_DIR, "_in_" + os.path.basename(uri))
    ins[nombre] = (local, bajar(uri, local), uri)
for k in ("edif", "ras"):
    esperado = s_e.huella_contenido if k == "edif" else s_r.huella_contenido
    if ins[k][1] != esperado:
        sys.exit(f"ALTO: el archivo silver {ins[k][2]} no coincide con su huella_contenido del catalogo.")
print("Insumos descargados y verificados")

E = gpd.read_parquet(ins["edif"][0]).set_crs(4326, allow_override=True).reset_index(drop=True)
PR = gpd.read_parquet(ins["pred"][0])
ZO = gpd.read_parquet(ins["zon"][0])
if PR.crs is None: PR = PR.set_crs(4326)
if ZO.crs is None: ZO = ZO.set_crs(4326)
PR = PR.reset_index(drop=True)
ZO = ZO.reset_index(drop=True)
n = len(E)

if "source_feature_id" in PR.columns and PR["source_feature_id"].is_unique:
    PR["predio_uid"] = PR["source_feature_id"].astype(str)
    qa["predio_uid"] = "source_feature_id"
else:
    PR["predio_uid"] = "fila_" + PR.index.astype(str)
    qa["predio_uid"] = "fila del archivo gold (source_feature_id no es unico)"

E6 = E.to_crs(CRS_M)
P6 = PR.to_crs(CRS_M)
Z6 = ZO.to_crs(CRS_M)
for g in (P6, Z6):
    inv = ~g.is_valid
    if inv.any():
        g.loc[inv, "geometry"] = shapely.make_valid(g.loc[inv, "geometry"].values)

# -------------------------------- 2. altura por edificio: mediana dentro de la huella
src = rasterio.open(ins["ras"][0])
if str(src.crs) != CRS_M:
    sys.exit(f"ALTO: el raster no esta en {CRS_M}")
geoms = E6.geometry.values
rp = shapely.point_on_surface(geoms)
rx, ry = shapely.get_x(rp), shapely.get_y(rp)
rows, cols = rasterio.transform.rowcol(src.transform, rx, ry)
rows, cols = np.asarray(rows), np.asarray(cols)
TILE = 2048
llave = (np.clip(rows, 0, None) // TILE) * 100000 + (np.clip(cols, 0, None) // TILE)
med = np.full(n, np.nan); p90 = np.full(n, np.nan)
npx = np.zeros(n, dtype=np.int32); npx_con = np.zeros(n, dtype=np.int32)
bnds = shapely.bounds(geoms)
for k in np.unique(llave):
    idx = np.where(llave == k)[0]
    x0, y0 = bnds[idx, 0].min(), bnds[idx, 1].min()
    x1, y1 = bnds[idx, 2].max(), bnds[idx, 3].max()
    r0, c0 = src.index(x0, y1); r1, c1 = src.index(x1, y0)
    r0, c0 = max(0, r0 - 1), max(0, c0 - 1)
    r1, c1 = min(src.height - 1, r1 + 1), min(src.width - 1, c1 + 1)
    if r1 < r0 or c1 < c0:
        continue
    win = Window(c0, r0, c1 - c0 + 1, r1 - r0 + 1)
    arr = src.read(1, window=win)
    lab = rasterize(((geoms[i], int(i) + 1) for i in idx), out_shape=arr.shape,
                    transform=src.window_transform(win), fill=0, dtype="int32", all_touched=False)
    dentro = lab > 0
    if not dentro.any():
        continue
    u, cnt = np.unique(lab[dentro] - 1, return_counts=True)
    npx[u] = cnt
    m = dentro & (arr > 0) & (arr < 255)
    if m.any():
        df = pd.DataFrame({"l": lab[m] - 1, "v": arr[m].astype(float) / 2.0})
        gb = df.groupby("l")["v"]
        s_med, s_p90, s_n = gb.median(), gb.quantile(0.9), gb.size()
        med[s_med.index.values] = s_med.values
        p90[s_p90.index.values] = s_p90.values
        npx_con[s_n.index.values] = s_n.values


def muestrear(xs, ys):
    rr, cc = rasterio.transform.rowcol(src.transform, xs, ys)
    rr, cc = np.asarray(rr), np.asarray(cc)
    out = np.zeros(len(xs), dtype=np.uint8)
    ok = (rr >= 0) & (rr < src.height) & (cc >= 0) & (cc < src.width)
    kk = (rr // TILE) * 100000 + (cc // TILE)
    for k in np.unique(kk[ok]):
        sel = ok & (kk == k)
        a0, b0 = int(k // 100000) * TILE, int(k % 100000) * TILE
        a = src.read(1, window=Window(b0, a0, min(TILE, src.width - b0), min(TILE, src.height - a0)))
        out[sel] = a[rr[sel] - a0, cc[sel] - b0]
    return out


sin_med = np.isnan(med)
vec = np.zeros(n)
if sin_med.any():
    xs, ys = rx[sin_med], ry[sin_med]
    M = np.vstack([muestrear(xs + dx, ys + dy) for dx, dy in
                   [(0, 0), (4, 0), (-4, 0), (0, 4), (0, -4), (4, 4), (4, -4), (-4, 4), (-4, -4)]])
    M = np.where(M == 255, 0, M)
    vec[sin_med] = M.max(axis=0) / 2.0

altura = np.full(n, np.nan)
fuente = np.array(["sin_dato"] * n, dtype=object)
h = E["height"].to_numpy(dtype=float)
nf = E["num_floors"].to_numpy(dtype=float)
m1 = ~np.isnan(h); altura[m1] = h[m1]; fuente[m1] = "overture_height"
m2 = np.isnan(altura) & ~np.isnan(nf); altura[m2] = nf[m2] * ALTURA_NIVEL_M; fuente[m2] = "overture_pisos"
m3 = np.isnan(altura) & ~np.isnan(med); altura[m3] = med[m3]; fuente[m3] = "raster_mediana_huella"
m4 = np.isnan(altura) & (vec > 0); altura[m4] = vec[m4]; fuente[m4] = "raster_vecindad"
niveles = np.where(np.isnan(altura), np.nan, np.maximum(1, np.round(altura / ALTURA_NIVEL_M)))
print("Alturas asignadas")

# ------------------------------------------- 3. predio (mayor interseccion) y zona
pares = gpd.sjoin(gpd.GeoDataFrame({"ei": np.arange(n)}, geometry=E6.geometry.values, crs=CRS_M),
                  gpd.GeoDataFrame({"pi": np.arange(len(P6))}, geometry=P6.geometry.values, crs=CRS_M),
                  predicate="intersects", how="inner")[["ei", "pi"]]
pares["a"] = shapely.area(shapely.intersection(E6.geometry.values[pares.ei.values], P6.geometry.values[pares.pi.values]))
pares = pares[pares.a > 0].sort_values(["ei", "a"], ascending=[True, False]).drop_duplicates("ei")
pi = np.full(n, -1); pi[pares.ei.values] = pares.pi.values
con_predio = pi >= 0

CAMPOS_P = ["predio_uid", "clave_catastral", "zona_instrumento", "zona_clave", "zona_uso", "zona_niveles",
            "zona_altura_max_m", "cvegeo_ageb_2020", "tandeo_zona"]
CAMPOS_P = [c for c in CAMPOS_P if c in PR.columns]
asig = pd.DataFrame({c: pd.Series([None] * n, dtype=object) for c in CAMPOS_P})
for c in CAMPOS_P:
    asig.loc[con_predio, c] = PR[c].to_numpy()[pi[con_predio]]
asig["asignacion_predio"] = np.where(con_predio, "max_interseccion", "sin_predio")
asig["zona_origen"] = np.where(con_predio, "predio", None)

sinp = np.where(~con_predio)[0]
if len(sinp):
    zcols = {"instrumento": "zona_instrumento", "clave": "zona_clave", "uso": "zona_uso",
             "niveles": "zona_niveles", "altura_max_m": "zona_altura_max_m"}
    zcols = {k: v for k, v in zcols.items() if k in ZO.columns}
    pts = gpd.GeoDataFrame({"ei": sinp}, geometry=shapely.point_on_surface(E6.geometry.values[sinp]), crs=CRS_M)
    zz = gpd.sjoin(pts, gpd.GeoDataFrame({"zi": np.arange(len(Z6)), "za": shapely.area(Z6.geometry.values)},
                                         geometry=Z6.geometry.values, crs=CRS_M), predicate="within", how="inner")
    zz = zz.sort_values(["ei", "za"]).drop_duplicates("ei")
    for k, v in zcols.items():
        asig.loc[zz.ei.values, v] = ZO[k].to_numpy()[zz.zi.values]
    asig.loc[zz.ei.values, "zona_origen"] = "zonificacion"

for c in asig.columns:
    if c in ("zona_niveles", "zona_altura_max_m"):
        asig[c] = pd.to_numeric(asig[c], errors="coerce")
    else:
        asig[c] = asig[c].astype("string")
zn = asig["zona_niveles"].to_numpy(dtype=float) if "zona_niveles" in asig.columns else np.full(n, np.nan)
excede = (~np.isnan(niveles)) & (~np.isnan(zn)) & (niveles > zn)
print("Predios y zonas asignados")

# ------------------------------------------------------------- 4. gold edificios
G = gpd.GeoDataFrame({
    "overture_id": E["overture_id"].values, "fuente_primaria": E["fuente_primaria"].values, "fuentes": E["fuentes"].values,
    "num_floors": nf, "class": E["class"].values, "subtype": E["subtype"].values, "area_m2": E["area_m2"].values,
    "altura_m": np.round(altura, 2), "altura_p90_m": np.round(p90, 2), "altura_fuente": fuente,
    "n_pixeles_huella": npx, "n_pixeles_con_altura": npx_con, "niveles_est": niveles,
    "area_construida_est_m2": np.round(E["area_m2"].values * niveles, 2),
    "altura_atipica": (~np.isnan(altura)) & ((altura > 100) | (altura < 2)),
    "excede_niveles_norma": excede,
}, geometry=E.geometry.values, crs=4326)
for c in asig.columns:
    G[c] = asig[c].values
G["cve_ent"], G["cve_mun"] = CVE_ENT, CVE_MUN

local_e = os.path.join(RUN_DIR, os.path.basename(URI_E))
G.to_parquet(local_e, index=False)
hc_e = sha256_archivo(local_e)
hg_e = sha256_txt("".join(sorted(hashlib.sha256(w).hexdigest() for w in shapely.to_wkb(G.geometry.values))))
subir(local_e, URI_E)
cargar_bq_geo(G, TAB_E, "edificios")

dist_fuente = pd.Series(fuente).value_counts().to_dict()
n_sin = int(dist_fuente.get("sin_dato", 0))
minx, miny, maxx, maxy = G.total_bounds
registrar_catalogo({
    "layer_id": LID_E, "version": "v01", "clase": "geo", "tema": "cartografia", "subtema": "edificios",
    "fuente": "overture", "autor": "Overture Maps Foundation; alturas Google Research - Open Buildings; predios y zonificacion Ayuntamiento de La Paz (visor SIG)",
    "fecha_corte": "20261118", "crs": "OGC:CRS84", "n": int(len(G)),
    "tipo_geom": "MultiPolygon|Polygon", "bbox_wkt": box(minx, miny, maxx, maxy).wkt,
    "sha_bronze": list(dict.fromkeys(list(s_e.sha256_bronze) + list(s_r.sha256_bronze))),
    "hg": hg_e, "hc": hc_e, "hv": sha256_txt(f"{LID_E}|v01|{hc_e}"), "uri": URI_E, "tabla": TAB_E,
    "licencia": "ODbL 1.0 (huellas Overture) + CC BY 4.0 (alturas Open Buildings)",
    "registro_id": f"{LID_E}#gold#{s_e.sha256_bronze[0][:12]}", "zona": "gold",
    "limitaciones": ("Altura por prioridad: height de Overture > num_floors x 3 m > mediana del raster Open Buildings 2023 dentro "
                     "de la huella > maximo del raster en un radio de 4 m del punto interior > sin dato (NULL; no se inventa). "
                     f"{n_sin} edificios sin altura. El raster subestima edificios de mas de 2 pisos (correlacion 0.79, diferencia "
                     "mediana 5.5 m contra num_floors). niveles_est = max(1, round(altura / 3 m)). Predio por mayor superficie de "
                     "interseccion (EPSG:6372); sin predio, zona por punto interior en la zonificacion (la de menor area si hay "
                     "traslape). Predios y zonificacion del visor municipal (interinos, no oficiales). Huellas con algoritmo del piloto."),
})
registrar_linaje(LID_E, "v01",
                 [(ins["edif"][1], ins["edif"][2]), (ins["ras"][1], ins["ras"][2]),
                  (ins["pred"][1], ins["pred"][2]), (ins["zon"][1], ins["zon"][2])],
                 "Altura por prioridad (Overture height, num_floors x 3 m, mediana del raster dentro de la huella, vecindad 4 m); "
                 "niveles y area construida estimados; predio por mayor interseccion en EPSG:6372; zona del predio o, sin predio, "
                 "de la zonificacion por punto interior; marca excede_niveles_norma y altura_atipica.")
print(f"Gold edificios: {len(G):,} -> {URI_E}")

# ---------------------------------------------------- 5. resumen por predio
G["con_altura"] = ~np.isnan(altura)
G["construido_supuesto_m2"] = np.where(np.isnan(altura), G["area_m2"].values * 1.0, 0.0)
agg = G[G["asignacion_predio"] == "max_interseccion"].groupby("predio_uid").agg(
    n_edificios=("overture_id", "size"),
    huella_total_m2=("area_m2", "sum"),
    construido_medido_m2=("area_construida_est_m2", "sum"),
    construido_supuesto_m2=("construido_supuesto_m2", "sum"),
    n_edificios_con_altura=("con_altura", "sum"),
    n_excede_niveles_norma=("excede_niveles_norma", "sum"),
).reset_index()

CAMPOS_R = ["predio_uid", "clave_catastral", "clave_repetida", "baldio", "uso_catastral", "zona_instrumento", "zona_clave",
            "zona_uso", "zona_niveles", "zona_cus", "area_m2", "area_construccion_declarada_m2", "potencial_construccion_m2",
            "remanente_construccion_m2", "cvegeo_manzana_2020", "cvegeo_ageb_2020", "tandeo_zona", "tandeo_dias"]
CAMPOS_R = [c for c in CAMPOS_R if c in PR.columns]
R = pd.DataFrame(PR[CAMPOS_R]).merge(agg, on="predio_uid", how="left")
for c in ("n_edificios", "huella_total_m2", "construido_medido_m2", "construido_supuesto_m2", "n_edificios_con_altura", "n_excede_niveles_norma"):
    R[c] = R[c].fillna(0)
R = R.rename(columns={"area_m2": "area_predio_m2"})
R["construido_est_m2"] = (R["construido_medido_m2"] + R["construido_supuesto_m2"]).round(2)
R["supuesto_1_nivel"] = R["construido_supuesto_m2"] > 0
pot = pd.to_numeric(R.get("potencial_construccion_m2"), errors="coerce")
dec = pd.to_numeric(R.get("area_construccion_declarada_m2"), errors="coerce")
R["remanente_est_m2"] = (pot - R["construido_est_m2"]).round(2)
R["cobertura_huella"] = (R["huella_total_m2"] / pd.to_numeric(R["area_predio_m2"], errors="coerce")).round(4)
R["diferencia_vs_declarado_pct"] = np.where(dec > 0, ((R["construido_est_m2"] - dec) / dec * 100).round(1), np.nan)
R["pct_edificios_con_altura_medida"] = np.where(R["n_edificios"] > 0, (100 * R["n_edificios_con_altura"] / R["n_edificios"]).round(1), np.nan)
R["sobreconstruido_vs_potencial"] = (pot > 0) & (R["construido_est_m2"] > 1.5 * pot)
R["cve_ent"], R["cve_mun"] = CVE_ENT, CVE_MUN
for c in R.columns:
    if R[c].dtype == object:
        R[c] = R[c].astype("string")

local_t = os.path.join(RUN_DIR, os.path.basename(URI_T))
R.to_parquet(local_t, index=False)
hc_t = sha256_archivo(local_t)
subir(local_t, URI_T)
cargar_bq_tab(local_t, TAB_T)

registrar_catalogo({
    "layer_id": LID_T, "version": "v01", "clase": "tab", "tema": "catastro", "subtema": "predios-construccion",
    "fuente": "twin", "autor": "BCS 2050 - piloto gemelo digital La Paz (derivado)", "fecha_corte": "20261201",
    "crs": None, "n": int(len(R)), "tipo_geom": None, "bbox_wkt": box(minx, miny, maxx, maxy).wkt,
    "sha_bronze": list(dict.fromkeys(list(s_e.sha256_bronze) + list(s_r.sha256_bronze) + list(l_p.sha256_bronze))),
    "hg": None, "hc": hc_t, "hv": sha256_txt(f"{LID_T}|v01|{hc_t}"), "uri": URI_T, "tabla": TAB_T,
    "licencia": "ODbL 1.0 + CC BY 4.0 (insumos)", "registro_id": f"{LID_T}#gold#{hc_t[:12]}", "zona": "gold",
    "limitaciones": ("Una fila por predio del gold del lake (190,985). construido_est_m2 = suma de area_construida_est_m2 de los "
                     "edificios con altura + area de huella de los edificios sin altura contados como 1 nivel (supuesto explicito, "
                     "marcado en supuesto_1_nivel y construido_supuesto_m2). remanente_est_m2 = potencial_construccion_m2 del lake "
                     "menos construido_est_m2. Las alturas del raster subestiman edificios altos: el construido puede estar "
                     "subestimado en zonas densas. Predios del visor municipal (interinos)."),
})
registrar_linaje(LID_T, "v01", [(hc_e, URI_E), (ins["pred"][1], ins["pred"][2])],
                 "Agregacion por predio de los edificios gold (asignacion por mayor interseccion); supuesto de 1 nivel para "
                 "edificios sin altura; remanente contra potencial_construccion_m2 del gold del lake.")
print(f"Gold resumen por predio: {len(R):,} -> {URI_T}")

# ------------------------------------------------------------------- 6. calidad
con_ed = R["n_edificios"] > 0
qa["edificios"] = {
    "total": int(n), "altura_fuente": {k: int(v) for k, v in dist_fuente.items()},
    "pct_sin_altura": round(100 * n_sin / n, 2),
    "altura_m_mediana": float(np.nanmedian(altura)), "altura_m_p90": float(np.nanpercentile(altura, 90)),
    "niveles": pd.Series(niveles).value_counts(dropna=False).sort_index().head(10).to_dict(),
    "sin_predio": int((~con_predio).sum()), "pct_sin_predio": round(100 * (~con_predio).sum() / n, 2),
    "zona_origen": pd.Series(asig["zona_origen"]).value_counts(dropna=False).to_dict(),
    "excede_niveles_norma": int(excede.sum()), "altura_atipica": int(G["altura_atipica"].sum()),
}
qa["predios"] = {
    "total": int(len(R)), "con_edificios": int(con_ed.sum()), "sin_edificios": int((~con_ed).sum()),
    "con_supuesto_1_nivel": int(R["supuesto_1_nivel"].sum()),
    "sobreconstruido_vs_potencial_1_5x": int(R["sobreconstruido_vs_potencial"].sum()),
    "construido_est_total_km2": round(float(R["construido_est_m2"].sum()) / 1e6, 3),
    "declarado_total_km2": round(float(dec.sum()) / 1e6, 3),
    "potencial_total_km2": round(float(pot.sum()) / 1e6, 3),
    "remanente_est_total_km2": round(float(R["remanente_est_m2"].sum()) / 1e6, 3),
}
muestra = G.sample(min(20, len(G)), random_state=2050)[["overture_id", "fuente_primaria", "area_m2", "altura_m", "altura_fuente",
                                                         "niveles_est", "clave_catastral", "zona_clave"]]
muestra.to_csv(os.path.join(RUN_DIR, "muestra_20_edificios.csv"), index=False, encoding="utf-8")
R[R["sobreconstruido_vs_potencial"]].head(500).to_csv(os.path.join(RUN_DIR, "predios_sobreconstruidos.csv"), index=False, encoding="utf-8")
qa["fin_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
json.dump(qa, open(os.path.join(RUN_DIR, "qa_gold.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
for f in ("qa_gold.json", "muestra_20_edificios.csv", "predios_sobreconstruidos.csv"):
    gcs.blob(f"trabajo/corridas/{qa['run']}/{f}").upload_from_filename(os.path.join(RUN_DIR, f))
for f in os.listdir(RUN_DIR):
    if f.startswith("_in_"):
        os.remove(os.path.join(RUN_DIR, f))
print(json.dumps({k: qa[k] for k in ("edificios", "predios")}, ensure_ascii=False, indent=2, default=str))
print("LISTO: gold de edificios y resumen por predio registrados en el piloto")
