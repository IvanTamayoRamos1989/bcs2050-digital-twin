"""Piloto gemelo La Paz - Punto 5: criterios de regulacion ecologica del POERBCS 2026 en tablas.

Fuente: decreto del POERBCS, Boletin Oficial BCS No. 09 del 21-ene-2026 (466 pp.), ya en bronze del lake
(sha256 dcc9df46...). La capa geografica de las 56 UGA ya esta en el piloto (69 poligonos; la UGA 54 viene partida).

Extrae (sin OCR; el PDF trae texto):
  1. Catalogo de criterios (pp. 339-465): clave, actividad, criterio, fundamentacion, motivacion.
     Si una clave aparece en el texto pero no salio en una tabla, se agrega con criterio vacio y marca.
  2. Criterios por UGA (fichas, pp. 41-337): generales y especificos de cada UGA, expandiendo listas como
     "TuSF 01, 02, 03" -> TuSF01, TuSF02, TuSF03.
Publica en el piloto como SILVER (extraccion automatica, sin revision humana):
  03_ordenamiento_criterios-regulacion-poerbcs_gob-bcs_20260121   (catalogo)
  03_ordenamiento_uga-criterios-poerbcs_gob-bcs_20260121          (UGA x criterio)
y deja un QA con cobertura (criterios por UGA, claves sin catalogo, UGA sin criterios).

Requiere: pip install pdfplumber
Uso: python poerbcs_criterios.py <commit_git> <carpeta_corrida>
"""
import sys, os, re, json, hashlib, datetime, collections
import pandas as pd
from google.cloud import bigquery, storage

COMMIT, RUN_DIR = sys.argv[1], sys.argv[2]
os.makedirs(RUN_DIR, exist_ok=True)
SCRIPT = "backend/pipeline/lapaz/ingesta/poerbcs_criterios.py"
PROY, BUCKET, DS = "bcs2050", "bcs2050-twin-lapaz-piloto", "bcs2050.twin_lapaz"
SHA_PDF = "dcc9df46890702f5664d789dfaf8c64e4e8c9927995dc618c9088af724ae5116"
URI_PDF = (f"gs://bcs2050-lake-bronze/origen=F07/entrega=2026-11-24/sha256={SHA_PDF}/"
           "2026-01-21_BOGE-BCS_POERBCS-Decreto-Boletin-Oficial-No09.pdf")
PAG_FICHAS, PAG_CATALOGO = (40, 337), (338, 465)   # indices 0-based [ini, fin)
LID_CAT = "03_ordenamiento_criterios-regulacion-poerbcs_gob-bcs_20260121"
LID_UGA = "03_ordenamiento_uga-criterios-poerbcs_gob-bcs_20260121"
PREFIJOS = ("CRE-G|CG-CC|CGR_|MinNM|MinM|TuSD|TuSF|AHu|AHr|CoMH|CoZC|CoRe|AgIn|AgrE|GanEx|GanInt|FnM|FM|ACU|PES_?|"
            "ENps|ENeo|Enps-eo|RAM|ANP|ADVC|If|Mn|MN|Co")
RX_COD = re.compile(rf"(?<![A-Za-z])({PREFIJOS})\s?(\d{{1,3}})(?!\d)")
RX_HDR = re.compile(r"^\s*(\d{2})\s+(.+?)\s*\((BCS\s?\d{2}\s?[A-Z]{2})\)\s*$", re.M)

bq = bigquery.Client(project=PROY)
gcs = storage.Client(project=PROY)
pil = gcs.bucket(BUCKET)
qa = {"commit_git": COMMIT, "script": SCRIPT, "inicio_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()}


def q(sql, params=()):
    return list(bq.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=list(params))).result())


def P(n, t, v):
    return bigquery.ScalarQueryParameter(n, t, v)


