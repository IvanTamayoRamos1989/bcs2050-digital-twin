"""Piloto gemelo La Paz - Gold: predios depurados (sin poligonos repetidos ni traslapes) + malla H3 r9 v03.

Problema: en el catastro del visor municipal el mismo poligono aparece con varias claves (hasta 132), hay poligonos casi
iguales y predios dibujados encima de otros (subdivisiones sobre el lote padre). Eso infla superficie y potencial.

Depuracion (EPSG:6372):
  1. Duplicado exacto: misma geometria a 1 cm -> un solo poligono con todas sus claves.
  2. Casi igual: IoU >= 0.95 entre poligonos -> se fusionan en un grupo (geometria del miembro mas grande).
  3. Traslape: si dos grupos se traslapan (>= 1 m2) y no son casi iguales, la parte comun se le quita al mas grande
     (el lote padre queda solo con lo que no esta subdividido). Resultado: cada m2 del territorio cuenta una vez.
  Valores por grupo: potencial = max de las claves x (area limpia / area original); construido y declarado se suman
  (cada clave declara su unidad); baldio solo si todas las claves son baldias.
Salidas:
  - gold geo 03-003_catastro_predios-depurados_twin_20261201 v01 (una fila por poligono unico, con sus claves).
  - gold geo 03-003_planeacion_malla-h3-r9_twin_20261201 v03 (agregados de predios con la capa depurada; v02 -> superseded).
Escribe SOLO en el entorno del piloto. No modifica el lake.

Uso: python gold_predios_depurados_lapaz.py <commit_git> <carpeta_corrida>
"""
import sys, os, json, hashlib, datetime
import numpy as np, pandas as pd, geopandas as gpd, shapely, h3
from shapely import box
from google.cloud import bigquery, storage

COMMIT, RUN_DIR = sys.argv[1], sys.argv[2]
os.makedirs(RUN_DIR, exist_ok=True)

SCRIPT = "backend/pipeline/lapaz/gold/gold_predios_depurados_lapaz.py"
PROY, BUCKET, DS = "bcs2050", "bcs2050-twin-lapaz-piloto", "bcs2050.twin_lapaz"
GEO, CRS_M, RES = "03-003", "EPSG:6372", 9
IOU_CASI_IGUAL = 0.95
TRASLAPE_MIN_M2 = 1.0
PRECISION_M = 0.01

LID_D = "03-003_catastro_predios-depurados_twin_20261201"
URI_D = f"gs://{BUCKET}/gold/geo/catastro/predios-depurados/{GEO}/{LID_D}/v01/{LID_D}_v01.parquet"
TAB_D = f"{DS}.gold_geo__03_003__catastro__predios_depurados__twin__20261201__v01"
LID_M = "03-003_planeacion_malla-h3-r9_twin_20261201"
URI_M = f"gs://{BUCKET}/gold/geo/planeacion/malla-h3-r9/{GEO}/{LID_M}/v03/{LID_M}_v03.parquet"
TAB_M = f"{DS}.gold_geo__03_003__planeacion__malla_h3_r9__twin__20261201__v03"

bq = bigquery.Client(project=PROY)
gcs = storage.Client(project=PROY)
pil = gcs.bucket(BUCKET)
qa = {"run": os.path.basename(RUN_DIR), "commit_git": COMMIT, "script": SCRIPT,
      "inicio_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
      "parametros": {"iou_casi_igual": IOU_CASI_IGUAL, "traslape_min_m2": TRASLAPE_MIN_M2, "precision_m": PRECISION_M}}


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


def poligonal(g):
    if g is None or g.is_empty:
        return shapely.Polygon()
    if g.geom_type in ("Polygon", "MultiPolygon"):
        return g
    partes = [p for p in shapely.get_parts(g) if p.geom_type in ("Polygon", "MultiPolygon") and not p.is_empty]
    return shapely.union_all(partes) if partes else shapely.Polygon()


