import pytest

from comun.lluvia import bell, gumbel_kt, tabla_idf

SERIE = [20, 35, 41, 18, 77, 52, 30, 26, 95, 44, 39, 61, 22, 48, 33, 57, 28, 70, 36, 25]


def test_bell_vale_uno_en_60_min():
    assert bell(60) == pytest.approx(1.0, abs=0.01)


def test_gumbel_crece_con_el_periodo():
    ks = [gumbel_kt(t) for t in (2, 5, 10, 25, 50, 100)]
    assert ks == sorted(ks)
    assert gumbel_kt(2) == pytest.approx(-0.164, abs=0.001)


def test_idf_monotona():
    filas = tabla_idf(SERIE, 0.30)
    assert len(filas) == 60
    por_t = {}
    for f in filas:
        por_t.setdefault(f["periodo_retorno_anios"], []).append(f)
    for fs in por_t.values():
        i = [f["intensidad_mm_h"] for f in sorted(fs, key=lambda f: f["duracion_min"])]
        assert i == sorted(i, reverse=True), "la intensidad debe bajar con la duracion"
    for d in (5, 60, 1440):
        i = [f["intensidad_mm_h"] for f in filas if f["duracion_min"] == d]
        assert i == sorted(i), "la intensidad debe subir con el periodo de retorno"
