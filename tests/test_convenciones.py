"""Los layer_id siguen la convencion del lake: <geo>_<tema>_<subtema>_<fuente>_<fecha>."""
import ast
import re

import motor_sql as m
from conftest import LAPAZ

RX = re.compile(r"^(03|03-0\d\d|mx)_[a-z0-9-]+_[a-z0-9-]+_[a-z0-9-]+_\d{4}(\d{2}(\d{2})?)?$")


def _layer_ids_en_promociones():
    arbol = ast.parse((LAPAZ / "ingesta/integrar_faltantes_lapaz.py").read_text(encoding="utf-8"))
    for n in ast.walk(arbol):
        if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "PROMOCIONES":
            for t in n.value.elts:
                for e in t.elts[:2]:
                    if isinstance(e, ast.Constant) and e.value:
                        yield e.value


def test_capas_del_motor():
    for capas in m.CAPAS.values():
        for lid in capas:
            assert RX.match(lid), lid


def test_capas_promovidas():
    ids = list(_layer_ids_en_promociones())
    assert len(ids) >= 13
    for lid in ids:
        assert RX.match(lid), lid