def publicar_geo(gdf, uri, tabla, etiqueta, cluster=None):
    local = os.path.join(RUN_DIR, os.path.basename(uri))
    gdf.to_parquet(local, index=False)
    hc = sha256_archivo(local)
    blob = pil.blob(uri.replace(f"gs://{BUCKET}/", ""))
    if blob.exists():
        sys.exit(f"ALTO: ya existe {uri}; las versiones no se sobrescriben.")
    blob.upload_from_filename(local)
    stg_local = os.path.join(RUN_DIR, f"_bq_{etiqueta}.parquet")
    pd.DataFrame(gdf.drop(columns="geometry")).assign(geometry_wkt=shapely.to_wkt(gdf.geometry.values)).to_parquet(stg_local, index=False)
    ruta = f"tmp/bq_staging/{qa['run']}/{etiqueta}.parquet"
    pil.blob(ruta).upload_from_filename(stg_local)
    stg_tab = f"{DS}._stg_{qa['run']}_{etiqueta}".replace("-", "_")
    bq.load_table_from_uri(f"gs://{BUCKET}/{ruta}", stg_tab, job_config=bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.PARQUET, write_disposition="WRITE_EMPTY")).result()
    cl = f"CLUSTER BY {cluster} " if cluster else ""
    q(f"CREATE TABLE `{tabla}` {cl}AS SELECT * EXCEPT(geometry_wkt), "
      f"ST_GEOGFROMTEXT(geometry_wkt, make_valid => TRUE) AS geometry FROM `{stg_tab}`")
    bq.delete_table(stg_tab)
    pil.blob(ruta).delete()
    os.remove(stg_local)
    return hc


def registrar(layer_id, version, subtema, tema, n, gdf, hc, hg, sha_bronze, autor, licencia, limit, uri, tabla):
    minx, miny, maxx, maxy = gdf.total_bounds
    q(f"""INSERT INTO `{DS}.gov_layer_catalog`
      (layer_id, version, estado, clase, geografia, cve_ent, cve_mun, tema, subtema, fuente, autor_institucional, fecha_corte,
       crs_original, n_features, tipo_geometria, bbox, sha256_bronze, huella_geometria, huella_contenido, huella_version,
       capas_hermanas, uri_silver, tabla_bq, licencia, limitaciones, registrado_en, registro_id, zona)
      VALUES (@l, @v, 'vigente', 'geo', @geo, '03', '003', @tema, @sub, 'twin', @autor, '20261201', 'EPSG:4326', @n,
       'Polygon|MultiPolygon', ST_GEOGFROMTEXT(@bbox, make_valid => TRUE), @shab, @hg, @hc, @hv, @herm, @uri, @tabla, @lic,
       @limit, CURRENT_TIMESTAMP(), @rid, 'gold')""",
      [P("l", "STRING", layer_id), P("v", "STRING", version), P("geo", "STRING", GEO), P("tema", "STRING", tema),
       P("sub", "STRING", subtema), P("autor", "STRING", autor), P("n", "INT64", int(n)),
       P("bbox", "STRING", box(minx, miny, maxx, maxy).wkt), bigquery.ArrayQueryParameter("shab", "STRING", sha_bronze),
       P("hg", "STRING", hg), P("hc", "STRING", hc), P("hv", "STRING", sha256_txt(f"{layer_id}|{version}|{hc}")),
       bigquery.ArrayQueryParameter("herm", "STRING", []), P("uri", "STRING", uri), P("tabla", "STRING", tabla),
       P("lic", "STRING", licencia), P("limit", "STRING", limit), P("rid", "STRING", f"{layer_id}#gold#{hc[:12]}")])


def linaje(layer_id, version, origenes):
    for sha, uri, transf in origenes:
        q(f"""INSERT INTO `{DS}.gov_linaje` (layer_id, version, sha256_origen, uri_origen, transformacion, script, commit_git,
              ejecutado_en) VALUES (@l, @v, @s, @u, @t, @sc, @c, CURRENT_TIMESTAMP())""",
          [P("l", "STRING", layer_id), P("v", "STRING", version), P("s", "STRING", sha), P("u", "STRING", uri),
           P("t", "STRING", transf), P("sc", "STRING", SCRIPT), P("c", "STRING", COMMIT)])


# ------------------------------------------------------------- 0. guardas e insumos
for lid, ver in ((LID_D, "v01"), (LID_M, "v03")):
    if q(f"SELECT 1 FROM `{DS}.gov_layer_catalog` WHERE layer_id=@l AND version=@v AND zona='gold'",
         [P("l", "STRING", lid), P("v", "STRING", ver)]):
        sys.exit(f"ALTO: {lid} {ver} ya esta registrada; no se duplica.")
