"""Piloto gemelo La Paz - Gold v02: correcciones sobre gold v01 (edificios y resumen por predio).

Cambios respecto de v01:
  - zona_niveles = 0 significa "la norma no fija niveles": excede_niveles_norma solo se evalua si zona_niveles > 0.
  - altura_atipica queda solo para alturas > 100 m; las menores a 2 m pasan a estructura_ligera_probable.
  - zona_restrictiva / zona_restrictiva_tipo: proteccion ecologica, ANP, vialidades, bienes nacionales, politicas de conservacion.
  - Resumen por predio: lo declarado se prorratea una sola vez por clave catastral y se marca declarado_atipico (> 5 x terreno).
Escribe SOLO en el entorno del piloto con las reglas del lake. Lee gold v01 del piloto.

Uso: python gold_edificios_lapaz_v02.py <commit_git> <carpeta_corrida>
"""
import sys, os, json, hashlib, datetime, unicodedata
import numpy as np, pandas as pd, geopandas as gpd, shapely
from shapely import box
from google.cloud import bigquery, storage

COMMIT, RUN_DIR = sys.argv[1], sys.argv[2]
os.makedirs(RUN_DIR, exist_ok=True)

SCRIPT = "backend/pipeline/lapaz/gold/gold_edificios_lapaz_v02.py"
PROY, BUCKET, DS = "bcs2050", "bcs2050-twin-lapaz-piloto", "bcs2050.twin_lapaz"
GEO, CVE_ENT, CVE_MUN = "03-003", "03", "003"
DECLARADO_MAX_X_TERRENO = 5.0
ALTURA_LIGERA_M = 2.0
ZONAS_RESTRICTIVAS = {
    "Proteccion Ecologica de Aprovechamiento": "proteccion_ecologica",
    "Proteccion Ecologica de Conservacion": "proteccion_ecologica",
    "Area Natural Protegida": "anp",
    "Vialidades": "vialidad",
    "Zona de Bienes Nacionales": "bienes_nacionales",
    "Politica Conservacion Natural": "conservacion",
    "Politica Conservacion Recarga": "conservacion",
}


def norm(t):
    if t is None or (isinstance(t, float) and np.isnan(t)) or t is pd.NA:
        return None
    t = unicodedata.normalize("NFKD", str(t)).encode("ascii", "ignore").decode().strip().lower()
    return " ".join(t.split())


ZR_NORM = {norm(k): v for k, v in ZONAS_RESTRICTIVAS.items()}


def tipo_restrictivo(serie):
    return pd.Series([ZR_NORM.get(norm(x)) for x in serie], index=serie.index, dtype="string")


bq = bigquery.Client(project=PROY)
gcs = storage.Client(project=PROY).bucket(BUCKET)
qa = {"run": os.path.basename(RUN_DIR), "commit_git": COMMIT, "script": SCRIPT,
      "inicio_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
      "parametros": {"declarado_max_x_terreno": DECLARADO_MAX_X_TERRENO, "altura_ligera_m": ALTURA_LIGERA_M,
                     "zonas_restrictivas": ZONAS_RESTRICTIVAS}}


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


def catalogo(layer_id, version, zona):
    r = q(f"SELECT * FROM `{DS}.gov_layer_catalog` WHERE layer_id=@l AND version=@v AND zona=@z",
          [P("l", "STRING", layer_id), P("v", "STRING", version), P("z", "STRING", zona)])
    return r[0] if r else None


def subir(local, uri):
    blob = gcs.blob(uri.replace(f"gs://{BUCKET}/", ""))
    if blob.exists():
        sys.exit(f"ALTO: ya existe {uri}; las versiones no se sobrescriben.")
    blob.upload_from_filename(local)


def bajar(uri, local):
    gcs.blob(uri.replace(f"gs://{BUCKET}/", "")).download_to_filename(local)
    return sha256_archivo(local)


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
       bigquery.ArrayQueryParameter("hermanas", "STRING", []),
       P("uri", "STRING", c["uri"]), P("tabla", "STRING", c["tabla"]), P("licencia", "STRING", c["licencia"]),
       P("limitaciones", "STRING", c["limitaciones"]), P("registro_id", "STRING", c["registro_id"]),
       P("zona", "STRING", "gold")])


