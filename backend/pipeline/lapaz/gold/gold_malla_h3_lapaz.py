"""Piloto gemelo La Paz - Gold: malla H3 resolucion 9 del municipio de La Paz.

Cada hexagono (~0.105 km2, lado ~174 m) resume:
  - edificios (gold edificios v02 del piloto), asignados por punto interior;
  - predios (gold predios-construccion v02 del piloto + geometria del gold de predios del lake), por punto interior;
  - zonificacion (gold del lake): uso dominante por superficie, porcentaje restrictivo y potencial normativo (sum area x CUS);
  - fraccion del hexagono dentro del limite municipal INEGI 2025.
Es la unidad espacial del motor de planeacion (criterios C1-C7) y cubre lo que el catastro no alcanza.
Escribe SOLO en el entorno del piloto con las reglas del lake.

Uso: python gold_malla_h3_lapaz.py <commit_git> <carpeta_corrida>
"""
import sys, os, json, hashlib, datetime, unicodedata
import numpy as np, pandas as pd, geopandas as gpd, shapely, h3
from shapely import box
from google.cloud import bigquery, storage

COMMIT, RUN_DIR = sys.argv[1], sys.argv[2]
os.makedirs(RUN_DIR, exist_ok=True)

SCRIPT = "backend/pipeline/lapaz/gold/gold_malla_h3_lapaz.py"
PROY, BUCKET, DS = "bcs2050", "bcs2050-twin-lapaz-piloto", "bcs2050.twin_lapaz"
GEO, CVE_ENT, CVE_MUN = "03-003", "03", "003"
CRS_M = "EPSG:6372"
RES = 9
ZONAS_RESTRICTIVAS = {
    "Proteccion Ecologica de Aprovechamiento": "proteccion_ecologica",
    "Proteccion Ecologica de Conservacion": "proteccion_ecologica",
    "Area Natural Protegida": "anp",
    "Vialidades": "vialidad",
    "Zona de Bienes Nacionales": "bienes_nacionales",
    "Politica Conservacion Natural": "conservacion",
    "Politica Conservacion Recarga": "conservacion",
}
INTERES_PAISAJISTICO = "zona de interes paisajistico"


def norm(t):
    if t is None or t is pd.NA or (isinstance(t, float) and np.isnan(t)):
        return None
    t = unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode().strip().lower()
    return " ".join(t.split())


ZR_NORM = {norm(k): v for k, v in ZONAS_RESTRICTIVAS.items()}