cat = {(r.layer_id, r.version): r for r in q(f"SELECT * FROM `{DS}.gov_layer_catalog` WHERE zona='gold' AND estado='vigente'")}
m2 = cat.get((LID_M, "v02"))
p_t = cat.get(("03-003_catastro_predios-construccion_twin_20261201", "v02"))
if not m2 or not p_t:
    sys.exit("ALTO: no encuentro malla v02 o resumen de predios v02 vigentes.")
l_p = q("SELECT uri_silver, sha256_bronze, autor_institucional FROM `bcs2050.gov_control.layer_catalog` WHERE zona='gold' "
        "AND estado='vigente' AND version='v01' AND layer_id='03-003_catastro_predios_lapaz-visor_20261030'")[0]
ins = {}
for k, uri in (("malla", m2.uri_silver), ("resumen", p_t.uri_silver), ("pred", l_p.uri_silver)):
    local = os.path.join(RUN_DIR, f"_in_{k}.parquet")
    ins[k] = (local, bajar(uri, local), uri)
if ins["malla"][1] != m2.huella_contenido or ins["resumen"][1] != p_t.huella_contenido:
    sys.exit("ALTO: malla v02 o resumen v02 no coinciden con su huella_contenido.")
print("Insumos descargados y verificados")

PR = gpd.read_parquet(ins["pred"][0])
PR = (PR.set_crs(4326) if PR.crs is None else PR).to_crs(4326).reset_index(drop=True)
if "source_feature_id" in PR.columns and PR["source_feature_id"].is_unique:
    PR["predio_uid"] = PR["source_feature_id"].astype(str)
else:
    PR["predio_uid"] = "fila_" + PR.index.astype(str)
qa["predios_sin_geometria"] = int((PR.geometry.isna() | PR.geometry.is_empty).sum())
PR = PR[PR.geometry.notna() & ~PR.geometry.is_empty].reset_index(drop=True)
R = pd.read_parquet(ins["resumen"][0])
R["predio_uid"] = R["predio_uid"].astype(str)
R = R.set_index("predio_uid").reindex(PR["predio_uid"]).reset_index()
n = len(PR)

# ------------------------------------------------------------- 1. duplicados exactos
g6 = PR.to_crs(CRS_M).geometry.to_numpy()
inv = ~shapely.is_valid(g6)
g6[inv] = shapely.make_valid(g6[inv])
g6 = np.array([poligonal(g) for g in g6], dtype=object)
g6 = shapely.normalize(shapely.set_precision(g6, PRECISION_M))
llave = np.array([hashlib.sha1(w).hexdigest() for w in shapely.to_wkb(g6)])
ex_id, ex_llaves = pd.factorize(llave)
n_ex = len(ex_llaves)
primero = pd.Series(np.arange(n)).groupby(ex_id).first().values
RG = g6[primero]
RA = shapely.area(RG)
qa["registros"] = n
qa["geometrias_exactas_unicas"] = int(n_ex)
print(f"Registros: {n:,}; geometrias exactas unicas: {n_ex:,}")

# ------------------------------------------------------------- 2. casi iguales (IoU) y traslapes
tree = shapely.STRtree(RG)
pares = []
for pred in ("overlaps", "contains"):
    a, b = tree.query(RG, predicate=pred)
    pares.append(np.column_stack([a, b]))
pares = np.unique(np.sort(np.vstack(pares), axis=1), axis=0)
pares = pares[pares[:, 0] != pares[:, 1]]
inter = shapely.area(shapely.intersection(RG[pares[:, 0]], RG[pares[:, 1]]))
amin = np.minimum(RA[pares[:, 0]], RA[pares[:, 1]])
iou = inter / np.maximum(RA[pares[:, 0]] + RA[pares[:, 1]] - inter, 1e-9)
qa["pares_con_interior_comun"] = int(len(pares))

padre = np.arange(n_ex)


def raiz(i):
    while padre[i] != i:
        padre[i] = padre[padre[i]]
        i = padre[i]
    return i


casi = iou >= IOU_CASI_IGUAL
for i, j in pares[casi]:
    ri, rj = raiz(i), raiz(j)
    if ri != rj:
        padre[max(ri, rj)] = min(ri, rj)
