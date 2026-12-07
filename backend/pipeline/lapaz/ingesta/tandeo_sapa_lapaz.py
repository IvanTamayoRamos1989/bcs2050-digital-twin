"""Piloto gemelo La Paz - Tandeo SAPA La Paz (https://tandeo.sapalapaz.gob.mx/) al data lake del piloto.

El sitio es un mapa por colonia que carga sus datos con JavaScript. Este script no supone de donde vienen:
  descubrir  Baja la pagina y sus scripts, y busca de donde salen los datos: archivos .json/.geojson/.kml/.csv,
             APIs, servicios ArcGIS (FeatureServer/MapServer) o GeoJSON escrito dentro del JavaScript.
             Guarda todo en la carpeta de la corrida y lista lo que encontro. No escribe en GCP.
  ingestar   Repite el descubrimiento, baja cada fuente de datos y:
               - guarda el original en bronze del piloto (sha256, indice, ocurrencia; mismas reglas del lake);
               - si es geografico (GeoJSON, ArcGIS): publica silver_geo en EPSG:4326 con geometria valida;
               - si es tabla (JSON de registros, CSV): publica silver_tab;
               - registra catalogo y linaje, y compara contra el tandeo del visor municipal (281 sectores).
Escribe SOLO en el piloto (gs://bcs2050-twin-lapaz-piloto, bcs2050.twin_lapaz). Nunca sobrescribe.

Uso: python tandeo_sapa_lapaz.py <descubrir|ingestar> <commit_git> <carpeta_corrida>
"""
import sys, os, re, ssl, json, hashlib, datetime, urllib.request, urllib.parse
from html.parser import HTMLParser

ACCION, COMMIT, RUN_DIR = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(RUN_DIR, exist_ok=True)
SCRIPT = "backend/pipeline/lapaz/ingesta/tandeo_sapa_lapaz.py"
SITIO = "https://tandeo.sapalapaz.gob.mx/"
PROY, BUCKET, DS = "bcs2050", "bcs2050-twin-lapaz-piloto", "bcs2050.twin_lapaz"
HOY = datetime.date.today()
HOY_S = HOY.strftime("%Y%m%d")
ORIGEN = "F10"
TANDEO_VISOR = "bcs2050.twin_lapaz.gold_geo__03_003__agua__tandeo__lapaz_visor__20261030__v01"
UA = {"User-Agent": "Mozilla/5.0 (bcs2050-twin-lapaz; piloto gemelo La Paz)", "Accept": "*/*"}
EXT_DATOS = (".json", ".geojson", ".topojson", ".kml", ".kmz", ".csv", ".pmtiles")
PISTAS_API = ("/api/", "featureserver", "mapserver", "/wfs", "/rest/", "query?", "supabase", "firebaseio",
              "sheets.googleapis", "docs.google.com/spreadsheets", "graphql", ".php")

try:
    import certifi
    CTX = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    CTX = ssl.create_default_context()