bq = bigquery.Client(project=PROY)
gcs = storage.Client(project=PROY)
pil = gcs.bucket(BUCKET)
qa = {"run": os.path.basename(RUN_DIR), "commit_git": COMMIT, "script": SCRIPT, "h3_version": h3.__version__,
      "inicio_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "resolucion": RES}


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


def subir(local, uri):
    blob = pil.blob(uri.replace(f"gs://{BUCKET}/", ""))
    if blob.exists():
        sys.exit(f"ALTO: ya existe {uri}; las versiones no se sobrescriben.")
    blob.upload_from_filename(local)


# ------------------------------------------------------------- 0. nombres y guardas
TEMA, SUBTEMA, FUENTE, FECHA, VER = "planeacion", f"malla-h3-r{RES}", "twin", "20261201", "v01"
LID = f"{GEO}_{TEMA}_{SUBTEMA}_{FUENTE}_{FECHA}"
URI = f"gs://{BUCKET}/gold/geo/{TEMA}/{SUBTEMA}/{GEO}/{LID}/{VER}/{LID}_{VER}.parquet"
u = lambda s: s.replace("-", "_")
TABLA = f"{DS}.gold_geo__{u(GEO)}__{u(TEMA)}__{u(SUBTEMA)}__{u(FUENTE)}__{FECHA}__{VER}"
if q(f"SELECT 1 FROM `{DS}.gov_layer_catalog` WHERE layer_id=@l AND version=@v AND zona='gold'",
     [P("l", "STRING", LID), P("v", "STRING", VER)]):
    sys.exit(f"ALTO: {LID} {VER} ya esta registrada; no se duplica.")

# ------------------------------------------------------------- 1. insumos (solo lectura, verificados)
piloto = {r.layer_id: r for r in q(f"SELECT layer_id, uri_silver, huella_contenido, sha256_bronze FROM `{DS}.gov_layer_catalog` "
                                   "WHERE zona='gold' AND estado='vigente' AND version='v02'")}
lake = {r.layer_id: r for r in q("SELECT layer_id, zona, uri_silver, sha256_bronze FROM `bcs2050.gov_control.layer_catalog` "
                                 "WHERE estado='vigente' AND layer_id IN ('03-003_catastro_predios_lapaz-visor_20261030', "
                                 "'03-003_ordenamiento_zonificacion_lapaz-visor_20261030', '03_cartografia_limite-municipal_inegi_2025') "
                                 "AND ((zona='gold' AND version='v01') OR (zona='silver' AND layer_id LIKE '03_cartografia%'))")}
p_e = piloto["03-003_cartografia_edificios_overture_20261118"]
p_t = piloto["03-003_catastro_predios-construccion_twin_20261201"]
l_p = lake["03-003_catastro_predios_lapaz-visor_20261030"]
l_z = lake["03-003_ordenamiento_zonificacion_lapaz-visor_20261030"]
l_m = lake["03_cartografia_limite-municipal_inegi_2025"]

ins = {}
for k, uri in (("edif", p_e.uri_silver), ("resumen", p_t.uri_silver), ("pred", l_p.uri_silver),
               ("zon", l_z.uri_silver), ("mun", l_m.uri_silver)):
    local = os.path.join(RUN_DIR, f"_in_{k}.parquet")
    ins[k] = (local, bajar(uri, local), uri)
if ins["edif"][1] != p_e.huella_contenido or ins["resumen"][1] != p_t.huella_contenido:
    sys.exit("ALTO: los gold v02 del piloto no coinciden con su huella_contenido.")
print("Insumos descargados y verificados")


def leer(p):
    g = gpd.read_parquet(p)
    return (g.set_crs(4326) if g.crs is None else g).to_crs(4326).reset_index(drop=True)


E = leer(ins["edif"][0])
R = pd.read_parquet(ins["resumen"][0])
PR = leer(ins["pred"][0])
ZO = leer(ins["zon"][0])
MU = leer(ins["mun"][0])
col_cve = next(c for c in MU.columns if c.lower() == "cvegeo")
MU = MU[MU[col_cve].astype(str) == "03003"]
if len(MU) == 0:
    sys.exit("ALTO: no encuentro CVEGEO 03003 en el limite municipal.")
mun = shapely.make_valid(shapely.union_all(MU.geometry.values))
mun = shapely.MultiPolygon([g for p in shapely.get_parts(mun) for g in shapely.get_parts(p)
                            if g.geom_type == "Polygon" and not g.is_empty])

# mismo predio_uid que gold v01/v02
if "source_feature_id" in PR.columns and PR["source_feature_id"].is_unique:
    PR["predio_uid"] = PR["source_feature_id"].astype(str)
else:
    PR["predio_uid"] = "fila_" + PR.index.astype(str)
if not set(R["predio_uid"].astype(str)) <= set(PR["predio_uid"]):
    sys.exit("ALTO: el resumen v02 tiene predio_uid que no estan en el gold de predios del lake.")

# ------------------------------------------------------------- 2. malla H3
celdas = set(h3.geo_to_cells(mun.__geo_interface__, RES))
n_poly = len(celdas)


def a_celda(geoms):
    pts = shapely.point_on_surface(geoms)
    return np.array([None if (np.isnan(x) or np.isnan(y)) else h3.latlng_to_cell(y, x, RES)
                     for x, y in zip(shapely.get_x(pts), shapely.get_y(pts))], dtype=object)


E["h3"] = a_celda(E.geometry.values)
PR["h3"] = a_celda(PR.geometry.values)
if E["h3"].isna().any():
    sys.exit("ALTO: hay edificios sin geometria.")
celdas |= set(E["h3"]) | set(PR["h3"].dropna())
celdas = sorted(celdas)
print(f"Malla H3 r{RES}: {len(celdas):,} celdas ({n_poly:,} por centro dentro del municipio)")

H = gpd.GeoDataFrame({"h3_r9": celdas}, geometry=[shapely.Polygon([(lng, lat) for lat, lng in h3.cell_to_boundary(c)])
                                                   for c in celdas], crs=4326)
H["h3_r8"] = [h3.cell_to_parent(c, 8) for c in celdas]
H["h3_r7"] = [h3.cell_to_parent(c, 7) for c in celdas]
ll = np.array([h3.cell_to_latlng(c) for c in celdas])
H["lat"], H["lon"] = ll[:, 0].round(6), ll[:, 1].round(6)
H6 = H.to_crs(CRS_M)
area_hex = shapely.area(H6.geometry.values)
H["area_hex_m2"] = area_hex.round(1)

mun6 = gpd.GeoSeries([mun], crs=4326).to_crs(CRS_M).iloc[0]
shapely.prepare(mun6)
dentro = shapely.contains(mun6, H6.geometry.values)
frac = np.ones(len(H))
borde = np.where(~dentro)[0]
frac[borde] = shapely.area(shapely.intersection(H6.geometry.values[borde], mun6)) / area_hex[borde]
H["frac_municipio"] = frac.round(4)
H["fuera_municipio"] = frac == 0
print("Fraccion municipal calculada")

# ------------------------------------------------------------- 3. edificios por celda
alt = pd.to_numeric(E["altura_m"], errors="coerce")
area_e = pd.to_numeric(E["area_m2"], errors="coerce")
cons = pd.to_numeric(E["area_construida_est_m2"], errors="coerce")
E["_sin_altura"] = alt.isna()
E["_cons"] = cons.fillna(area_e)
E["_cons_sup"] = np.where(alt.isna(), area_e, 0.0)
E["_alt_area"] = (alt * area_e).fillna(0)
E["_area_con_alt"] = np.where(alt.notna(), area_e, 0.0)
E["_sin_predio"] = E["asignacion_predio"] == "sin_predio"
for c in ("estructura_ligera_probable", "excede_niveles_norma", "zona_restrictiva"):
    E[c] = E[c].fillna(False).astype(bool)
ae = E.groupby("h3").agg(
    n_edificios=("overture_id", "size"), huella_m2=("area_m2", "sum"), construido_est_m2=("_cons", "sum"),
    construido_supuesto_m2=("_cons_sup", "sum"), n_edif_sin_altura=("_sin_altura", "sum"),
    _alt_area=("_alt_area", "sum"), _area_con_alt=("_area_con_alt", "sum"),
    altura_max_m=("altura_m", "max"), niveles_max=("niveles_est", "max"),
    n_edif_sin_predio=("_sin_predio", "sum"), n_estructuras_ligeras=("estructura_ligera_probable", "sum"),
    n_excede_niveles_norma=("excede_niveles_norma", "sum"), n_edif_zona_restrictiva=("zona_restrictiva", "sum"),
).reset_index()
ae["altura_media_m"] = np.where(ae["_area_con_alt"] > 0, ae["_alt_area"] / ae["_area_con_alt"], np.nan).round(2)
ae = ae.drop(columns=["_alt_area", "_area_con_alt"])

# ------------------------------------------------------------- 4. predios por celda
RP = R.merge(PR[["predio_uid", "h3"]], on="predio_uid", how="left")
n_pred_sin_geom = int(RP["h3"].isna().sum())
if n_pred_sin_geom > 10:
    sys.exit(f"ALTO: {n_pred_sin_geom} predios sin geometria; revisar antes de seguir.")
RP = RP[RP["h3"].notna()].copy()
num = lambda c: pd.to_numeric(RP[c], errors="coerce") if c in RP.columns else pd.Series(np.nan, index=RP.index)
pot = num("potencial_construccion_m2")
RP["_area"] = num("area_predio_m2")
RP["_pot"] = pot
RP["_rem"] = (pot - num("construido_est_m2")).clip(lower=0)
def a_bool(serie):
    return serie.astype("string").str.strip().str.lower().isin(["true", "1", "si", "t"]).fillna(False).astype(bool)


RP["_baldio"] = a_bool(RP["baldio"]) if "baldio" in RP.columns else False
for c in ("construccion_no_declarada", "declarado_atipico"):
    RP[c] = a_bool(RP[c])
RP["_area_baldio"] = np.where(RP["_baldio"], RP["_area"], 0.0)
RP["_vacio_pot"] = (num("n_edificios").fillna(0) == 0) & (pot > 0)
RP["_dec"] = num("declarado_prorrateado_m2")
ap = RP.groupby("h3").agg(
    n_predios=("predio_uid", "size"), area_predios_m2=("_area", "sum"), n_baldios=("_baldio", "sum"),
    area_baldios_m2=("_area_baldio", "sum"), potencial_predial_m2=("_pot", "sum"), remanente_predial_m2=("_rem", "sum"),
    n_predios_vacios_con_potencial=("_vacio_pot", "sum"), declarado_prorrateado_m2=("_dec", "sum"),
    n_construccion_no_declarada=("construccion_no_declarada", "sum"), n_declarado_atipico=("declarado_atipico", "sum"),
).reset_index()

# ------------------------------------------------------------- 5. zonificacion por celda
Z6 = ZO.to_crs(CRS_M)
inv = ~Z6.is_valid
if inv.any():
    Z6.loc[inv, "geometry"] = shapely.make_valid(Z6.loc[inv, "geometry"].values)
pares = gpd.sjoin(gpd.GeoDataFrame({"hi": np.arange(len(H6))}, geometry=H6.geometry.values, crs=CRS_M),
                  gpd.GeoDataFrame({"zi": np.arange(len(Z6))}, geometry=Z6.geometry.values, crs=CRS_M),
                  predicate="intersects", how="inner")[["hi", "zi"]].reset_index(drop=True)
pares["a"] = shapely.area(shapely.intersection(H6.geometry.values[pares.hi.values], Z6.geometry.values[pares.zi.values]))
pares = pares[pares.a > 0].copy()
uso_n = np.array([norm(x) for x in ZO["uso"]], dtype=object)
cus = pd.to_numeric(ZO["cus"], errors="coerce").to_numpy(dtype=float)
pares["restr"] = [ZR_NORM.get(uso_n[z]) is not None for z in pares.zi.values]
pares["paisaj"] = uso_n[pares.zi.values] == INTERES_PAISAJISTICO
pares["pot_norm"] = pares.a * np.nan_to_num(cus[pares.zi.values], nan=0.0)
zg = pares.groupby("hi").agg(_a=("a", "sum"), potencial_normativo_m2=("pot_norm", "sum")).reset_index()
zg["_a_restr"] = pares[pares.restr].groupby("hi")["a"].sum().reindex(zg.hi).fillna(0).values
zg["_a_paisaj"] = pares[pares.paisaj].groupby("hi")["a"].sum().reindex(zg.hi).fillna(0).values
dom = pares.sort_values(["hi", "a"], ascending=[True, False]).drop_duplicates("hi")
for dst, src in (("zona_instrumento", "instrumento"), ("zona_clave", "clave"), ("zona_uso", "uso"), ("zona_niveles", "niveles"),
                 ("zona_cus", "cus"), ("zona_cos", "cos")):
    dom[dst] = ZO[src].to_numpy()[dom.zi.values]
dom["zona_restrictiva_tipo"] = [ZR_NORM.get(uso_n[z]) for z in dom.zi.values]
zg = zg.merge(dom.drop(columns=["zi", "a", "restr", "paisaj", "pot_norm"]), on="hi", how="left")
ah = area_hex[zg.hi.values]
zg["pct_zonificado"] = np.minimum(1, zg["_a"] / ah).round(4)
zg["pct_restrictiva"] = np.minimum(1, zg["_a_restr"] / ah).round(4)
zg["pct_interes_paisajistico"] = np.minimum(1, zg["_a_paisaj"] / ah).round(4)
zg["potencial_normativo_m2"] = zg["potencial_normativo_m2"].round(1)
zg = zg.drop(columns=["_a", "_a_restr", "_a_paisaj"])
print("Zonificacion por celda calculada")

# ------------------------------------------------------------- 6. ensamblar
H["hi"] = np.arange(len(H))
G = H.merge(ae, left_on="h3_r9", right_on="h3", how="left").drop(columns="h3")
G = G.merge(ap, left_on="h3_r9", right_on="h3", how="left").drop(columns="h3")
G = G.merge(zg, on="hi", how="left").drop(columns="hi")
G = gpd.GeoDataFrame(G, geometry="geometry", crs=4326)
conteos = ["n_edificios", "n_edif_sin_altura", "n_edif_sin_predio", "n_estructuras_ligeras", "n_excede_niveles_norma",
           "n_edif_zona_restrictiva", "n_predios", "n_baldios", "n_predios_vacios_con_potencial",
           "n_construccion_no_declarada", "n_declarado_atipico"]
sumas = ["huella_m2", "construido_est_m2", "construido_supuesto_m2", "area_predios_m2", "area_baldios_m2",
         "potencial_predial_m2", "remanente_predial_m2", "declarado_prorrateado_m2", "potencial_normativo_m2",
         "pct_zonificado", "pct_restrictiva", "pct_interes_paisajistico"]
for c in conteos:
    G[c] = G[c].fillna(0).astype("int64")
for c in sumas:
    G[c] = G[c].fillna(0.0).astype(float).round(2)
G["cobertura_huella"] = (G["huella_m2"] / G["area_hex_m2"]).round(4)
G["densidad_construida"] = (G["construido_est_m2"] / G["area_hex_m2"]).round(4)
G["zona_restrictiva"] = G["zona_restrictiva_tipo"].notna()
for c in ("zona_niveles", "zona_cus", "zona_cos", "altura_max_m", "niveles_max", "altura_media_m"):
    G[c] = pd.to_numeric(G[c], errors="coerce").astype(float)
for c in ("zona_instrumento", "zona_clave", "zona_uso", "zona_restrictiva_tipo"):
    G[c] = G[c].astype("string")
G["resolucion"], G["cve_ent"], G["cve_mun"] = RES, CVE_ENT, CVE_MUN

# ------------------------------------------------------------- 7. controles de cuadre
chk = {
    "edificios_en_malla": int(G["n_edificios"].sum()), "edificios_gold": int(len(E)),
    "predios_en_malla": int(G["n_predios"].sum()), "predios_resumen": int(len(R)) - n_pred_sin_geom, "predios_sin_geometria": n_pred_sin_geom,
    "h3_unicos": bool(G["h3_r9"].is_unique),
}
if chk["edificios_en_malla"] != chk["edificios_gold"] or chk["predios_en_malla"] != chk["predios_resumen"] or not chk["h3_unicos"]:
    sys.exit(f"ALTO: no cuadra la malla: {chk}")
qa["cuadre"] = chk

# ------------------------------------------------------------- 8. publicar
local = os.path.join(RUN_DIR, os.path.basename(URI))
G.to_parquet(local, index=False)
hc = sha256_archivo(local)
hg = sha256_txt("".join(sorted(G["h3_r9"])))
subir(local, URI)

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
sha_bronze = list(dict.fromkeys(list(p_e.sha256_bronze or []) + list(p_t.sha256_bronze or []) + list(l_p.sha256_bronze or [])
                                + list(l_z.sha256_bronze or []) + list(l_m.sha256_bronze or [])))
limit = ("Malla H3 resolucion 9 (~0.105 km2). Celdas = centro dentro del limite INEGI 2025 + celdas con algun edificio o predio "
         "(frac_municipio indica la parte dentro del municipio; fuera_municipio = 0). Edificios y predios se asignan por punto "
         "interior: un predio grande cuenta completo en una sola celda. construido_est_m2 supone 1 nivel en edificios sin altura "
         "(construido_supuesto_m2). Zonificacion: uso dominante por superficie; pct_restrictiva con la lista de zona_restrictiva "
         "de gold v02 (sin Interes Paisajistico, que va aparte en pct_interes_paisajistico); potencial_normativo_m2 = suma de "
         "superficie x CUS de la zonificacion (sin restar vialidades ni restricciones; 0 donde no hay CUS); pct_zonificado se "
         "acota a 1 por traslapes. Predios sin geometria en el catastro no se asignan a celda (ver qa predios_sin_geometria). Predios y zonificacion del visor municipal (interinos, no oficiales).")
q(f"""INSERT INTO `{DS}.gov_layer_catalog`
  (layer_id, version, estado, clase, geografia, cve_ent, cve_mun, tema, subtema, fuente, autor_institucional, fecha_corte,
   crs_original, n_features, tipo_geometria, bbox, sha256_bronze, huella_geometria, huella_contenido, huella_version,
   capas_hermanas, uri_silver, tabla_bq, licencia, limitaciones, registrado_en, registro_id, zona)
  VALUES (@l, @v, 'vigente', 'geo', @geo, @ent, @mun, @tema, @sub, @fuente, @autor, @fecha, 'EPSG:4326', @n, 'Polygon',
   ST_GEOGFROMTEXT(@bbox, make_valid => TRUE), @shab, @hg, @hc, @hv, @herm, @uri, @tabla, @lic, @limit,
   CURRENT_TIMESTAMP(), @rid, 'gold')""",
  [P("l", "STRING", LID), P("v", "STRING", VER), P("geo", "STRING", GEO), P("ent", "STRING", CVE_ENT), P("mun", "STRING", CVE_MUN),
   P("tema", "STRING", TEMA), P("sub", "STRING", SUBTEMA), P("fuente", "STRING", FUENTE),
   P("autor", "STRING", "BCS 2050 (piloto gemelo La Paz) sobre Overture Maps, Google Open Buildings, Ayuntamiento de La Paz e INEGI"),
   P("fecha", "STRING", FECHA), P("n", "INT64", int(len(G))), P("bbox", "STRING", box(minx, miny, maxx, maxy).wkt),
   bigquery.ArrayQueryParameter("shab", "STRING", sha_bronze), P("hg", "STRING", hg), P("hc", "STRING", hc),
   P("hv", "STRING", sha256_txt(f"{LID}|{VER}|{hc}")), bigquery.ArrayQueryParameter("herm", "STRING", []),
   P("uri", "STRING", URI), P("tabla", "STRING", TABLA),
   P("lic", "STRING", "ODbL 1.0 (agregados de huellas Overture) + CC BY 4.0 (alturas Open Buildings); indice H3 (Apache 2.0)"),
   P("limit", "STRING", limit), P("rid", "STRING", f"{LID}#gold#{hc[:12]}")])
for k, transf in (("edif", "Edificios gold v02 asignados a celda H3 r9 por punto interior y agregados."),
                  ("resumen", "Resumen por predio gold v02 agregado a celda H3 r9 (celda del punto interior del predio)."),
                  ("pred", "Geometria de predios para ubicar su punto interior (mismo predio_uid que gold v01/v02)."),
                  ("zon", "Zonificacion intersectada con celdas: uso dominante, pct restrictivo, potencial normativo (area x CUS)."),
                  ("mun", "Limite municipal INEGI 2025 (CVEGEO 03003): poligono para generar la malla y frac_municipio.")):
    q(f"""INSERT INTO `{DS}.gov_linaje` (layer_id, version, sha256_origen, uri_origen, transformacion, script, commit_git,
          ejecutado_en) VALUES (@l, @v, @s, @u, @t, @sc, @c, CURRENT_TIMESTAMP())""",
      [P("l", "STRING", LID), P("v", "STRING", VER), P("s", "STRING", ins[k][1]), P("u", "STRING", ins[k][2]),
       P("t", "STRING", transf), P("sc", "STRING", SCRIPT), P("c", "STRING", COMMIT)])
print(f"Gold malla H3: {len(G):,} celdas -> {URI}")

# ------------------------------------------------------------- 9. calidad
con_e, con_p = G["n_edificios"] > 0, G["n_predios"] > 0
qa["malla"] = {
    "celdas": int(len(G)), "celdas_por_centro_en_municipio": n_poly, "celdas_fuera_municipio": int(G["fuera_municipio"].sum()),
    "celdas_con_edificios": int(con_e.sum()), "celdas_con_predios": int(con_p.sum()),
    "celdas_con_edificios_sin_ningun_predio": int((con_e & ~con_p).sum()),
    "edificios_sin_predio_en_celdas_sin_catastro": int(G.loc[~con_p, "n_edif_sin_predio"].sum()),
    "celdas_zonificadas": int((G["pct_zonificado"] > 0).sum()),
    "celdas_mayoria_restrictiva": int((G["pct_restrictiva"] >= 0.5).sum()),
    "construido_est_km2": round(float(G["construido_est_m2"].sum()) / 1e6, 2),
    "potencial_predial_km2": round(float(G["potencial_predial_m2"].sum()) / 1e6, 2),
    "remanente_predial_km2": round(float(G["remanente_predial_m2"].sum()) / 1e6, 2),
    "potencial_normativo_km2": round(float(G["potencial_normativo_m2"].sum()) / 1e6, 2),
    "densidad_construida_p99": round(float(G.loc[con_e, "densidad_construida"].quantile(0.99)), 3),
    "uso_dominante_top": {str(k): int(v) for k, v in G["zona_uso"].dropna().astype(str).value_counts().head(10).items()},
}
qa["fin_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
qa_local = os.path.join(RUN_DIR, "qa_malla_h3.json")
json.dump(qa, open(qa_local, "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
pil.blob(f"trabajo/corridas/{qa['run']}/qa_malla_h3.json").upload_from_filename(qa_local)
for f in os.listdir(RUN_DIR):
    if f.startswith("_in_"):
        os.remove(os.path.join(RUN_DIR, f))
print(json.dumps({k: qa[k] for k in ("cuadre", "malla")}, ensure_ascii=False, indent=2, default=str))
print("LISTO: malla H3 registrada en gold del piloto")
