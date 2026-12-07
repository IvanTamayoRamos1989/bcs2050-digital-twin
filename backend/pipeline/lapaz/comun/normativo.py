"""Claves de criterios de regulacion ecologica (POERBCS 2026): normalizacion y expansion de listas."""
import re

PREFIJOS = ("CRE-G|CG-CC|CGR_|MinNM|MinM|TuSD|TuSF|AHu|AHr|CoMH|CoZC|CoRe|AgIn|AgrE|GanEx|GanInt|FnM|FM|ACU|PES_?|"
            "ENps|ENeo|Enps-eo|RAM|ANP|ADVC|If|Mn|MN|Co")
RX_COD = re.compile(rf"(?<![A-Za-z])({PREFIJOS})\s?(\d{{1,3}})(?!\d)")


def clave_norm(pref: str, num) -> str:
    """('TuSF ', '1') -> 'TuSF01'; 'MN' -> 'Mn'; quita '_' o '-' finales del prefijo."""
    pref = pref.replace(" ", "").rstrip("_-")
    pref = {"MN": "Mn"}.get(pref, pref)
    return f"{pref}{int(num):02d}"


def claves_en(texto: str) -> list:
    """Claves escritas completas en un texto ('CRE-G1, CG-CC12')."""
    return [clave_norm(m.group(1), m.group(2)) for m in RX_COD.finditer(texto or "")]


def expandir(s: str) -> list:
    """'TuSF 01, 02, 03 PES_ 01, 02' -> TuSF01, TuSF02, TuSF03, PES01, PES02 (solo prefijos conocidos)."""
    out, pre = [], None
    for t in re.findall(r"[A-Za-z][A-Za-z_\-]*\d*|\d+", (s or "").replace("\n", " ")):
        m = re.match(r"^([A-Za-z][A-Za-z_\-]*?)(\d+)$", t)
        if m and re.fullmatch(PREFIJOS, m.group(1).rstrip("_-") or "x"):
            pre = m.group(1)
            out.append(clave_norm(pre, m.group(2)))
            continue
        if t.isdigit():
            if pre:
                out.append(clave_norm(pre, t))
            continue
        pre = t if re.fullmatch(PREFIJOS, t.rstrip("_-")) else None
    return out