qa = {"accion": ACCION, "commit_git": COMMIT, "sitio": SITIO,
      "inicio_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "fuentes": []}


def bajar(url, data=None, timeout=120):
    req = urllib.request.Request(url, data=data, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout, context=CTX) as r:
        return r.read(), r.headers.get("Content-Type", "")


def guardar(nombre, contenido):
    p = os.path.join(RUN_DIR, re.sub(r"[^\w.\-]", "_", nombre)[:120])
    with open(p, "wb") as f:
        f.write(contenido)
    return p


class Etiquetas(HTMLParser):
    def __init__(self):
        super().__init__(); self.src = []; self.inline = []; self._en_script = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script":
            self._en_script = "src" not in a
            if a.get("src"): self.src.append(a["src"])
        if tag in ("link", "iframe", "embed", "object") and (a.get("href") or a.get("src") or a.get("data")):
            self.src.append(a.get("href") or a.get("src") or a.get("data"))

    def handle_endtag(self, tag):
        if tag == "script": self._en_script = False

    def handle_data(self, d):
        if self._en_script and d.strip(): self.inline.append(d)


EXCLUIR = ("maps.googleapis.com", "maps.gstatic.com", "fonts.googleapis.com", "cdn.", "unpkg.com", "jsdelivr")


def urls_en(texto, base):
    return {u for u in _urls_en(texto, base) if not any(x in u.lower() for x in EXCLUIR)}


def _urls_en(texto, base):
    out = set()
    for m in re.finditer(r"""["'`]((?:https?:)?//[^"'`\s]+|/?[\w\-./]+\.(?:json|geojson|topojson|kml|kmz|csv|pmtiles)(?:\?[^"'`\s]*)?)["'`]""", texto):
        u = urllib.parse.urljoin(base, m.group(1))
        lu = u.lower()
        if lu.split("?")[0].endswith(EXT_DATOS) or any(p in lu for p in PISTAS_API):
            out.add(u)
    for m in re.finditer(r"""["'`](/?[\w\-./]*(?:api/|\.php|/query|featureserver|mapserver)[^"'`\s]*)["'`]""", texto, re.I):
        out.add(urllib.parse.urljoin(base, m.group(1)))
    return out


def geojson_incrustado(texto):
    """Extrae objetos {"type":"FeatureCollection",...} escritos dentro del JavaScript (balanceando llaves)."""
    hallados = []
    for m in re.finditer(r"""\{\s*["']?type["']?\s*:\s*["']FeatureCollection["']""", texto):
        i, nivel, en_cadena, esc = m.start(), 0, None, False
        for j in range(i, len(texto)):
            c = texto[j]
            if en_cadena:
                if esc: esc = False
                elif c == "\\": esc = True
                elif c == en_cadena: en_cadena = None
                continue
            if c in "\"'": en_cadena = c
            elif c == "{": nivel += 1
            elif c == "}":
                nivel -= 1
                if nivel == 0:
                    bloque = texto[i:j + 1]
                    try:
                        hallados.append(json.loads(bloque))
                    except json.JSONDecodeError:
                        try:
                            hallados.append(json.loads(re.sub(r"(?<=[{,])\s*(\w+)\s*:", r'"\1":', bloque)))
                        except json.JSONDecodeError:
                            pass
                    break
    return hallados


def descubrir():
    html, _ = bajar(SITIO)
    guardar("index.html", html)
    p = Etiquetas(); p.feed(html.decode("utf-8", "replace"))
    textos = [("index.html", html.decode("utf-8", "replace"))] + [(f"inline_{i}.js", t) for i, t in enumerate(p.inline)]
    recursos = []
    for s in p.src:
        u = urllib.parse.urljoin(SITIO, s)
        if u.lower().split("?")[0].endswith((".js", ".mjs")) or "/js/" in u.lower():
            try:
                c, _ = bajar(u)
                guardar(os.path.basename(urllib.parse.urlparse(u).path) or "script.js", c)
                textos.append((u, c.decode("utf-8", "replace")))
                recursos.append(u)
            except Exception as e:
                print(f"   no se pudo bajar {u}: {e}")
        elif u.lower().split("?")[0].endswith(EXT_DATOS):
            recursos.append(u)
    candidatos, incrustados = set(), []
    for nombre, t in textos:
        candidatos |= urls_en(t, SITIO)
        for g in geojson_incrustado(t):
            incrustados.append((nombre, g))
    print(f"Pagina: {len(html):,} bytes | scripts: {len(recursos)} | URLs de datos candidatas: {len(candidatos)} | "
          f"GeoJSON dentro del JS: {len(incrustados)}")
    for u in sorted(candidatos):
        print("   URL:", u)
    for n, g in incrustados:
        print(f"   GeoJSON en {n}: {len(g.get('features', []))} elementos")
    if not candidatos and not incrustados:
        print("AVISO: no encontre la fuente. Revisa a mano los .js guardados en", RUN_DIR,
              "(busca 'fetch(', 'ajax', 'L.geoJSON', 'url:'). Pasame el nombre del archivo o la URL que veas.")
    qa["candidatos"], qa["incrustados"] = sorted(candidatos), [(n, len(g.get("features", []))) for n, g in incrustados]
    return sorted(candidatos), incrustados


# ------------------------------------------------------------------ ingesta (GCP)
def ingestar():
    candidatos, incrustados = descubrir()
    import pandas as pd, geopandas as gpd, shapely
    from google.cloud import bigquery, storage
    bq = bigquery.Client(project=PROY)
    pil = storage.Client(project=PROY).bucket(BUCKET)
    P = bigquery.ScalarQueryParameter

    def q(sql, params=()):
        return list(bq.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=list(params))).result())

    def sha_archivo(p):
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
        return h.hexdigest()

    def bronze(local, ubicacion):
        sha, tam, nombre = sha_archivo(local), os.path.getsize(local), os.path.basename(local)
        uri = f"gs://{BUCKET}/bronze/origen={ORIGEN}/entrega={HOY.isoformat()}/sha256={sha}/{nombre}"
        n = q(f"SELECT COUNT(*) n FROM (SELECT sha256 FROM `bcs2050.gov_control.bronze_indice` WHERE sha256=@s "
              f"UNION ALL SELECT sha256 FROM `{DS}.gov_bronze_indice` WHERE sha256=@s)", [P("s", "STRING", sha)])[0].n
        if n == 0:
            b = pil.blob(uri.replace(f"gs://{BUCKET}/", "")); b.upload_from_filename(local); b.reload()
            q(f"""INSERT INTO `{DS}.gov_bronze_indice` (sha256, uri_bronze, bytes, extension, origen_primero,
                  entrega_primera, md5_gcs, crc32c_gcs, ingestado_en)
                  VALUES (@s, @u, @b, @e, @o, CURRENT_DATE(), @m, @c, CURRENT_TIMESTAMP())""",
              [P("s", "STRING", sha), P("u", "STRING", uri), P("b", "INT64", tam),
               P("e", "STRING", nombre.rsplit(".", 1)[-1].lower()), P("o", "STRING", ORIGEN),
               P("m", "STRING", b.md5_hash), P("c", "STRING", b.crc32c)])
        q(f"""INSERT INTO `{DS}.gov_ocurrencias` (sha256, origen, ubicacion, tipo_ubicacion, ruta_interna_zip,
              nombre_original, bytes, entrega, registrado_en)
              VALUES (@s, @o, @u, 'web_descarga', NULL, @n, @b, CURRENT_DATE(), CURRENT_TIMESTAMP())""",
          [P("s", "STRING", sha), P("o", "STRING", ORIGEN), P("u", "STRING", ubicacion), P("n", "STRING", nombre),
           P("b", "INT64", tam)])
        return sha, uri

    def registrar(lid, clase, n, tabla, uri, hc, sha_b, uri_b, bbox, limit, tipo_geom=None):
        if q(f"SELECT 1 FROM `{DS}.gov_layer_catalog` WHERE layer_id=@l AND version='v01'", [P("l", "STRING", lid)]):
            raise SystemExit(f"ALTO: {lid} ya registrada")
        geo, tema, sub, fuente, fecha = lid.split("_")
        q(f"""INSERT INTO `{DS}.gov_layer_catalog` (layer_id, version, estado, clase, geografia, cve_ent, cve_mun, tema,
              subtema, fuente, autor_institucional, fecha_corte, crs_original, n_features, tipo_geometria, bbox,
              sha256_bronze, huella_geometria, huella_contenido, huella_version, capas_hermanas, uri_silver, tabla_bq,
              licencia, limitaciones, registrado_en, registro_id, zona)
              VALUES (@l, 'v01', 'vigente', @cl, @geo, '03', '003', @tema, @sub, @fte, 'SAPA La Paz (sitio Tandeo SAPA)',
              @fc, @crs, @n, @tg, IF(@bbox IS NULL, NULL, ST_GEOGFROMTEXT(@bbox, make_valid => TRUE)), [@sha], NULL, @hc,
              @hv, [], @uri, @tabla, 'Publicacion web oficial de acceso publico - sin licencia explicita', @lim,
              CURRENT_TIMESTAMP(), @rid, 'silver')""",
          [P("l", "STRING", lid), P("cl", "STRING", clase), P("geo", "STRING", geo), P("tema", "STRING", tema),
           P("sub", "STRING", sub), P("fte", "STRING", fuente), P("fc", "STRING", fecha),
           P("crs", "STRING", "EPSG:4326" if clase == "geo" else None), P("n", "INT64", int(n)),
           P("tg", "STRING", tipo_geom), P("bbox", "STRING", bbox), P("sha", "STRING", sha_b), P("hc", "STRING", hc),
           P("hv", "STRING", hashlib.sha256(f"{lid}|v01|{hc}".encode()).hexdigest()), P("uri", "STRING", uri),
           P("tabla", "STRING", tabla), P("lim", "STRING", limit), P("rid", "STRING", f"{lid}#silver#{hc[:12]}")])
        q(f"""INSERT INTO `{DS}.gov_linaje` (layer_id, version, sha256_origen, uri_origen, transformacion, script,
              commit_git, ejecutado_en) VALUES (@l, 'v01', @s, @u, @t, @sc, @c, CURRENT_TIMESTAMP())""",
          [P("l", "STRING", lid), P("s", "STRING", sha_b), P("u", "STRING", uri_b),
           P("t", "STRING", "normalizacion de columnas, EPSG:4326, make_valid" if clase == "geo" else "aplanado json/csv"),
           P("sc", "STRING", SCRIPT), P("c", "STRING", COMMIT)])

    def nombre_capa(sub, i):
        return f"03-003_agua_{sub}{'' if i == 0 else f'-{i + 1}'}_sapa-lapaz_{HOY_S}"

    def publicar_geo(gdf, sub, i, sha_b, uri_b, origen_url):
        gdf = gdf.to_crs(4326) if gdf.crs else gdf.set_crs(4326)
        gdf = gdf[gdf.geometry.notna()].copy()
        gdf["geometry"] = shapely.make_valid(gdf.geometry.values)
        gdf.columns = [re.sub(r"\W+", "_", str(c)).strip("_").lower() or "col" if c != "geometry" else c for c in gdf.columns]
        for c in gdf.columns:
            if c != "geometry" and gdf[c].map(lambda v: isinstance(v, (dict, list))).any():
                gdf[c] = gdf[c].map(lambda v: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v)
        lid = nombre_capa(sub, i)
        tabla = f"{DS}.silver_geo__{lid.replace('-', '_').replace('03_003_agua_', '03_003__agua__').replace('_sapa_lapaz_', '__sapa_lapaz__')}__v01"
        uri = f"gs://{BUCKET}/silver/geo/agua/{lid.split('_')[2]}/03-003/{lid}/v01/{lid}_v01.parquet"
        if pil.blob(uri.replace(f"gs://{BUCKET}/", "")).exists():
            raise SystemExit(f"ALTO: ya existe {uri}")
        local = os.path.join(RUN_DIR, f"{lid}_v01.parquet")
        gdf.to_parquet(local, index=False)
        hc = sha_archivo(local)
        pil.blob(uri.replace(f"gs://{BUCKET}/", "")).upload_from_filename(local)
        stg = pd.DataFrame(gdf.drop(columns="geometry")).assign(geometry_wkt=shapely.to_wkt(gdf.geometry.values))
        stg_local = os.path.join(RUN_DIR, f"_stg_{lid}.parquet"); stg.to_parquet(stg_local, index=False)
        ruta = f"tmp/bq_staging/{os.path.basename(RUN_DIR)}/{lid}.parquet"
        pil.blob(ruta).upload_from_filename(stg_local)
        stg_tab = f"{DS}._stg_{re.sub(r'[^0-9A-Za-z_]', '_', os.path.basename(RUN_DIR))}_{i}"
        bq.load_table_from_uri(f"gs://{BUCKET}/{ruta}", stg_tab, job_config=bigquery.LoadJobConfig(
            source_format=bigquery.SourceFormat.PARQUET, write_disposition="WRITE_EMPTY")).result()
        q(f"CREATE TABLE `{tabla}` CLUSTER BY geometry AS SELECT * EXCEPT(geometry_wkt), "
          f"ST_GEOGFROMTEXT(geometry_wkt, make_valid => TRUE) AS geometry FROM `{stg_tab}`")
        bq.delete_table(stg_tab); pil.blob(ruta).delete(); os.remove(stg_local)
        tg = "|".join(sorted(set(gdf.geom_type)))
        minx, miny, maxx, maxy = gdf.total_bounds
        bbox = f"POLYGON(({minx} {miny},{maxx} {miny},{maxx} {maxy},{minx} {maxy},{minx} {miny}))"
        registrar(lid, "geo", len(gdf), tabla, uri, hc, sha_b, uri_b, bbox,
                  f"Fuente: {origen_url}. Descargado {HOY.isoformat()} del sitio publico de SAPA La Paz; sin revision "
                  f"oficial del organismo. Horarios y dias tal como los publica el sitio.", tg)
        cmp = q(f"""SELECT (SELECT COUNT(*) FROM `{tabla}`) n_sapa, (SELECT COUNT(*) FROM `{TANDEO_VISOR}`) n_visor,
                    (SELECT COUNT(*) FROM `{tabla}` s WHERE EXISTS (SELECT 1 FROM `{TANDEO_VISOR}` v
                       WHERE ST_INTERSECTS(s.geometry, v.geometry))) n_traslapa""")[0]
        print(f"   {len(gdf):,} elementos ({tg}) -> {tabla}")
        print(f"   vs visor municipal: SAPA {cmp.n_sapa} | visor {cmp.n_visor} | SAPA que tocan el visor {cmp.n_traslapa}")
        qa["fuentes"].append({"origen": origen_url, "layer_id": lid, "tabla": tabla, "n": len(gdf),
                              "columnas": [c for c in gdf.columns if c != "geometry"], "comparacion": dict(cmp.items())})

    def publicar_tab(df, sub, i, sha_b, uri_b, origen_url):
        df = df.copy()
        df.columns = [re.sub(r"\W+", "_", str(c)).strip("_").lower() or "col" for c in df.columns]
        for c in df.columns:
            if df[c].map(lambda v: isinstance(v, (dict, list))).any():
                df[c] = df[c].map(lambda v: json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v)
        lid = nombre_capa(sub, i)
        tabla = f"{DS}.silver_tab__{lid.replace('-', '_').replace('03_003_agua_', '03_003__agua__').replace('_sapa_lapaz_', '__sapa_lapaz__')}__v01"
        uri = f"gs://{BUCKET}/silver/tab/agua/{lid.split('_')[2]}/03-003/{lid}/v01/{lid}_v01.parquet"
        local = os.path.join(RUN_DIR, f"{lid}_v01.parquet")
        df.astype({c: "string" for c in df.columns if df[c].dtype == object}).to_parquet(local, index=False)
        hc = sha_archivo(local)
        pil.blob(uri.replace(f"gs://{BUCKET}/", "")).upload_from_filename(local)
        bq.load_table_from_uri(uri, tabla, job_config=bigquery.LoadJobConfig(
            source_format=bigquery.SourceFormat.PARQUET, write_disposition="WRITE_EMPTY")).result()
        registrar(lid, "tab", len(df), tabla, uri, hc, sha_b, uri_b, None,
                  f"Fuente: {origen_url}. Descargado {HOY.isoformat()} del sitio publico de SAPA La Paz.")
        print(f"   {len(df):,} registros -> {tabla}")
        qa["fuentes"].append({"origen": origen_url, "layer_id": lid, "tabla": tabla, "n": len(df), "columnas": list(df.columns)})

    def arcgis_geojson(url):
        base = re.sub(r"/query.*$", "", url.split("?")[0])
        feats, off = [], 0
        while True:
            qs = urllib.parse.urlencode({"where": "1=1", "outFields": "*", "f": "geojson", "outSR": 4326,
                                         "resultOffset": off, "resultRecordCount": 1000})
            d = json.loads(bajar(f"{base}/query?{qs}")[0])
            feats += d.get("features", [])
            if not d.get("features") or not d.get("exceededTransferLimit") and len(d["features"]) < 1000:
                break
            off += len(d["features"])
        return {"type": "FeatureCollection", "features": feats}

    i = 0
    for nombre, g in incrustados:
        local = guardar(f"geojson_incrustado_{i}.geojson", json.dumps(g, ensure_ascii=False).encode())
        sha, uri_b = bronze(local, f"{SITIO}#{nombre}#geojson_incrustado_{i}")
        publicar_geo(gpd.GeoDataFrame.from_features(g["features"], crs=4326), "tandeo-colonias", i, sha, uri_b, f"{SITIO} ({nombre})")
        i += 1
    for u in candidatos:
        lu = u.lower()
        try:
            if "featureserver" in lu or "mapserver" in lu:
                g = arcgis_geojson(u)
                local = guardar(f"arcgis_{i}.geojson", json.dumps(g).encode())
            else:
                contenido, _ = bajar(u)
                local = guardar(os.path.basename(urllib.parse.urlparse(u).path) or f"fuente_{i}", contenido)
        except Exception as e:
            print(f"   SALTO {u}: {e}"); continue
        sha, uri_b = bronze(local, u)
        try:
            if local.lower().endswith((".csv",)):
                publicar_tab(pd.read_csv(local), "tandeo-colonias", i, sha, uri_b, u)
            else:
                d = json.load(open(local, encoding="utf-8"))
                if isinstance(d, dict) and d.get("type") == "FeatureCollection":
                    publicar_geo(gpd.GeoDataFrame.from_features(d["features"], crs=4326), "tandeo-colonias", i, sha, uri_b, u)
                elif isinstance(d, dict) and d.get("type") == "Topology":
                    print(f"   {u}: TopoJSON guardado en bronze; convertir en el siguiente paso")
                    continue
                else:
                    registros = d if isinstance(d, list) else next((v for v in d.values() if isinstance(v, list)), [d])
                    publicar_tab(pd.json_normalize(registros), "tandeo-horarios", i, sha, uri_b, u)
            i += 1
        except (ValueError, json.JSONDecodeError) as e:
            print(f"   {u}: guardado en bronze, pero no es JSON/CSV legible ({e})")
    if i == 0:
        print("No se publico ninguna capa. Revisa la salida de 'descubrir' y los archivos en", RUN_DIR)


try:
    {"descubrir": descubrir, "ingestar": ingestar}[ACCION]()
finally:
    qa["fin_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    json.dump(qa, open(os.path.join(RUN_DIR, f"qa_tandeo_{ACCION}.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2, default=str)