grupo_ex = np.array([raiz(i) for i in range(n_ex)])
gid_de_ex, _ = pd.factorize(grupo_ex)
n_g = int(gid_de_ex.max()) + 1
dfx = pd.DataFrame({"ex": np.arange(n_ex), "g": gid_de_ex, "a": RA})
rep_ex = dfx.sort_values(["g", "a"], ascending=[True, False]).drop_duplicates("g").set_index("g")["ex"].sort_index().values
GG = RG[rep_ex].copy()
GA = shapely.area(GG)
qa["pares_casi_iguales"] = int(casi.sum())
qa["poligonos_unicos"] = n_g
print(f"Poligonos unicos tras fusionar casi iguales: {n_g:,}")

# traslapes entre grupos distintos -> se recortan del mas grande
pg = np.column_stack([gid_de_ex[pares[:, 0]], gid_de_ex[pares[:, 1]]])
pg = np.unique(np.sort(pg[pg[:, 0] != pg[:, 1]], axis=1), axis=0)
if len(pg):
    it = shapely.area(shapely.intersection(GG[pg[:, 0]], GG[pg[:, 1]]))
    io = it / np.maximum(GA[pg[:, 0]] + GA[pg[:, 1]] - it, 1e-9)
    ok = (it >= TRASLAPE_MIN_M2) & (io < IOU_CASI_IGUAL)
    pg, it = pg[ok], it[ok]
grande = np.where(GA[pg[:, 0]] >= GA[pg[:, 1]], pg[:, 0], pg[:, 1]) if len(pg) else np.array([], dtype=int)
chico = np.where(GA[pg[:, 0]] >= GA[pg[:, 1]], pg[:, 1], pg[:, 0]) if len(pg) else np.array([], dtype=int)
GL = GG.copy()
recortes = pd.DataFrame({"g": grande, "c": chico}).groupby("g")["c"].apply(list)
for g, cs in recortes.items():
    GL[g] = poligonal(shapely.make_valid(shapely.difference(GG[g], shapely.union_all(GG[cs]))))
GLA = shapely.area(GL)
qa["pares_traslape_recortados"] = int(len(pg))
qa["poligonos_recortados"] = int(len(recortes))
qa["poligonos_absorbidos_por_subdivision"] = int(((GLA < 1) & (GA >= 1)).sum())
print(f"Traslapes recortados: {len(pg):,} pares en {len(recortes):,} poligonos")

# ------------------------------------------------------------- 3. valores por poligono unico
g_de_reg = gid_de_ex[ex_id]
num = lambda c: pd.to_numeric(R[c], errors="coerce") if c in R.columns else pd.Series(np.nan, index=R.index)
V = pd.DataFrame({
    "g": g_de_reg, "predio_uid": PR["predio_uid"].values,
    "clave": PR["clave_catastral"].astype("string").fillna("").values if "clave_catastral" in PR.columns else "",
    "pot": num("potencial_construccion_m2").values, "cons": num("construido_est_m2").fillna(0).values,
    "dec": num("declarado_prorrateado_m2").fillna(0).values, "nedif": num("n_edificios").fillna(0).values,
    "baldio": a_bool(R["baldio"]).values if "baldio" in R.columns else False,
})
for c in ("zona_instrumento", "zona_clave", "zona_uso", "zona_niveles", "zona_restrictiva_tipo"):
    V[c] = R[c].values if c in R.columns else None
V["_ord"] = V["pot"].fillna(-1)
lider = V.sort_values(["g", "_ord"], ascending=[True, False]).drop_duplicates("g").set_index("g").sort_index()
agg = V.groupby("g").agg(n_claves=("predio_uid", "size"), potencial_original_m2=("pot", "max"),
                         construido_est_m2=("cons", "sum"), declarado_prorrateado_m2=("dec", "sum"),
                         n_edificios=("nedif", "sum"), baldio=("baldio", "all")).sort_index()
claves = V.groupby("g")["clave"].apply(lambda s: "|".join(sorted(set(x for x in s if x)))).sort_index()
uids = V.groupby("g")["predio_uid"].apply(lambda s: "|".join(sorted(s))).sort_index()
n_ex_por_g = pd.Series(gid_de_ex).value_counts().sort_index()
reg_por_ex = pd.Series(ex_id).value_counts()
dup_exacto = pd.Series(reg_por_ex.reindex(np.arange(n_ex)).values > 1).groupby(gid_de_ex).any().sort_index()

