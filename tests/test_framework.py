"""El framework de planeacion es coherente antes de correr el motor."""
import csv

import pytest
import yaml
from conftest import LAPAZ

CRIT = ["C1", "C2", "C3", "C4", "C5", "C6", "C7"]
TIPOS = ["vivienda", "comercio", "turismo", "equipamiento"]
CFG = yaml.safe_load((LAPAZ / "framework/planeacion_lapaz_v0.1.yaml").read_text(encoding="utf-8"))


@pytest.mark.parametrize("tipo", TIPOS)
def test_pesos_suman_uno_y_estan_completos(tipo):
    w = CFG["pesos"][tipo]
    assert set(w) == set(CRIT)
    assert all(0 <= v <= 1 for v in w.values())
    assert sum(w.values()) == pytest.approx(1.0, abs=1e-9)


def test_parametros_en_rango():
    assert 0 < CFG["umbral_recomendacion"] < 1
    assert 0 < CFG["completitud_minima"] <= 1
    assert CFG["montecarlo"]["corridas"] >= 100
    assert set(CFG["estado_criterios"]) == set(CRIT)


def test_tabla_de_compatibilidad():
    with (LAPAZ / CFG["filtros"]["F1_norma"]["tabla"]).open(encoding="utf-8") as f:
        filas = list(csv.DictReader(f))
    assert filas, "tabla vacia"
    zonas = [r["zona_uso_normalizado"] for r in filas]
    assert len(zonas) == len(set(zonas)), "zona repetida en la tabla de compatibilidad"
    for r in filas:
        assert r["zona_uso_normalizado"] == r["zona_uso_normalizado"].strip().lower()
        assert all(r[t] in ("0", "1") for t in TIPOS), r
        if r["categoria"] == "restrictiva":
            assert all(r[t] == "0" for t in TIPOS), f"zona restrictiva que permite usos: {r}"
