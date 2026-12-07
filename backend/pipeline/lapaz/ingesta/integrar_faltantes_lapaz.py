"""Piloto gemelo La Paz - Paso 1 del plan de integracion: datos que faltan para el gemelo.

Acciones (una por corrida):
  verificar     Solo lectura. Revisa esquemas, limite municipal, fuentes en silver, UGA y normas APSDU.
  promover      1A. Copia capas que ya estan en silver del lake al piloto (gold), recortadas a La Paz cuando son
                geograficas: normas APSDU (3 tablas), red vial INEGI (+ andadores y velocidades), tandeo, acuiferos 2023,
                UGA, CONAPO y censos. Exporta parquet al bucket del piloto, registra catalogo y linaje.
  ee_iniciar    1B. Lanza en Earth Engine: DEM Copernicus GLO-30 y poligonos Google Open Buildings v3 de La Paz.
  ee_estado     Estado de las tareas de Earth Engine.
  ee_registrar  1B. Cuando las tareas terminan: pasa los archivos exportados a bronze (sha256, indice, ocurrencias).
  transporte    1B. Descarga de OSM (Overpass) rutas y paradas de transporte publico de La Paz a bronze.
  instrumentos  1B. Catalogo de instrumentos de planeacion (base: repo de Ivan, commit fijo) a bronze y a una tabla
                silver del piloto, marcada como NO verificada contra el BOGE.
  pendientes    Lista lo que no se puede automatizar (OOMSAPAS, licencias, lluvia IDF, criterios POERBCS si faltan).

Reglas: escribe SOLO en el piloto (gs://bcs2050-twin-lapaz-piloto y bcs2050.twin_lapaz). No modifica el lake.
Nunca sobrescribe: si la capa, la tabla o la ruta ya existen, se salta con aviso.

Uso: python integrar_faltantes_lapaz.py <accion> <commit_git> <carpeta_corrida>
"""
import sys, os, ast, ssl, json, hashlib, datetime, urllib.request, urllib.parse
from google.cloud import bigquery, storage

ACCION, COMMIT, RUN_DIR = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(RUN_DIR, exist_ok=True)

SCRIPT = "backend/pipeline/lapaz/ingesta/integrar_faltantes_lapaz.py"
PROY, BUCKET, DS = "bcs2050", "bcs2050-twin-lapaz-piloto", "bcs2050.twin_lapaz"
LAKE_CAT = "bcs2050.gov_control.layer_catalog"
MUN_TAB = "bcs2050.silver_geo.03__cartografia__limite_municipal__inegi__2025__v01"
CVEGEO = "03003"
HOY = datetime.date.today()
HOY_S = HOY.strftime("%Y%m%d")
ORIGEN_WEB = "F10"  # mismo codigo que la ingesta de Overture del piloto (web_descarga)
COLS_CAT = ("layer_id, version, estado, clase, geografia, cve_ent, cve_mun, tema, subtema, fuente, autor_institucional, "
            "fecha_corte, crs_original, n_features, tipo_geometria, bbox, sha256_bronze, huella_geometria, "
            "huella_contenido, huella_version, capas_hermanas, uri_silver, tabla_bq, licencia, limitaciones, "
            "registrado_en, registro_id, zona")