fac = np.where(GA > 0, GLA / GA, 0.0)
D = pd.DataFrame({"geom_uid": [f"{GEO}-pu-{hashlib.sha1(w).hexdigest()[:16]}" for w in shapely.to_wkb(GG)]})
D["n_claves"] = agg["n_claves"].values
D["claves_catastrales"] = claves.values
D["predio_uids"] = uids.values
D["dup_exacto"] = dup_exacto.values
D["casi_igual"] = n_ex_por_g.values > 1
D["recortado_por_traslape"] = GLA < GA - TRASLAPE_MIN_M2
D["tipo"] = np.select([D["dup_exacto"] | D["casi_igual"], D["recortado_por_traslape"]], ["repetido", "recortado"], "unico")
D.loc[(D["dup_exacto"] | D["casi_igual"]) & D["recortado_por_traslape"], "tipo"] = "repetido_y_recortado"
D["area_original_m2"] = GA.round(2)
D["area_limpia_m2"] = GLA.round(2)
D["potencial_original_m2"] = agg["potencial_original_m2"].values
D["potencial_limpio_m2"] = (agg["potencial_original_m2"].values * fac).round(2)
D["construido_est_m2"] = agg["construido_est_m2"].values.round(2)
D["remanente_limpio_m2"] = np.clip(D["potencial_limpio_m2"] - D["construido_est_m2"], 0, None).round(2)
D["declarado_prorrateado_m2"] = agg["declarado_prorrateado_m2"].values.round(2)
D["n_edificios"] = agg["n_edificios"].values.astype("int64")
D["baldio"] = agg["baldio"].values
for c in ("zona_instrumento", "zona_clave", "zona_uso", "zona_restrictiva_tipo"):
    D[c] = lider[c].astype("string").values
D["zona_niveles"] = pd.to_numeric(lider["zona_niveles"], errors="coerce").values
D["cve_ent"], D["cve_mun"] = "03", "003"
D = gpd.GeoDataFrame(D, geometry=gpd.GeoSeries(GL, crs=CRS_M).to_crs(4326).values, crs=4326)

qa["depuracion"] = {
    "area_registros_km2": round(float(shapely.area(g6).sum()) / 1e6, 2),
    "area_poligonos_unicos_km2": round(float(GA.sum()) / 1e6, 2),
    "area_limpia_km2": round(float(GLA.sum()) / 1e6, 2),
    "potencial_registros_km2": round(float(V["pot"].sum()) / 1e6, 2),
    "potencial_limpio_km2": round(float(D["potencial_limpio_m2"].sum()) / 1e6, 2),
    "construido_est_km2": round(float(D["construido_est_m2"].sum()) / 1e6, 2),
    "por_tipo": {str(k): int(v) for k, v in D["tipo"].value_counts().items()},
    "max_claves_en_un_poligono": int(D["n_claves"].max()),
}
print(json.dumps(qa["depuracion"], ensure_ascii=False, indent=2))
D.sort_values("n_claves", ascending=False).head(200).drop(columns="geometry").to_csv(
    os.path.join(RUN_DIR, "poligonos_mas_repetidos.csv"), index=False, encoding="utf-8")

# ------------------------------------------------------------- 4. malla v03
G = gpd.read_parquet(ins["malla"][0])
G = (G.set_crs(4326) if G.crs is None else G).to_crs(4326).reset_index(drop=True)
H6 = G.to_crs(CRS_M).geometry.to_numpy()
hi_de = pd.Series(np.arange(len(G)), index=G["h3_r9"].values)
# poligonos absorbidos por subdivision se ubican con su geometria original (aportan declarado; su superficie limpia es ~0)
GASIG = np.where(GLA >= TRASLAPE_MIN_M2, GL, GG)
idx_v = np.where(GA > 0)[0]
qa["poligonos_sin_area"] = int((GA <= 0).sum())
pts = gpd.GeoSeries(shapely.point_on_surface(GASIG[idx_v]), crs=CRS_M).to_crs(4326).values
celda = np.array([h3.latlng_to_cell(shapely.get_y(p), shapely.get_x(p), RES) for p in pts])
fuera = ~pd.Series(celda).isin(hi_de.index).values
if fuera.any():
    sys.exit(f"ALTO: {int(fuera.sum())} poligonos depurados con celda fuera de la malla.")
