"""Carga y validacion del contrato de evidencia (framework/contrato_evidencia.yaml). Sin GCP."""
from pathlib import Path

import yaml

LAPAZ = Path(__file__).resolve().parents[1]
CAMPOS = ("origen", "tipo_valor", "papel_legal", "estado_revision")


def cargar(ruta: Path = LAPAZ / "framework/contrato_evidencia.yaml"):
    cfg = yaml.safe_load(ruta.read_text(encoding="utf-8"))
    voc = cfg["vocabulario"]
    filas, errores = [], []
    for lid, v in cfg["capas"].items():
        if not isinstance(v, list) or len(v) != 5:
            errores.append(f"{lid}: se esperan 5 valores [origen, tipo_valor, papel_legal, estado_revision, nota]")
            continue
        fila = dict(zip(CAMPOS + ("nota",), v), layer_id=lid)
        for c in CAMPOS:
            if fila[c] not in voc[c]:
                errores.append(f"{lid}: {c}={fila[c]} no esta en el vocabulario")
        if fila["papel_legal"] == "STATUTORY_INSTRUMENT" and fila["origen"] != "OFFICIAL_AGENCY":
            errores.append(f"{lid}: solo una dependencia oficial puede emitir un instrumento legal")
        if fila["estado_revision"] == "INSTITUTIONALLY_ISSUED" and fila["origen"] != "OFFICIAL_AGENCY":
            errores.append(f"{lid}: INSTITUTIONALLY_ISSUED requiere origen OFFICIAL_AGENCY")
        if fila["tipo_valor"] in ("MODEL_ESTIMATE", "SCENARIO_ASSUMPTION") and fila["papel_legal"] == "STATUTORY_INSTRUMENT":
            errores.append(f"{lid}: una estimacion no puede ser instrumento legal")
        filas.append(fila)
    return filas, errores
