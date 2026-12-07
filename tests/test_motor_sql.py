"""El SQL del motor se genera igual siempre y respeta las reglas del lake (nunca sobrescribe)."""
import re

import motor_sql as m

PROHIBIDO = ("DROP ", "DELETE ", "TRUNCATE ", "OR REPLACE", "MERGE ")


def _cargar():
    return m.cargar()


def test_huella_determinista():
    assert _cargar()[2] == _cargar()[2]


def test_modo_prueba_es_solo_lectura():
    cfg, compat, h = _cargar()
    sql = m.construir(cfg, compat, h, modo="test", corridas=5).upper()
    assert "CREATE " not in sql and "INSERT " not in sql
    assert not any(p in sql for p in PROHIBIDO)


def test_modo_produccion_crea_tablas_sin_sobrescribir():
    cfg, compat, h = _cargar()
    salidas = m.construir_prod(cfg, compat, h, "20261203", "v01")
    assert set(salidas) == {"indicadores", "recomendacion", "contribuciones"}
    for tabla, sql in salidas.values():
        assert tabla.startswith("bcs2050.twin_lapaz.gold_")
        assert re.search(r"__v\d{2}$", tabla)
        s = sql.upper()
        assert s.count("CREATE TABLE") == 1
        assert not any(p in s for p in PROHIBIDO), tabla


def test_todos_los_tipos_entran_al_sql():
    cfg, compat, h = _cargar()
    sql = m.construir(cfg, compat, h, modo="test", corridas=5)
    for t in m.TIPOS:
        assert t in sql
