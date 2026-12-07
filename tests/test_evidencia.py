"""El contrato de evidencia usa el vocabulario de Ivan y es coherente."""
import re

from comun.evidencia import cargar

RX = re.compile(r"^(03|03-0\d\d)_[a-z0-9-]+_[a-z0-9-]+_[a-z0-9-]+_\d{4}(\d{2}(\d{2})?)?$")


def test_sin_errores_y_con_capas():
    filas, errores = cargar()
    assert not errores, errores
    assert len(filas) >= 25


def test_layer_ids_con_convencion():
    for f in cargar()[0]:
        assert RX.match(f["layer_id"]), f["layer_id"]


def test_resultados_del_motor_son_analisis_no_norma():
    for f in cargar()[0]:
        if "_planeacion_" in f["layer_id"] or f["layer_id"].split("_")[3] == "twin":
            assert f["papel_legal"] in ("ADVISORY_ANALYSIS", "INVENTORY"), f["layer_id"]
            assert f["estado_revision"] != "INSTITUTIONALLY_ISSUED", f["layer_id"]