# (layer_id en el lake, layer_id destino en el piloto, recortar a La Paz, nota de limitacion)
PROMOCIONES = [
    ("03-003_ordenamiento_normas-uso-suelo-apsdu_implan-lp_2024", None, False,
     "Normas de la actualizacion de un PSDU/PSRDU (APSDU); confirmar a que zonificacion aplican antes de usarlas en F1."),
    ("03-003_ordenamiento_compatibilidad-giros-apsdu_implan-lp_2024", None, False, "Ver nota de normas APSDU."),
    ("03-003_ordenamiento_condicionantes-compatibilidad-apsdu_implan-lp_2024", None, False, "Ver nota de normas APSDU."),
    ("03-003_agua_tandeo_lapaz-visor_20261030", None, True, "Interina hasta entrega oficial de OOMSAPAS."),
    ("03_movilidad_red-vial_inegi_2025", "03-003_movilidad_red-vial_inegi_2025", True, "Recorte a La Paz (intersecta)."),
    ("03_movilidad_red-vial-andadores_inegi_20261108", "03-003_movilidad_red-vial-andadores_inegi_20261108", True,
     "Recorte a La Paz (intersecta)."),
    ("03_movilidad_red-vial-velocidad-referencia_inegi_20261108",
     "03-003_movilidad_red-vial-velocidad-referencia_inegi_20261108", True, "Recorte a La Paz (intersecta)."),
    ("03_agua_acuiferos_conagua_20231109", "03-003_agua_acuiferos_conagua_20231109", True,
     "Acuiferos que tocan La Paz; disponibilidad segun DOF 2023."),
    ("03_ordenamiento_ordenamiento-ecologico-uga_gob-bcs_20261027",
     "03-003_ordenamiento_ordenamiento-ecologico-uga_gob-bcs_20261027", True,
     "Pendiente confirmar si es el POERBCS 2026 (56 UGA) y si trae criterios de regulacion."),
    ("03_poblacion_tabulados-1-grupo-quinq-03-bs_conapo_20261126", None, False, "Estatal; proyeccion CONAPO."),
    ("03_poblacion_tabulados-3-indicadores-dem-03-bs_conapo_20261126", None, False, "Estatal; proyeccion CONAPO."),
    ("03_poblacion_tabulados-1990-2020-inegi-poblacion-muni_inegi_1990", None, False, "Serie censal municipal."),
    ("03_poblacion_tabulados-conjunto-de-datos-iter-03csv20_inegi_20261126", None, False, "ITER 2020 por localidad."),
]

EE_TAREAS = {
    "bcs2050_dem_glo30_lapaz": {"prefijo": f"tmp/ee/dem_glo30_lapaz_{HOY_S}",
                                "ubicacion": "earthengine://COPERNICUS/DEM/GLO30#municipio_03003"},
    "bcs2050_openbuildings_v3_lapaz": {"prefijo": f"tmp/ee/openbuildings_v3_lapaz_{HOY_S}",
                                       "ubicacion": "earthengine://GOOGLE/Research/open-buildings/v3/polygons#municipio_03003"},
}
IVAN_COMMIT = "a9481ac3eda1249ae661c8ea4a4b92d468d9d301"
IVAN_URL = (f"https://raw.githubusercontent.com/IvanTamayoRamos1989/bcs2050-digital-twin/{IVAN_COMMIT}"
            "/backend/planning_catalog.py")

