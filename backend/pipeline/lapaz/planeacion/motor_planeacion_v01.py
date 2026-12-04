"""Piloto gemelo La Paz - Motor de planeacion v0.1 (framework provisional PDU + criterio tecnico).

Corre en BigQuery sobre la malla H3 r9 v03 y publica tres capas gold del piloto:
  - 03-003_planeacion_indicadores-h3r9_twin_<fecha>     indicadores crudos y filtros por celda (tabular)
  - 03-003_planeacion_recomendacion-h3r9_twin_<fecha>   tipo recomendado, puntajes, margen, robustez (geo)
  - 03-003_planeacion_contribuciones-h3r9_twin_<fecha>  aporte de cada criterio con sus capas de origen (tabular)

El SQL lo arma motor_sql.py desde framework/planeacion_lapaz_v0.1.yaml y framework/compatibilidad_zona_tipo.csv.
Cambiar pesos o reglas = editar esos archivos y correr de nuevo con otra version (v02...). Nada se sobrescribe.

Uso: python motor_planeacion_v01.py <commit_git> <carpeta_corrida> [fecha_YYYYMMDD] [version]
"""
import sys, os, re, json, hashlib, datetime

from google.api_core.exceptions import NotFound
from google.cloud import bigquery, storage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motor_sql  # noqa: E402

COMMIT, RUN_DIR = sys.argv[1], sys.argv[2]
FECHA = sys.argv[3] if len(sys.argv) > 3 else datetime.date.today().strftime("%Y%m%d")
VER = sys.argv[4] if len(sys.argv) > 4 else "v01"
os.makedirs(RUN_DIR, exist_ok=True)

SCRIPT = "backend/pipeline/lapaz/planeacion/motor_planeacion_v01.py"
PROY, BUCKET, DS = "bcs2050", "bcs2050-twin-lapaz-piloto", "bcs2050.twin_lapaz"
GEO = "03-003"
MALLA_LID = "03-003_planeacion_malla-h3-r9_twin_20261201"