def registrar_linaje(layer_id, version, origenes, transformacion):
    for sha, uri in origenes:
        q(f"""INSERT INTO `{DS}.gov_linaje` (layer_id, version, sha256_origen, uri_origen, transformacion, script,
              commit_git, ejecutado_en) VALUES (@l, @v, @s, @u, @t, @sc, @c, CURRENT_TIMESTAMP())""",
          [P("l", "STRING", layer_id), P("v", "STRING", version), P("s", "STRING", sha), P("u", "STRING", uri),
           P("t", "STRING", transformacion), P("sc", "STRING", SCRIPT), P("c", "STRING", COMMIT)])


def marcar_superseded(layer_id, nota):
    q(f"""UPDATE `{DS}.gov_layer_catalog` SET estado = 'superseded', limitaciones = CONCAT(IFNULL(limitaciones, ''), @nota)
          WHERE layer_id = @l AND version = 'v01' AND zona = 'gold'""",
      [P("l", "STRING", layer_id), P("nota", "STRING", nota)])


def cargar_bq_geo(gdf, tabla, etiqueta):
    stg_local = os.path.join(RUN_DIR, f"_bq_staging_{etiqueta}.parquet")
    pd.DataFrame(gdf.drop(columns="geometry")).assign(geometry_wkt=shapely.to_wkt(gdf.geometry.values)).to_parquet(stg_local, index=False)
    ruta = f"tmp/bq_staging/{qa['run']}/{etiqueta}.parquet"
    gcs.blob(ruta).upload_from_filename(stg_local)
    stg_tab = f"{DS}._stg_{qa['run']}_{etiqueta}".replace("-", "_")
    bq.load_table_from_uri(f"gs://{BUCKET}/{ruta}", stg_tab, job_config=bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.PARQUET, write_disposition="WRITE_EMPTY")).result()
    q(f"CREATE TABLE `{tabla}` AS SELECT * EXCEPT(geometry_wkt), "
      f"ST_GEOGFROMTEXT(geometry_wkt, make_valid => TRUE) AS geometry FROM `{stg_tab}`")
    bq.delete_table(stg_tab)
    gcs.blob(ruta).delete()
    os.remove(stg_local)


def cargar_bq_tab(local, tabla):
    ruta = f"tmp/bq_staging/{qa['run']}/{os.path.basename(local)}"
    gcs.blob(ruta).upload_from_filename(local)
    bq.load_table_from_uri(f"gs://{BUCKET}/{ruta}", tabla, job_config=bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.PARQUET, write_disposition="WRITE_EMPTY")).result()
    gcs.blob(ruta).delete()


# ------------------------------------------------------------- 0. guardas e insumos
LID_E, URI_E2, TAB_E2 = nombres("gold", "geo", "cartografia", "edificios", "overture", "20261118", "v02", "parquet")
LID_T, URI_T2, TAB_T2 = nombres("gold", "tab", "catastro", "predios-construccion", "twin", "20261201", "v02", "parquet")
for lid in (LID_E, LID_T):
    if catalogo(lid, "v02", "gold"):
        sys.exit(f"ALTO: {lid} v02 ya esta registrada; no se duplica.")
ce1, ct1 = catalogo(LID_E, "v01", "gold"), catalogo(LID_T, "v01", "gold")
if not ce1 or not ct1:
    sys.exit("ALTO: no encuentro gold v01 en el catalogo del piloto.")

loc_e1 = os.path.join(RUN_DIR, "_in_edificios_v01.parquet")
loc_t1 = os.path.join(RUN_DIR, "_in_predios_v01.parquet")
if bajar(ce1.uri_silver, loc_e1) != ce1.huella_contenido or bajar(ct1.uri_silver, loc_t1) != ct1.huella_contenido:
    sys.exit("ALTO: los archivos gold v01 no coinciden con su huella_contenido.")
print("Gold v01 descargado y verificado")

G = gpd.read_parquet(loc_e1)
R = pd.read_parquet(loc_t1)

# ------------------------------------------------------------- 1. edificios v02
alt = pd.to_numeric(G["altura_m"], errors="coerce")
zn = pd.to_numeric(G["zona_niveles"], errors="coerce")
niv = pd.to_numeric(G["niveles_est"], errors="coerce")
G["zona_fija_niveles"] = zn > 0
G["excede_niveles_norma"] = (zn > 0) & niv.notna() & (niv > zn)
G["altura_atipica"] = alt > 100
G["estructura_ligera_probable"] = alt < ALTURA_LIGERA_M
G["zona_restrictiva_tipo"] = tipo_restrictivo(G["zona_uso"])
G["zona_restrictiva"] = G["zona_restrictiva_tipo"].notna()