bq = bigquery.Client(project=PROY)
gcs = storage.Client(project=PROY)
pil = gcs.bucket(BUCKET)
qa = {"accion": ACCION, "commit_git": COMMIT, "script": SCRIPT,
      "inicio_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "resultados": []}


# ------------------------------------------------------------------ utilidades
def _ctx_ssl():
    """Certificados de certifi (viene con las librerias de Google): evita el almacen viejo de Windows/Python."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


SSL_CTX = _ctx_ssl()
OVERPASS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
            "https://maps.mail.ru/osm/tools/overpass/api/interpreter"]


def descargar(url, local, data=None, timeout=360):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": "bcs2050-twin-lapaz/1.0 (piloto gemelo La Paz)"})
    with urllib.request.urlopen(req, timeout=timeout, context=SSL_CTX) as r, open(local, "wb") as f:
        f.write(r.read())


def q(sql, params=()):
    return list(bq.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=list(params))).result())


def P(n, t, v):
    return bigquery.ScalarQueryParameter(n, t, v)


def A(n, t, v):
    return bigquery.ArrayQueryParameter(n, t, v)


def sha256_txt(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def sha256_archivo(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def sha256_blob(blob):
    h = hashlib.sha256()
    with blob.open("rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def tabla_existe(t):
    try:
        bq.get_table(t)
        return True
    except Exception:
        return False


def ya_registrada(layer_id, version="v01"):
    return bool(q(f"SELECT 1 FROM `{DS}.gov_layer_catalog` WHERE layer_id=@l AND version=@v",
                  [P("l", "STRING", layer_id), P("v", "STRING", version)]))


def partes(layer_id):
    geo, tema, sub, fuente, fecha = layer_id.split("_")
    return geo, tema, sub, fuente, fecha


def nombre_tabla(zona, clase, layer_id, version="v01"):
    geo, tema, sub, fuente, fecha = partes(layer_id)
    s = "__".join([f"{zona}_{clase}", geo, tema, sub, fuente, fecha, version]).replace("-", "_")
    return f"{DS}.{s}"


def ruta_gcs(zona, clase, layer_id, version="v01"):
    geo, tema, sub, _, _ = partes(layer_id)
    return f"{zona}/{clase}/{tema}/{sub}/{geo}/{layer_id}/{version}/"


def huellas(tabla, geo):
    hc = q(f"SELECT TO_HEX(SHA256(STRING_AGG(h, '' ORDER BY h))) v FROM "
           f"(SELECT TO_HEX(SHA256(TO_JSON_STRING(t))) h FROM `{tabla}` t)")[0].v
    if not geo:
        return hc, None, None
    r = q(f"SELECT TO_HEX(SHA256(STRING_AGG(h, '' ORDER BY h))) hg, ST_EXTENT(geometry) e FROM "
          f"(SELECT TO_HEX(SHA256(ST_ASBINARY(geometry))) h, geometry FROM `{tabla}`)")[0]
    e = r.e
    bbox = (f"POLYGON(({e['xmin']} {e['ymin']}, {e['xmax']} {e['ymin']}, {e['xmax']} {e['ymax']}, "
            f"{e['xmin']} {e['ymax']}, {e['xmin']} {e['ymin']}))") if e else None
    return hc, r.hg, bbox


def linaje(layer_id, version, sha, uri, transf):
    q(f"""INSERT INTO `{DS}.gov_linaje` (layer_id, version, sha256_origen, uri_origen, transformacion, script, commit_git,
          ejecutado_en) VALUES (@l, @v, @s, @u, @t, @sc, @c, CURRENT_TIMESTAMP())""",
      [P("l", "STRING", layer_id), P("v", "STRING", version), P("s", "STRING", sha), P("u", "STRING", uri),
       P("t", "STRING", transf), P("sc", "STRING", SCRIPT), P("c", "STRING", COMMIT)])


def ingresar_bronze(origen, tipo, ubicacion, nombre, local=None, blob_tmp=None, entrega=None):
    """Mismas reglas que ingresar_bronze.ps1: dedup por sha256 contra lake y piloto, indice y ocurrencia."""
    entrega = entrega or HOY.isoformat()
    sha = sha256_archivo(local) if local else sha256_blob(blob_tmp)
    tam = os.path.getsize(local) if local else blob_tmp.size
    ext = nombre.rsplit(".", 1)[-1].lower() if "." in nombre else ""
    uri = f"gs://{BUCKET}/bronze/origen={origen}/entrega={entrega}/sha256={sha}/{nombre}"
    existe = q(f"SELECT COUNT(*) n FROM (SELECT sha256 FROM `bcs2050.gov_control.bronze_indice` WHERE sha256=@s "
               f"UNION ALL SELECT sha256 FROM `{DS}.gov_bronze_indice` WHERE sha256=@s)", [P("s", "STRING", sha)])[0].n
    if existe == 0:
        destino = pil.blob(uri.replace(f"gs://{BUCKET}/", ""))
        if local:
            destino.upload_from_filename(local)
        else:
            pil.copy_blob(blob_tmp, pil, destino.name)
        destino.reload()
        q(f"""INSERT INTO `{DS}.gov_bronze_indice` (sha256, uri_bronze, bytes, extension, origen_primero, entrega_primera,
              md5_gcs, crc32c_gcs, ingestado_en) VALUES (@s, @u, @b, @e, @o, DATE(@d), @m, @c, CURRENT_TIMESTAMP())""",
          [P("s", "STRING", sha), P("u", "STRING", uri), P("b", "INT64", tam), P("e", "STRING", ext),
           P("o", "STRING", origen), P("d", "STRING", entrega), P("m", "STRING", destino.md5_hash),
           P("c", "STRING", destino.crc32c)])
    else:
        print(f"   sha256 ya indexado (no se vuelve a subir): {sha[:12]}")
    q(f"""INSERT INTO `{DS}.gov_ocurrencias` (sha256, origen, ubicacion, tipo_ubicacion, ruta_interna_zip,
          nombre_original, bytes, entrega, registrado_en)
          VALUES (@s, @o, @u, @t, NULL, @n, @b, DATE(@d), CURRENT_TIMESTAMP())""",
      [P("s", "STRING", sha), P("o", "STRING", origen), P("u", "STRING", ubicacion), P("t", "STRING", tipo),
       P("n", "STRING", nombre), P("b", "INT64", tam), P("d", "STRING", entrega)])
    return sha, uri


def municipio_cte():
    return f"WITH mun AS (SELECT ANY_VALUE(geometry) g FROM `{MUN_TAB}` WHERE CVEGEO='{CVEGEO}') "


def fuente_lake(layer_id):
    r = q(f"SELECT * FROM `{LAKE_CAT}` WHERE layer_id=@l AND estado='vigente' ORDER BY version DESC LIMIT 1",
          [P("l", "STRING", layer_id)])
    return r[0] if r else None


# ------------------------------------------------------------------ acciones
def verificar():
    ok = True
    cols = lambda t: [c.name for c in bq.get_table(t).schema]  # sin INFORMATION_SCHEMA (pide permisos de proyecto)
    piloto, lago = cols(f"{DS}.gov_layer_catalog"), cols(LAKE_CAT)
    faltan = [c for c in piloto if c not in lago]
    print(f"[esquema] catalogo piloto {len(piloto)} columnas; faltan en el lake: {faltan or 'ninguna'}")
    ok &= not faltan
    m = q(f"SELECT COUNT(*) n, ROUND(SUM(ST_AREA(geometry))/1e6) km2 FROM `{MUN_TAB}` WHERE CVEGEO='{CVEGEO}'")[0]
    print(f"[municipio] La Paz: {m.n} poligono(s), {m.km2} km2")
    ok &= m.n >= 1
    for src, dst, recorte, _ in PROMOCIONES:
        f = fuente_lake(src)
        dst = dst or src
        estado = "registrada" if ya_registrada(dst) else "pendiente"
        print(f"[fuente] {src}: {'OK ' + f.tabla_bq if f else 'NO ENCONTRADA'} -> {dst} ({estado})")
        ok &= f is not None
    u = q(municipio_cte() + """SELECT COUNT(*) n_total, COUNTIF(ST_INTERSECTS(u.geometry, mun.g)) n_lapaz,
              STRING_AGG(DISTINCT u.clasificac LIMIT 12) clases
              FROM `bcs2050.silver_geo.03__ordenamiento__ordenamiento_ecologico_uga__gob_bcs__20261027__v01` u, mun""")[0]
    print(f"[UGA] {u.n_total} UGA en el estado, {u.n_lapaz} tocan La Paz. Clases: {u.clases}")
    if u.n_total != 56:
        print("   AVISO: el POERBCS 2026 tiene 56 UGA; esta capa tiene otro numero. Confirmar instrumento y criterios.")
    a = q("SELECT STRING_AGG(DISTINCT programas LIMIT 10) p, COUNT(*) n FROM "
          "`bcs2050.silver_tab.03_003__ordenamiento__normas_uso_suelo_apsdu__implan_lp__2024__v01`")[0]
    print(f"[APSDU] {a.n} normas; programas: {a.p}")
    print("   AVISO: confirmar si estas normas son del PDUCP de La Paz o de un PSDU/PSRDU subregional.")
    try:
        import ee  # noqa
        print("[earthengine] libreria disponible")
    except ImportError:
        print("[earthengine] FALTA: pip install earthengine-api")
    qa["verificacion_ok"] = bool(ok)
    print("\nVERIFICACION", "OK" if ok else "CON PROBLEMAS (revisa arriba antes de promover)")


def promover():
    for src, dst, recorte, nota in PROMOCIONES:
        dst = dst or src
        r = {"layer_id": dst, "origen": src}
        f = fuente_lake(src)
        if f is None:
            print(f"SALTO {dst}: no esta vigente en el lake"); r["estado"] = "sin_fuente"; qa["resultados"].append(r); continue
        if ya_registrada(dst):
            print(f"SALTO {dst}: ya registrada en el piloto"); r["estado"] = "ya_existia"; qa["resultados"].append(r); continue
        clase = f.clase
        tabla = nombre_tabla("gold", clase, dst)
        prefijo = ruta_gcs("gold", clase, dst)
        if tabla_existe(tabla) or any(pil.list_blobs(prefix=prefijo, max_results=1)):
            print(f"ALTO {dst}: existe la tabla o la ruta sin registro; revisar a mano"); r["estado"] = "conflicto"
            qa["resultados"].append(r); continue
        es_geo = clase == "geo"
        filtro = es_geo and recorte
        cluster = "CLUSTER BY geometry " if es_geo else ""
        print(f"-> {dst}")
        if filtro:
            q(f"CREATE TABLE `{tabla}` {cluster}AS " + municipio_cte() +
              f"SELECT t.* FROM `{f.tabla_bq}` t, mun WHERE ST_INTERSECTS(t.geometry, mun.g)")
        else:
            q(f"CREATE TABLE `{tabla}` {cluster}AS SELECT t.* FROM `{f.tabla_bq}` t")
        n = q(f"SELECT COUNT(*) n FROM `{tabla}`")[0].n
        if n == 0:
            bq.delete_table(tabla)
            print(f"   ALTO: 0 registros; tabla borrada"); r["estado"] = "vacia"; qa["resultados"].append(r); continue
        hc, hg, bbox = huellas(tabla, es_geo)
        uri = f"gs://{BUCKET}/{prefijo}{dst}_v01_*.parquet"
        q(f"EXPORT DATA OPTIONS(uri='{uri}', format='PARQUET', overwrite=false) AS SELECT * FROM `{tabla}`")
        geo = partes(dst)[0]
        limit = f" | Piloto {HOY.isoformat()}: {nota}"
        if es_geo:
            limit += " | Geometria exportada a parquet como WKT (EPSG:4326)."
        q(f"""INSERT INTO `{DS}.gov_layer_catalog` ({COLS_CAT})
              SELECT @dst, 'v01', 'vigente', c.clase, @geo, '03', @mun, c.tema, c.subtema, c.fuente,
                     c.autor_institucional, c.fecha_corte, c.crs_original, @n, c.tipo_geometria,
                     IF(@bbox IS NULL, NULL, ST_GEOGFROMTEXT(@bbox, make_valid => TRUE)), c.sha256_bronze, @hg, @hc,
                     @hv, c.capas_hermanas, @uri, @tabla, c.licencia, CONCAT(IFNULL(c.limitaciones, ''), @lim),
                     CURRENT_TIMESTAMP(), @rid, 'gold'
              FROM `{LAKE_CAT}` c WHERE c.layer_id=@src AND c.version=@sv AND c.estado='vigente'""",
          [P("dst", "STRING", dst), P("geo", "STRING", geo), P("mun", "STRING", "003" if geo == "03-003" else None),
           P("n", "INT64", n), P("bbox", "STRING", bbox), P("hg", "STRING", hg), P("hc", "STRING", hc),
           P("hv", "STRING", sha256_txt(f"{dst}|v01|{hc}")), P("uri", "STRING", uri), P("tabla", "STRING", tabla),
           P("lim", "STRING", limit), P("rid", "STRING", f"{dst}#gold#{hc[:12]}"), P("src", "STRING", src),
           P("sv", "STRING", f.version)])
        transf = ("copia de silver del lake" + (", recorte ST_INTERSECTS con limite municipal INEGI 2025 (03003)"
                                                if filtro else "") + "; export parquet")
        linaje(dst, "v01", f.huella_contenido, f.uri_silver, transf)
        linaje(dst, "v01", sha256_txt(MUN_TAB), f"bq://{MUN_TAB}", "limite municipal para el recorte") if filtro else None
        print(f"   {n:,} registros | {tabla}")
        r.update(estado="publicada", n=n, tabla=tabla, uri=uri, huella_contenido=hc)
        qa["resultados"].append(r)


def ee_region():
    import ee
    ee.Initialize(project=PROY)
    gj = q(f"SELECT ST_ASGEOJSON(ST_SIMPLIFY(geometry, 50)) g FROM `{MUN_TAB}` WHERE CVEGEO='{CVEGEO}'")[0].g
    return ee, ee.Geometry(json.loads(gj))


def ee_iniciar():
    ee, reg = ee_region()
    activas = {o["metadata"].get("description") for o in ee.data.listOperations()
               if o.get("metadata", {}).get("state") in ("PENDING", "RUNNING")}
    for desc, cfg in EE_TAREAS.items():
        if desc in activas:
            print(f"SALTO {desc}: ya hay una tarea activa"); continue
        if any(pil.list_blobs(prefix=cfg["prefijo"], max_results=1)):
            print(f"SALTO {desc}: ya hay archivos en gs://{BUCKET}/{cfg['prefijo']}*; corre ee_registrar"); continue
        if desc == "bcs2050_dem_glo30_lapaz":
            img = (ee.ImageCollection("COPERNICUS/DEM/GLO30").select("DEM").filterBounds(reg).mosaic()
                   .clip(reg).toFloat().rename("elevacion_m"))
            task = ee.batch.Export.image.toCloudStorage(
                image=img, description=desc, bucket=BUCKET, fileNamePrefix=cfg["prefijo"], region=reg, scale=30,
                crs="EPSG:6372", maxPixels=1e11, fileFormat="GeoTIFF", formatOptions={"cloudOptimized": True})
        else:
            fc = ee.FeatureCollection("GOOGLE/Research/open-buildings/v3/polygons").filterBounds(reg)
            task = ee.batch.Export.table.toCloudStorage(
                collection=fc, description=desc, bucket=BUCKET, fileNamePrefix=cfg["prefijo"], fileFormat="GeoJSON")
        task.start()
        print(f"Tarea {desc}: {task.id} -> gs://{BUCKET}/{cfg['prefijo']}*")
        qa["resultados"].append({"tarea": desc, "id": task.id})


def ee_estado():
    import ee
    ee.Initialize(project=PROY)
    for desc in EE_TAREAS:
        ops = sorted([o for o in ee.data.listOperations() if o.get("metadata", {}).get("description") == desc],
                     key=lambda o: o["metadata"].get("createTime", ""), reverse=True)
        print(f"{desc}: {ops[0]['metadata'].get('state') if ops else 'NINGUNA'}")


def ee_registrar():
    for desc, cfg in EE_TAREAS.items():
        blobs = [b for b in pil.list_blobs(prefix=cfg["prefijo"]) if not b.name.endswith("/")]
        if not blobs:
            print(f"SALTO {desc}: sin archivos todavia (revisa ee_estado)"); continue
        for b in blobs:
            nombre = os.path.basename(b.name)
            sha, uri = ingresar_bronze(ORIGEN_WEB, "web_descarga", cfg["ubicacion"], nombre, blob_tmp=b)
            b.delete()
            print(f"bronze {nombre}: {uri}")
            qa["resultados"].append({"tarea": desc, "sha256": sha, "uri": uri})


def transporte():
    e = q(f"SELECT ST_EXTENT(geometry) e FROM `{MUN_TAB}` WHERE CVEGEO='{CVEGEO}'")[0].e
    bbox = f"{e['ymin']},{e['xmin']},{e['ymax']},{e['xmax']}"
    consulta = (f'[out:json][timeout:300];('
                f'relation["type"="route"]["route"~"^(bus|share_taxi|minibus|trolleybus)$"]({bbox});'
                f'node["highway"="bus_stop"]({bbox});node["public_transport"="platform"]({bbox});'
                f'node["public_transport"="stop_position"]({bbox}););out geom;')
    local = os.path.join(RUN_DIR, f"osm_transporte_lapaz_{HOY_S}.json")
    datos = urllib.parse.urlencode({"data": consulta}).encode()
    url_ok = None
    for url in OVERPASS:
        try:
            descargar(url, local, data=datos)
            url_ok = url
            break
        except Exception as e:
            print(f"   {url} fallo: {e}")
    if not url_ok:
        sys.exit("ALTO: ningun servidor Overpass respondio; reintenta mas tarde.")
    d = json.load(open(local, encoding="utf-8"))["elements"]
    rutas = sum(1 for x in d if x["type"] == "relation")
    print(f"OSM: {rutas} rutas, {len(d) - rutas} paradas")
    if not d:
        print("ALTO: Overpass no devolvio elementos; no se ingesta nada."); return
    sha, uri = ingresar_bronze(ORIGEN_WEB, "web_descarga",
                               f"{url_ok}#transporte_lapaz_bbox_{HOY_S}",
                               os.path.basename(local), local=local)
    print(f"bronze: {uri}")
    qa["resultados"].append({"capa": "transporte_osm", "rutas": rutas, "paradas": len(d) - rutas, "uri": uri})


def instrumentos():
    lid = f"03_ordenamiento_instrumentos-planeacion-catalogo_twin_{HOY_S}"
    if ya_registrada(lid):
        print(f"SALTO {lid}: ya registrada"); return
    local = os.path.join(RUN_DIR, "planning_catalog.py")
    descargar(IVAN_URL, local, timeout=120)
    sha, uri_b = ingresar_bronze(ORIGEN_WEB, "repo_git", IVAN_URL, "planning_catalog.py", local=local)
    arbol = ast.parse(open(local, encoding="utf-8").read())  # se lee como texto; no se ejecuta codigo de terceros
    filas = []
    for n in ast.walk(arbol):
        if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "_inst":
            d = {k.arg: ast.literal_eval(k.value) for k in n.keywords}
            d = {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v) for k, v in d.items()}
            d.update(verificado_boge=False, fuente_catalogo=f"repo Ivan {IVAN_COMMIT[:7]}")
            filas.append(d)
    if not filas:
        print("ALTO: no se encontraron instrumentos en el archivo"); return
    import pandas as pd
    df = pd.DataFrame(filas)
    df["effective_year"] = pd.to_numeric(df.get("effective_year"), errors="coerce").astype("Int64")
    tabla = nombre_tabla("silver", "tab", lid)
    prefijo = ruta_gcs("silver", "tab", lid)
    if tabla_existe(tabla) or any(pil.list_blobs(prefix=prefijo, max_results=1)):
        print(f"ALTO {lid}: existe la tabla o la ruta; revisar"); return
    pq = os.path.join(RUN_DIR, f"{lid}_v01.parquet")
    df.to_parquet(pq, index=False)
    hc = sha256_archivo(pq)
    uri = f"gs://{BUCKET}/{prefijo}{lid}_v01.parquet"
    pil.blob(uri.replace(f"gs://{BUCKET}/", "")).upload_from_filename(pq)
    bq.load_table_from_uri(uri, tabla, job_config=bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.PARQUET, write_disposition="WRITE_EMPTY")).result()
    q(f"""INSERT INTO `{DS}.gov_layer_catalog` ({COLS_CAT}) VALUES (@l, 'v01', 'vigente', 'tab', '03', '03', NULL,
          'ordenamiento', 'instrumentos-planeacion-catalogo', 'twin', @autor, @fc, NULL, @n, NULL, NULL, @shab, NULL,
          @hc, @hv, @herm, @uri, @tabla, 'uso interno BCS2050', @lim, CURRENT_TIMESTAMP(), @rid, 'silver')""",
      [P("l", "STRING", lid), P("autor", "STRING", "BCS2050 (base: catalogo del gemelo de Ivan)"),
       P("fc", "STRING", HOY_S), P("n", "INT64", len(df)), A("shab", "STRING", [sha]), P("hc", "STRING", hc),
       P("hv", "STRING", sha256_txt(f"{lid}|v01|{hc}")), A("herm", "STRING", []), P("uri", "STRING", uri),
       P("tabla", "STRING", tabla),
       P("lim", "STRING", "NO verificado: fechas BOGE, estatus legal y jerarquia deben confirmarse contra el BOGE antes "
                          "de usarse en el pre-dictamen. Se queda en silver hasta esa verificacion."),
       P("rid", "STRING", f"{lid}#silver#{hc[:12]}")])
    linaje(lid, "v01", sha, uri_b, "lectura AST de llamadas _inst (sin ejecutar codigo); campo verificado_boge=false")
    print(f"{len(df)} instrumentos -> {tabla}")
    qa["resultados"].append({"layer_id": lid, "n": len(df), "tabla": tabla, "uri": uri})


def pendientes():
    lista = [
        ("Red hidraulica y consumos", "OOMSAPAS La Paz", "Yair + Ivan (gestion)", "Simulacion de red (WNTR)"),
        ("Licencias y desarrollos autorizados vigentes", "IMPLAN / Desarrollo Urbano La Paz", "Ruth (solicitud)",
         "Cascada de vivienda: compromisos existentes"),
        ("Lluvia de diseno (IDF)", "CONAGUA / SMN", "Yair", "Riesgo C6 e inundacion por arroyos"),
        ("Criterios de regulacion POERBCS 2026", "BOGE 21-ene-2026", "Yair",
         "Solo si 'verificar' confirma que la capa UGA no es el POERBCS 2026 o no trae criterios"),
        ("Rutas oficiales de transporte La Paz", "Municipio de La Paz", "Ruth (solicitud)", "OSM queda como interina"),
        ("Zonificacion y normas oficiales", "IMPLAN La Paz", "Ruth (solicitud en curso)", "Quitar estatus interina"),
    ]
    for d, fte, quien, uso in lista:
        print(f"- {d} | {fte} | {quien} | {uso}")
    qa["resultados"] = [dict(zip(("dato", "fuente", "responsable", "uso"), x)) for x in lista]


ACCIONES = {"verificar": verificar, "promover": promover, "ee_iniciar": ee_iniciar, "ee_estado": ee_estado,
            "ee_registrar": ee_registrar, "transporte": transporte, "instrumentos": instrumentos,
            "pendientes": pendientes}
if ACCION not in ACCIONES:
    sys.exit(f"Accion desconocida: {ACCION}. Opciones: {', '.join(ACCIONES)}")
try:
    ACCIONES[ACCION]()
finally:
    qa["fin_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    with open(os.path.join(RUN_DIR, f"qa_{ACCION}.json"), "w", encoding="utf-8") as f:
        json.dump(qa, f, ensure_ascii=False, indent=2, default=str)