def sha256_archivo(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def clave_norm(pref, num):
    pref = pref.replace(" ", "").rstrip("_-")
    pref = {"MN": "Mn", "PES": "PES"}.get(pref, pref)
    return f"{pref}{int(num):02d}"


def claves_en(texto):
    return [clave_norm(m.group(1), m.group(2)) for m in RX_COD.finditer(texto or "")]


def expandir(s):
    """'TuSF 01, 02, 03 PES_ 01, 02' -> TuSF01, TuSF02, TuSF03, PES01, PES02 (solo prefijos conocidos)."""
    out, pre = [], None
    for t in re.findall(r"[A-Za-z][A-Za-z_\-]*\d*|\d+", (s or "").replace("\n", " ")):
        m = re.match(r"^([A-Za-z][A-Za-z_\-]*?)(\d+)$", t)
        if m and re.fullmatch(PREFIJOS, m.group(1).rstrip("_-") or "x"):
            pre = m.group(1); out.append(clave_norm(pre, m.group(2))); continue
        if t.isdigit():
            if pre: out.append(clave_norm(pre, t))
            continue
        pre = t if re.fullmatch(PREFIJOS, t.rstrip("_-")) else None
    return out


# ------------------------------------------------------------------ 0. guardas y PDF
for lid in (LID_CAT, LID_UGA):
    if q(f"SELECT 1 FROM `{DS}.gov_layer_catalog` WHERE layer_id=@l AND version='v01'", [P("l", "STRING", lid)]):
        sys.exit(f"ALTO: {lid} v01 ya esta registrada.")
import pdfplumber  # noqa: E402  (se importa aqui para que la guarda corra aunque falte)

local_pdf = os.path.join(RUN_DIR, "poerbcs_boge09_2026.pdf")
b, ruta = URI_PDF.replace("gs://", "").split("/", 1)
gcs.bucket(b).blob(ruta).download_to_filename(local_pdf)
if sha256_archivo(local_pdf) != SHA_PDF:
    sys.exit("ALTO: el sha256 del PDF no coincide con bronze.")
pdf = pdfplumber.open(local_pdf)
print(f"PDF: {len(pdf.pages)} paginas")

# ------------------------------------------------------------------ 1. catalogo de criterios
filas, actividad, ultimo = {}, None, None
claves_texto = collections.Counter()
for pn in range(*PAG_CATALOGO):
    pg = pdf.pages[pn]
    txt = pg.extract_text() or ""
    m = re.search(r"Actividad:\s*(.+)", txt)
    if m:
        actividad = m.group(1).strip()
    for c in claves_en(txt):
        claves_texto[c] += 1
    for t in pg.extract_tables():
        for r in t:
            celdas = [(x or "").replace("\n", " ").strip() for x in r]
            idx = next((i for i, x in enumerate(celdas) if RX_COD.fullmatch(x.replace(" ", ""))), None)
            if idx is None:
                # renglon de continuacion (texto que pasa a la siguiente fila o pagina)
                if ultimo and any(celdas) and len(celdas) >= 3:
                    resto = [x for x in celdas if x]
                    if resto and not RX_COD.search(" ".join(resto)):
                        ultimo["criterio"] = (ultimo["criterio"] + " " + resto[0]).strip()
                continue
            m2 = RX_COD.fullmatch(celdas[idx].replace(" ", ""))
            clave = clave_norm(m2.group(1), m2.group(2))
            resto = celdas[idx + 1:]
            ugas_raw = next((x for x in celdas[:idx] if re.fullmatch(r"[\d ,.\-yY]+", x) and "," in x), None)
            fila = dict(clave=clave, grupo=re.sub(r"\d+$", "", clave), actividad=actividad,
                        criterio=resto[0] if resto else "", fundamentacion=resto[1] if len(resto) > 1 else "",
                        motivacion=resto[2] if len(resto) > 2 else "", ugas_columna_raw=ugas_raw,
                        pagina_boge=pn + 1, extraccion="tabla")
            if clave not in filas:
                filas[clave] = fila
            ultimo = filas[clave]
for c in claves_texto:
    if c not in filas:
        filas[c] = dict(clave=c, grupo=re.sub(r"\d+$", "", c), actividad=None, criterio="", fundamentacion="",
                        motivacion="", ugas_columna_raw=None, pagina_boge=None, extraccion="solo_texto")
cat = pd.DataFrame(list(filas.values())).sort_values("clave").reset_index(drop=True)
cat["revisado"] = False
print(f"Catalogo: {len(cat)} claves ({(cat.extraccion == 'tabla').sum()} con texto; el decreto declara 450)")

# ------------------------------------------------------------------ 2. criterios por UGA (fichas)
ugas, cur = [], None
for pn in range(*PAG_FICHAS):
    pg = pdf.pages[pn]
    txt = pg.extract_text() or ""
    m = RX_HDR.search(txt)
    if m and sum(1 for l in txt.splitlines() if l.strip()) < 8:
        cur = dict(uga_num=m.group(1), uga_nombre=m.group(2).strip(), uga_clave=m.group(3).replace(" ", ""),
                   pagina_boge=pn + 1, generales=set(), especificos=set())
        ugas.append(cur)
        continue
    if not cur:
        continue
    g = re.search(r"Criterios de Regulaci.n Ecol.gicos Generales(.*?)(Pol.tica Ambiental|$)", txt, re.S)
    if g:
        cur["generales"] |= set(claves_en(g.group(1)[:800]))
    for t in pg.extract_tables():
        for r in t:
            celdas = [(x or "") for x in r]
            if len(celdas) >= 5 and "Criterios" not in celdas[-1]:
                cur["especificos"] |= set(expandir(celdas[-1]))
    # respaldo: recorta la columna "Criterios Ecologicos Especificos" por posicion (cuando la tabla no se detecta)
    hdr = [w for w in pg.extract_words() if re.fullmatch(r"Espec.ficos\.?", w["text"])]
    if hdr:
        cur["x0"] = min(w["x0"] for w in hdr) - 8
        y0 = max(w["bottom"] for w in hdr)
    else:
        y0 = 0
    if hdr:
        cur["ancho"] = pg.width
    if (cur.get("x0") is not None and cur.get("ancho") == pg.width and cur["x0"] < pg.width - 20
            and (hdr or "Pol" not in txt[:200])):
        col = pg.crop((max(0, cur["x0"]), y0, pg.width, pg.height)).extract_text() or ""
        cur["especificos"] |= set(expandir(col))
filas_uga = []
for u in ugas:
    for tipo, cods in (("general", u["generales"]), ("especifico", u["especificos"])):
        for c in sorted(cods):
            filas_uga.append(dict(uga_num=u["uga_num"], uga_clave=u["uga_clave"], uga_nombre=u["uga_nombre"],
                                  tipo=tipo, clave_criterio=c, en_catalogo=c in filas, pagina_ficha=u["pagina_boge"]))
ugc = pd.DataFrame(filas_uga)
encontradas = {u["uga_num"] for u in ugas}
qa["ugas_encontradas"] = len(ugas)
qa["ugas_faltantes"] = sorted({f"{i:02d}" for i in range(1, 57)} - encontradas)
qa["ugas_sin_especificos"] = [u["uga_clave"] for u in ugas if not u["especificos"]]
qa["claves_sin_catalogo"] = sorted(set(ugc.loc[~ugc.en_catalogo, "clave_criterio"])) if len(ugc) else []
qa["catalogo"] = {"claves": len(cat), "con_texto": int((cat.extraccion == "tabla").sum()), "declaradas": 450}
print(f"UGA: {len(ugas)} de 56 | faltan {qa['ugas_faltantes']} | sin especificos: {len(qa['ugas_sin_especificos'])}")
print(f"Relaciones UGA-criterio: {len(ugc)} | claves sin catalogo: {len(qa['claves_sin_catalogo'])}")

# UGA que tocan La Paz (para el QA del piloto)
lp = q("SELECT DISTINCT LPAD(SPLIT(CAST(clave_uga AS STRING), '_')[OFFSET(0)], 2, '0') n FROM "
       "`bcs2050.twin_lapaz.gold_geo__03_003__ordenamiento__ordenamiento_ecologico_uga__gob_bcs__20261027__v01`")
lp = {r.n for r in lp}
qa["la_paz"] = {"ugas": sorted(lp), "sin_ficha": sorted(lp - encontradas),
                "sin_especificos": sorted(u["uga_num"] for u in ugas if u["uga_num"] in lp and not u["especificos"])}
print(f"La Paz: {len(lp)} UGA | sin ficha: {qa['la_paz']['sin_ficha']} | sin especificos: {qa['la_paz']['sin_especificos']}")


# ------------------------------------------------------------------ 3. publicar (silver del piloto)
def publicar(df, lid, autor, limit):
    geo, tema, sub, fuente, fecha = lid.split("_")
    tabla = f"{DS}.silver_tab__{geo}__{tema}__{sub}__{fuente}__{fecha}__v01".replace("-", "_")
    uri = f"gs://{BUCKET}/silver/tab/{tema}/{sub}/{geo}/{lid}/v01/{lid}_v01.parquet"
    blob = pil.blob(uri.replace(f"gs://{BUCKET}/", ""))
    if blob.exists():
        sys.exit(f"ALTO: ya existe {uri}")
    local = os.path.join(RUN_DIR, f"{lid}_v01.parquet")
    df.to_parquet(local, index=False)
    hc = sha256_archivo(local)
    blob.upload_from_filename(local)
    bq.load_table_from_uri(uri, tabla, job_config=bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.PARQUET, write_disposition="WRITE_EMPTY")).result()
    q(f"""INSERT INTO `{DS}.gov_layer_catalog` (layer_id, version, estado, clase, geografia, cve_ent, cve_mun, tema,
          subtema, fuente, autor_institucional, fecha_corte, crs_original, n_features, tipo_geometria, bbox,
          sha256_bronze, huella_geometria, huella_contenido, huella_version, capas_hermanas, uri_silver, tabla_bq,
          licencia, limitaciones, registrado_en, registro_id, zona)
          VALUES (@l, 'v01', 'vigente', 'tab', '03', '03', NULL, @tema, @sub, @fte, @autor, '20260121', NULL, @n,
          NULL, NULL, [@sha], NULL, @hc, @hv, @herm, @uri, @tabla, 'Publicacion oficial (Boletin Oficial BCS)',
          @lim, CURRENT_TIMESTAMP(), @rid, 'silver')""",
      [P("l", "STRING", lid), P("tema", "STRING", tema), P("sub", "STRING", sub), P("fte", "STRING", fuente),
       P("autor", "STRING", autor), P("n", "INT64", len(df)), P("sha", "STRING", SHA_PDF), P("hc", "STRING", hc),
       P("hv", "STRING", hashlib.sha256(f"{lid}|v01|{hc}".encode()).hexdigest()),
       bigquery.ArrayQueryParameter("herm", "STRING", [x for x in (LID_CAT, LID_UGA) if x != lid]),
       P("uri", "STRING", uri), P("tabla", "STRING", tabla), P("lim", "STRING", limit),
       P("rid", "STRING", f"{lid}#silver#{hc[:12]}")])
    q(f"""INSERT INTO `{DS}.gov_linaje` (layer_id, version, sha256_origen, uri_origen, transformacion, script,
          commit_git, ejecutado_en) VALUES (@l, 'v01', @s, @u, @t, @sc, @c, CURRENT_TIMESTAMP())""",
      [P("l", "STRING", lid), P("s", "STRING", SHA_PDF), P("u", "STRING", URI_PDF),
       P("t", "STRING", "extraccion automatica de tablas y texto del PDF (pdfplumber), sin OCR"),
       P("sc", "STRING", SCRIPT), P("c", "STRING", COMMIT)])
    print(f"   {len(df):,} filas -> {tabla}")
    return tabla


AUT = "Gobierno de BCS (POERBCS 2026, BOGE No. 09, 21-ene-2026)"
LIM = ("Extraccion automatica del PDF del decreto; sin revision humana (campo revisado=false). "
       "Verificar contra el BOGE antes de usar en dictamenes.")
qa["tablas"] = [publicar(cat, LID_CAT, AUT, LIM + f" Claves con texto: {qa['catalogo']['con_texto']} de 450."),
                publicar(ugc, LID_UGA, AUT, LIM + f" UGA faltantes en la extraccion: {qa['ugas_faltantes'] or 'ninguna'}.")]
qa["fin_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
json.dump(qa, open(os.path.join(RUN_DIR, "qa_poerbcs_criterios.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=2, default=str)
print("Listo. QA:", os.path.join(RUN_DIR, "qa_poerbcs_criterios.json"))