hi_p = hi_de.loc[celda].values
cont = shapely.contains(H6[hi_p], GASIG[idx_v])
rep = idx_v[~cont]
pp = gpd.sjoin(gpd.GeoDataFrame({"gi": rep}, geometry=GASIG[rep], crs=CRS_M),
               gpd.GeoDataFrame({"hi": np.arange(len(H6))}, geometry=H6, crs=CRS_M),
               predicate="intersects", how="inner")[["gi", "hi"]].reset_index(drop=True)
pp["a"] = shapely.area(shapely.intersection(GASIG[pp.gi.values], H6[pp.hi.values]))
pp = pp[pp.a > 0]
pp["w"] = pp.a / pp.groupby("gi")["a"].transform("sum")
sin = np.setdiff1d(rep, pp.gi.unique())
pos = pd.Series(np.arange(len(idx_v)), index=idx_v)
W = pd.concat([pd.DataFrame({"gi": idx_v[cont], "hi": hi_p[cont], "w": 1.0}), pp[["gi", "hi", "w"]],
               pd.DataFrame({"gi": sin, "hi": hi_p[pos.loc[sin].values] if len(sin) else [], "w": 1.0})], ignore_index=True)
W["parcial"] = W["w"] < 1
VAL = {"area_predios_m2": D["area_limpia_m2"].values,
       "area_baldios_m2": np.where(D["baldio"].values, D["area_limpia_m2"].values, 0.0),
       "potencial_predial_m2": np.nan_to_num(D["potencial_limpio_m2"].values.astype(float)),
       "remanente_predial_m2": np.nan_to_num(D["remanente_limpio_m2"].values.astype(float)),
       "declarado_prorrateado_m2": D["declarado_prorrateado_m2"].values}
for c, v in VAL.items():
    W[c] = v[W.gi.values] * W.w
ag = W.groupby("hi").agg(**{c: (c, "sum") for c in VAL}, n_predios_parciales=("parcial", "sum")).reindex(np.arange(len(G))).fillna(0)

brutos = {c: G[c].copy() for c in ("area_predios_m2", "potencial_predial_m2")}
for c in VAL:
    G[c] = ag[c].values.round(2)
G["area_predios_bruta_m2"] = brutos["area_predios_m2"].values
G["potencial_predial_bruto_m2"] = brutos["potencial_predial_m2"].values
G["n_predios_parciales"] = ag["n_predios_parciales"].values.astype("int64")
G["pct_cubierto_catastro"] = np.minimum(1, G["area_predios_m2"] / G["area_hex_m2"]).round(4)
cnt = pd.DataFrame({"hi": hi_p, "vacio_pot": (D["n_edificios"].values[idx_v] == 0) & (VAL["potencial_predial_m2"][idx_v] > 0)})
G["n_predios_unicos"] = cnt.groupby("hi").size().reindex(np.arange(len(G))).fillna(0).astype("int64").values
G["n_predios_unicos_vacios_con_potencial"] = cnt.groupby("hi")["vacio_pot"].sum().reindex(np.arange(len(G))).fillna(0).astype("int64").values
reg_rep = pd.DataFrame({"hi": hi_de.loc[[h3.latlng_to_cell(y, x, RES) for x, y in zip(
    shapely.get_x(shapely.point_on_surface(PR.geometry.values)), shapely.get_y(shapely.point_on_surface(PR.geometry.values)))]].values,
    "rep": D["n_claves"].values[g_de_reg] > 1})
G["n_predios_geometria_repetida"] = reg_rep.groupby("hi")["rep"].sum().reindex(np.arange(len(G))).fillna(0).astype("int64").values
G["asignacion_predios"] = "predios_depurados_punto_interior_o_reparto_por_superficie"

chk = {}
for c, v in VAL.items():
    t1, t2 = float(np.nansum(v[idx_v])), float(G[c].sum())
    chk[c] = {"depurado": round(t1, 1), "malla": round(t2, 1)}
    if abs(t1 - t2) > max(1.0, 1e-6 * abs(t1)):
        sys.exit(f"ALTO: no se conserva {c}: {chk[c]}")