loc_e2 = os.path.join(RUN_DIR, os.path.basename(URI_E2))
G.to_parquet(loc_e2, index=False)
hc_e = sha256_archivo(loc_e2)
hg_e = sha256_txt("".join(sorted(hashlib.sha256(w).hexdigest() for w in shapely.to_wkb(G.geometry.values))))
subir(loc_e2, URI_E2)
cargar_bq_geo(G, TAB_E2, "edificios_v02")
minx, miny, maxx, maxy = G.total_bounds
registrar_catalogo({
    "layer_id": LID_E, "version": "v02", "clase": "geo", "tema": "cartografia", "subtema": "edificios", "fuente": "overture",
    "autor": ce1.autor_institucional, "fecha_corte": ce1.fecha_corte, "crs": ce1.crs_original, "n": int(len(G)),
    "tipo_geom": ce1.tipo_geometria, "bbox_wkt": box(minx, miny, maxx, maxy).wkt, "sha_bronze": list(ce1.sha256_bronze),
    "hg": hg_e, "hc": hc_e, "hv": sha256_txt(f"{LID_E}|v02|{hc_e}"), "uri": URI_E2, "tabla": TAB_E2, "licencia": ce1.licencia,
    "registro_id": f"{LID_E}#gold#{hc_e[:12]}",
    "limitaciones": (ce1.limitaciones + " v02: zona_niveles = 0 significa que la norma no fija niveles (vialidades, equipamiento, "
                     "proteccion ecologica, bienes nacionales, etc.); excede_niveles_norma solo se evalua si zona_niveles > 0. "
                     "altura_atipica solo > 100 m; alturas < 2 m se marcan estructura_ligera_probable (techumbres ligeras, bodegas "
                     "o falsos positivos del modelo). zona_restrictiva por uso de la zona; lista en los parametros del script."),
})
registrar_linaje(LID_E, "v02", [(ce1.huella_contenido, ce1.uri_silver)],
                 "Correccion de reglas sobre gold v01: excede_niveles_norma solo con zona_niveles > 0; altura_atipica > 100 m; "
                 "estructura_ligera_probable < 2 m; zona_restrictiva por uso. Geometrias y alturas sin cambio.")
print(f"Gold edificios v02: {len(G):,} -> {URI_E2}")

# ------------------------------------------------------------- 2. resumen por predio v02
ex = G[G["asignacion_predio"] == "max_interseccion"].groupby("predio_uid").agg(
    n_excede_niveles_norma_v02=("excede_niveles_norma", "sum"),
    n_estructuras_ligeras=("estructura_ligera_probable", "sum")).reset_index()
R = R.drop(columns=["n_excede_niveles_norma"]).merge(ex, on="predio_uid", how="left")
R = R.rename(columns={"n_excede_niveles_norma_v02": "n_excede_niveles_norma"})
R[["n_excede_niveles_norma", "n_estructuras_ligeras"]] = R[["n_excede_niveles_norma", "n_estructuras_ligeras"]].fillna(0)

dec = pd.to_numeric(R["area_construccion_declarada_m2"], errors="coerce")
area = pd.to_numeric(R["area_predio_m2"], errors="coerce")
clave = R["clave_catastral"].astype("string")
area_clave = area.groupby(clave).transform("sum")
R["n_poligonos_clave"] = clave.map(clave.value_counts()).astype("Int64")
R["declarado_atipico"] = dec.notna() & (dec > DECLARADO_MAX_X_TERRENO * area_clave)
R["declarado_prorrateado_m2"] = np.where(R["declarado_atipico"] | dec.isna() | (area_clave <= 0), np.nan,
                                         (dec * area / area_clave).round(2))
dp = R["declarado_prorrateado_m2"]
R["diferencia_vs_declarado_pct"] = np.where(dp > 0, ((R["construido_est_m2"] - dp) / dp * 100).round(1), np.nan)
R["construccion_no_declarada"] = (dec.fillna(0) == 0) & (R["n_edificios"] > 0) & (R["n_estructuras_ligeras"] < R["n_edificios"])
R["zona_restrictiva_tipo"] = tipo_restrictivo(R["zona_uso"])
R["zona_restrictiva"] = R["zona_restrictiva_tipo"].notna()
for c in R.columns:
    if R[c].dtype == object:
        R[c] = R[c].astype("string")

