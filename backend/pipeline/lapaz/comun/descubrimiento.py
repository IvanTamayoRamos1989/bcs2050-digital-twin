"""Descubrimiento de fuentes de datos en paginas web (scripts, URLs de datos, GeoJSON incrustado)."""
import re
import json
import urllib.parse
from html.parser import HTMLParser

EXT_DATOS = (".json", ".geojson", ".topojson", ".kml", ".kmz", ".csv", ".pmtiles")
PISTAS_API = ("/api/", "featureserver", "mapserver", "/wfs", "/rest/", "query?", "supabase", "firebaseio",
              "sheets.googleapis", "docs.google.com/spreadsheets", "graphql", ".php")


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