bq = bigquery.Client(project=PROY)
gcs = storage.Client(project=PROY)
pil = gcs.bucket(BUCKET)
qa = {"run": os.path.basename(os.path.normpath(RUN_DIR)), "commit_git": COMMIT, "script": SCRIPT,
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


cfg, compat, huella_fw = motor_sql.cargar()
qa["framework"] = {"version": cfg["version"], "sha256": huella_fw, "unidad": cfg["unidad"],
                   "corridas_montecarlo": cfg["montecarlo"]["corridas"]}
sentencias = motor_sql.construir_prod(cfg, compat, huella_fw, FECHA, VER)

SALIDAS = {  # clave -> (layer_id, subtema, clase)
    "indicadores": (f"{GEO}_planeacion_indicadores-h3r9_twin_{FECHA}", "indicadores-h3r9", "tab"),
    "recomendacion": (f"{GEO}_planeacion_recomendacion-h3r9_twin_{FECHA}", "recomendacion-h3r9", "geo"),
    "contribuciones": (f"{GEO}_planeacion_contribuciones-h3r9_twin_{FECHA}", "contribuciones-h3r9", "tab"),
}

# ------------------------------------------------------------- 0. guardas
for k, (lid, _, _) in SALIDAS.items():
    if q(f"SELECT 1 FROM `{DS}.gov_layer_catalog` WHERE layer_id=@l AND version=@v AND zona='gold'",
         [P("l", "STRING", lid), P("v", "STRING", VER)]):
        sys.exit(f"ALTO: {lid} {VER} ya esta registrada; no se duplica.")
    try:
        bq.get_table(sentencias[k][0])
    except NotFound:
        continue
    sys.exit(f"ALTO: ya existe la tabla {sentencias[k][0]}; las versiones no se sobrescriben.")
malla = q(f"SELECT * FROM `{DS}.gov_layer_catalog` WHERE layer_id=@l AND zona='gold' AND estado='vigente'",
          [P("l", "STRING", MALLA_LID)])
if not malla or malla[0].tabla_bq != cfg["malla"]:
    sys.exit(f"ALTO: la malla vigente no coincide con la del framework ({cfg['malla']}).")
malla = malla[0]

# ------------------------------------------------------------- 1. insumos para linaje (toda tabla que lee el SQL)
todo_sql = "\n".join(s for _, s in sentencias.values())
propias = {t for t, _ in sentencias.values()}
tablas = sorted({m for m in re.findall(r"`(bcs2050\.[a-z_]+\.[0-9A-Za-z_]+)`", todo_sql) if m not in propias})
insumos = {}
for t in tablas:
    r = q(f"SELECT layer_id, version, uri_silver, huella_contenido FROM `{DS}.gov_layer_catalog` "
          "WHERE tabla_bq=@t AND estado='vigente'", [P("t", "STRING", t)]) or \
        q("SELECT layer_id, version, uri_silver, huella_contenido FROM `bcs2050.gov_control.layer_catalog` "
          "WHERE tabla_bq=@t AND estado='vigente'", [P("t", "STRING", t)])
    if not r:
        sys.exit(f"ALTO: {t} no esta vigente en ningun catalogo; no se puede registrar el linaje.")
    insumos[t] = r[0]
qa["insumos"] = {t: f"{r.layer_id} {r.version}" for t, r in insumos.items()}
print(f"Insumos verificados en catalogo: {len(insumos)}")

# ------------------------------------------------------------- 2. correr el motor
sql_local = os.path.join(RUN_DIR, f"motor_planeacion_{VER}.sql")
with open(sql_local, "w", encoding="utf-8") as f:
    f.write(";\n\n".join(s for _, s in sentencias.values()) + ";\n")
for k in ("indicadores", "recomendacion", "contribuciones"):
    t, s = sentencias[k]
    job = bq.query(s)
    job.result()
    qa.setdefault("bytes_procesados", {})[k] = int(job.total_bytes_processed or 0)
    print(f"Creada {t} ({bq.get_table(t).num_rows:,} filas)")

# ------------------------------------------------------------- 3. cuadre
t_ind, t_rec, t_con = (sentencias[k][0] for k in ("indicadores", "recomendacion", "contribuciones"))
n_malla = q(f"SELECT COUNT(*) n FROM `{cfg['malla']}` WHERE NOT fuera_municipio")[0].n
n_ind = bq.get_table(t_ind).num_rows
n_rec = bq.get_table(t_rec).num_rows
if not (n_malla == n_ind == n_rec):
    sys.exit(f"ALTO: celdas no cuadran (malla {n_malla}, indicadores {n_ind}, recomendacion {n_rec}).")
err = q(f"""SELECT MAX(ABS(s.suma - CASE r.recomendacion WHEN 'vivienda' THEN r.puntaje_vivienda
          WHEN 'comercio' THEN r.puntaje_comercio WHEN 'turismo' THEN r.puntaje_turismo
          ELSE r.puntaje_equipamiento END)) e
        FROM (SELECT h3_r9, SUM(aporte) suma FROM `{t_con}` GROUP BY 1) s JOIN `{t_rec}` r USING (h3_r9)""")[0].e
if err is not None and err > 1e-3:
    sys.exit(f"ALTO: los aportes no suman el puntaje (error max {err}).")
qa["cuadre"] = {"celdas": n_rec, "error_max_aportes_vs_puntaje": err}
qa["recomendacion"] = [dict(r.items()) for r in q(f"""
    SELECT recomendacion, motivo, COUNT(*) celdas, ROUND(AVG(margen), 3) margen_prom,
           ROUND(AVG(robustez), 3) robustez_prom, COUNTIF(robustez < 0.5) robustez_baja,
           ROUND(AVG(completitud), 3) completitud_prom
    FROM `{t_rec}` GROUP BY 1, 2 ORDER BY celdas DESC""")]

# ------------------------------------------------------------- 4. publicar parquet y registrar
LIMIT_COMUN = (
    f"Framework {cfg['version']} (provisional, reemplazable por Foster + Partners), sha256 {huella_fw}. "
    "Unidad: celda H3 r9 de la malla v03 (no predio). Normalizacion por percentil entre celdas candidatas "
    "(desarrollables que pasan F2-F4): el umbral 0.40 es relativo, no absoluto. Distancias euclidianas al centroide "
    "(sin red peatonal). C2 agua: tandeo solo dentro de la red urbana; fuera, solo distancia a tanque INEGI. "
    "C6 riesgo parcial: costa y cauces; faltan cota (DEM) y acumulacion de escurrimiento. "
    "F1 usa compatibilidad_zona_tipo.csv provisional (sin validar contra los PDU); Interes Paisajistico tratado como "
    "turismo hasta decision de Ivan. Zonificacion y catastro del visor municipal (interinos, no oficiales). "
    "Montecarlo: pesos Dirichlet(50*w) con semilla fija; robustez = fraccion de corridas en que gana el tipo "
    "recomendado (vacia si solo hay un tipo compatible); multivalor min/max pendiente. Lee capas silver del lake en "
    "solo lectura.")
LIC = ("Derivado de: " + malla.licencia + "; INEGI (Terminos de libre uso); CONANP/SEMARNAT/CONAGUA (datos abiertos); "
       "OSM (ODbL 1.0); visor municipal La Paz (interino)")
minx, miny, maxx, maxy = (q(f"""SELECT MIN(lon) a, MIN(lat) b, MAX(lon) c, MAX(lat) d FROM `{cfg['malla']}`""")[0])
bbox = f"POLYGON(({minx} {miny},{maxx} {miny},{maxx} {maxy},{minx} {maxy},{minx} {miny}))"
TRANSF = {
    "indicadores": "Indicadores crudos por celda (filtros F2/F3, tandeo, distancias, conteos a radio) con cruces espaciales en BigQuery.",
    "recomendacion": "Puntaje por tipo = suma de peso x percentil; filtros F1-F4; umbral y completitud; Montecarlo Dirichlet.",
    "contribuciones": "Aporte de cada criterio al puntaje del tipo recomendado, con capas de origen.",
}
publicadas = {}
for k in ("indicadores", "recomendacion", "contribuciones"):
    lid, sub, clase = SALIDAS[k]
    tabla = sentencias[k][0]
    uri = f"gs://{BUCKET}/gold/{clase}/planeacion/{sub}/{GEO}/{lid}/{VER}/{lid}_{VER}.parquet"
    blob = pil.blob(uri.replace(f"gs://{BUCKET}/", ""))
    if blob.exists():
        sys.exit(f"ALTO: ya existe {uri}; las versiones no se sobrescriben.")
    bq.extract_table(tabla, uri, job_config=bigquery.ExtractJobConfig(
        destination_format=bigquery.DestinationFormat.PARQUET)).result()
    local = os.path.join(RUN_DIR, os.path.basename(uri))
    blob.reload()
    blob.download_to_filename(local)
    hc = sha256_archivo(local)
    n = bq.get_table(tabla).num_rows
    q(f"""INSERT INTO `{DS}.gov_layer_catalog`
      (layer_id, version, estado, clase, geografia, cve_ent, cve_mun, tema, subtema, fuente, autor_institucional, fecha_corte,
       crs_original, n_features, tipo_geometria, bbox, sha256_bronze, huella_geometria, huella_contenido, huella_version,
       capas_hermanas, uri_silver, tabla_bq, licencia, limitaciones, registrado_en, registro_id, zona)
      VALUES (@l, @v, 'vigente', @clase, @geo, '03', '003', 'planeacion', @sub, 'twin', @autor, @fecha, 'EPSG:4326',
       @n, @tg, ST_GEOGFROMTEXT(@bbox, make_valid => TRUE), @shab, @hg, @hc, @hv, @herm, @uri, @tabla, @lic, @limit,
       CURRENT_TIMESTAMP(), @rid, 'gold')""",
      [P("l", "STRING", lid), P("v", "STRING", VER), P("clase", "STRING", clase), P("geo", "STRING", GEO),
       P("sub", "STRING", sub), P("autor", "STRING", "BCS 2050 (piloto gemelo La Paz), motor de planeacion " + cfg["version"]),
       P("fecha", "STRING", FECHA), P("n", "INT64", int(n)),
       P("tg", "STRING", "Polygon|MultiPolygon" if clase == "geo" else None), P("bbox", "STRING", bbox),
       bigquery.ArrayQueryParameter("shab", "STRING", list(malla.sha256_bronze or [])),
       P("hg", "STRING", malla.huella_geometria if clase == "geo" else None), P("hc", "STRING", hc),
       P("hv", "STRING", sha256_txt(f"{lid}|{VER}|{hc}")),
       bigquery.ArrayQueryParameter("herm", "STRING", [SALIDAS[o][0] for o in SALIDAS if o != k]),
       P("uri", "STRING", uri), P("tabla", "STRING", tabla), P("lic", "STRING", LIC),
       P("limit", "STRING", LIMIT_COMUN), P("rid", "STRING", f"{lid}#gold#{hc[:12]}")])
    filas = [(r.huella_contenido, r.uri_silver, f"{r.layer_id} {r.version}: " + TRANSF[k]) for r in insumos.values()]
    filas.append((huella_fw, f"git:{COMMIT}:backend/pipeline/lapaz/framework/planeacion_lapaz_v0.1.yaml",
                  "Configuracion del framework (pesos, umbrales, compatibilidad zona-tipo, plantilla SQL)."))
    for sha, u, tr in filas:
        q(f"""INSERT INTO `{DS}.gov_linaje` (layer_id, version, sha256_origen, uri_origen, transformacion, script, commit_git,
              ejecutado_en) VALUES (@l, @v, @s, @u, @t, @sc, @c, CURRENT_TIMESTAMP())""",
          [P("l", "STRING", lid), P("v", "STRING", VER), P("s", "STRING", sha), P("u", "STRING", u),
           P("t", "STRING", tr), P("sc", "STRING", SCRIPT), P("c", "STRING", COMMIT)])
    os.remove(local)
    publicadas[k] = {"layer_id": lid, "version": VER, "tabla": tabla, "uri": uri, "huella_contenido": hc, "n": int(n)}
    print(f"Registrada {lid} {VER}: {n:,} filas -> {uri}")
qa["publicadas"] = publicadas

# ------------------------------------------------------------- 5. calidad
qa["fin_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
qa_local = os.path.join(RUN_DIR, f"qa_motor_planeacion_{VER}.json")
json.dump(qa, open(qa_local, "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
pil.blob(f"trabajo/corridas/{qa['run']}/{os.path.basename(qa_local)}").upload_from_filename(qa_local)
pil.blob(f"trabajo/corridas/{qa['run']}/{os.path.basename(sql_local)}").upload_from_filename(sql_local)
print(json.dumps({"cuadre": qa["cuadre"], "recomendacion": qa["recomendacion"]}, ensure_ascii=False, indent=2, default=str))
print("LISTO: motor de planeacion " + cfg["version"] + " publicado en el piloto (gold, sin promover al lake)")