chk["celdas_con_predios_sobre_102pct"] = int((G["area_predios_m2"] > 1.02 * G["area_hex_m2"]).sum())
chk["celdas_con_potencial_mayor_2x_area"] = int((G["potencial_predial_m2"] > 2 * G["area_hex_m2"]).sum())
qa["cuadre_malla"] = chk
print(json.dumps(chk, ensure_ascii=False, indent=2))

# ------------------------------------------------------------- 5. publicar y registrar
sha_b = list(l_p.sha256_bronze or [])
hc_d = publicar_geo(D, URI_D, TAB_D, "depurados")
hg_d = sha256_txt("".join(sorted(D["geom_uid"])))
lim_d = ("Una fila por poligono unico del catastro del visor municipal (interino, no oficial). Duplicados exactos a 1 cm y "
         f"casi iguales (IoU >= {IOU_CASI_IGUAL}) se fusionan con todas sus claves en claves_catastrales; los traslapes >= "
         f"{TRASLAPE_MIN_M2} m2 se recortan del poligono mas grande (lote padre sin la parte subdividida), por eso un "
         "poligono puede quedar con area_limpia_m2 = 0 si esta totalmente subdividido. potencial_limpio = max de las claves x "
         "area_limpia / area_original (supone CUS uniforme). construido y declarado se suman por clave. baldio solo si todas "
         "las claves son baldias. zona_* de la clave con mayor potencial. No corrige el lake: reportar al responsable del catastro.")
registrar(LID_D, "v01", "predios-depurados", "catastro", len(D), D, hc_d, hg_d, sha_b, l_p.autor_institucional,
          None, lim_d, URI_D, TAB_D)
linaje(LID_D, "v01", [(ins["pred"][1], ins["pred"][2], "Depuracion de geometrias: duplicados exactos, casi iguales y traslapes."),
                      (ins["resumen"][1], ins["resumen"][2], "Valores por clave (potencial, construido, declarado, baldio, zona).")])
print(f"Gold predios depurados: {len(D):,} -> {URI_D}")

hc_m = publicar_geo(G, URI_M, TAB_M, "malla_v03", cluster="h3_r7, h3_r8")
lim_m = (m2.limitaciones + " v03: los agregados de predios usan la capa de predios depurados (cada m2 del catastro cuenta una "
         "vez: sin poligonos repetidos ni traslapes). area_predios_bruta_m2 y potencial_predial_bruto_m2 conservan los valores "
         "v02 como referencia. n_predios sigue contando registros (claves); n_predios_unicos cuenta poligonos depurados.")
registrar(LID_M, "v03", "malla-h3-r9", "planeacion", len(G), G, hc_m, m2.huella_geometria, list(m2.sha256_bronze or []),
          m2.autor_institucional, m2.licencia, lim_m, URI_M, TAB_M)
linaje(LID_M, "v03", [(ins["malla"][1], ins["malla"][2], "Malla v02: celdas, edificios y zonificacion sin cambio."),
                      (hc_d, URI_D, "Predios depurados repartidos por celda (punto interior o superficie de interseccion).")])
q(f"""UPDATE `{DS}.gov_layer_catalog` SET estado='superseded', limitaciones=CONCAT(IFNULL(limitaciones,''), @nota)
      WHERE layer_id=@l AND version='v02' AND zona='gold'""",
  [P("l", "STRING", LID_M), P("nota", "STRING", " Reemplazada por v03 (predios depurados: sin poligonos repetidos ni traslapes). Los objetos de v02 se conservan.")])
print(f"Gold malla H3 v03: {len(G):,} celdas -> {URI_M}")

qa["fin_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
qa_local = os.path.join(RUN_DIR, "qa_predios_depurados.json")
json.dump(qa, open(qa_local, "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
for f in ("qa_predios_depurados.json", "poligonos_mas_repetidos.csv"):
    pil.blob(f"trabajo/corridas/{qa['run']}/{f}").upload_from_filename(os.path.join(RUN_DIR, f))
for f in os.listdir(RUN_DIR):
    if f.startswith("_in_"):
        os.remove(os.path.join(RUN_DIR, f))
print("LISTO: predios depurados v01 y malla H3 v03 registrados; malla v02 marcada como superseded")