loc_t2 = os.path.join(RUN_DIR, os.path.basename(URI_T2))
R.to_parquet(loc_t2, index=False)
hc_t = sha256_archivo(loc_t2)
subir(loc_t2, URI_T2)
cargar_bq_tab(loc_t2, TAB_T2)
registrar_catalogo({
    "layer_id": LID_T, "version": "v02", "clase": "tab", "tema": "catastro", "subtema": "predios-construccion", "fuente": "twin",
    "autor": ct1.autor_institucional, "fecha_corte": ct1.fecha_corte, "crs": None, "n": int(len(R)), "tipo_geom": None,
    "bbox_wkt": box(minx, miny, maxx, maxy).wkt, "sha_bronze": list(ct1.sha256_bronze), "hg": None, "hc": hc_t,
    "hv": sha256_txt(f"{LID_T}|v02|{hc_t}"), "uri": URI_T2, "tabla": TAB_T2, "licencia": ct1.licencia,
    "registro_id": f"{LID_T}#gold#{hc_t[:12]}",
    "limitaciones": (ct1.limitaciones + " v02: area_construccion_declarada_m2 se repite en cada poligono de una misma clave; "
                     "declarado_prorrateado_m2 lo reparte por superficie y se anula cuando declarado_atipico (declarado > 5 x "
                     "terreno de la clave; p. ej. clave 101003195019 con 25,482,244 m2 en 1,432 m2). diferencia_vs_declarado_pct "
                     "usa el prorrateado. construccion_no_declarada: predio que declara 0 m2 con edificios no ligeros."),
})
registrar_linaje(LID_T, "v02", [(ct1.huella_contenido, ct1.uri_silver), (hc_e, URI_E2)],
                 "Correccion sobre resumen v01: declarado prorrateado por clave y marca de atipicos; conteo de excesos con la "
                 "regla v02; estructuras ligeras; construccion no declarada; zona restrictiva.")
print(f"Gold resumen v02: {len(R):,} -> {URI_T2}")

marcar_superseded(LID_E, " Reemplazada por v02 (reglas de niveles, estructuras ligeras y zona restrictiva). Los objetos de v01 se conservan.")
marcar_superseded(LID_T, " Reemplazada por v02 (declarado prorrateado por clave y atipicos). Los objetos de v01 se conservan.")

# ------------------------------------------------------------- 3. calidad
def cuenta(s):
    return {str(k): int(v) for k, v in s.fillna("sin_dato").astype(str).value_counts().items()}

qa["edificios"] = {
    "total": int(len(G)), "excede_niveles_norma": int(G["excede_niveles_norma"].sum()),
    "en_zona_sin_niveles": int((zn == 0).sum()), "estructura_ligera_probable": int(G["estructura_ligera_probable"].sum()),
    "altura_atipica_mas_100m": int(G["altura_atipica"].sum()),
    "en_zona_restrictiva": cuenta(G.loc[G["zona_restrictiva"], "zona_restrictiva_tipo"]),
    "en_interes_paisajistico_no_marcado": int(sum(norm(x) == "zona de interes paisajistico" for x in G["zona_uso"])),
    "sin_predio": int((G["asignacion_predio"] == "sin_predio").sum()),
}
valido = dp.notna()
qa["predios"] = {
    "total": int(len(R)), "declarado_atipico": int(R["declarado_atipico"].sum()),
    "declarado_prorrateado_km2": round(float(dp.sum()) / 1e6, 2),
    "construido_est_km2_mismos_predios": round(float(R.loc[valido, "construido_est_m2"].sum()) / 1e6, 2),
    "construido_est_km2_total": round(float(R["construido_est_m2"].sum()) / 1e6, 2),
    "construccion_no_declarada": int(R["construccion_no_declarada"].sum()),
    "predios_en_zona_restrictiva_con_edificios": int((R["zona_restrictiva"] & (R["n_edificios"] > 0)).sum()),
    "predios_con_exceso_de_niveles": int((R["n_excede_niveles_norma"] > 0).sum()),
}
qa["fin_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
qa_local = os.path.join(RUN_DIR, "qa_gold_v02.json")
json.dump(qa, open(qa_local, "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
gcs.blob(f"trabajo/corridas/{qa['run']}/qa_gold_v02.json").upload_from_filename(qa_local)
for f in os.listdir(RUN_DIR):
    if f.startswith("_in_"):
        os.remove(os.path.join(RUN_DIR, f))
print(json.dumps({k: qa[k] for k in ("edificios", "predios")}, ensure_ascii=False, indent=2, default=str))
print("LISTO: gold v02 registrado; v01 marcado como superseded")
