from comun.descubrimiento import geojson_incrustado, urls_en

BASE = "https://tandeo.sapalapaz.gob.mx/"


def test_encuentra_fuentes_y_excluye_librerias():
    js = ('fetch("https://monitoreo.sapalapaz.gob.mx/monitor/zonas.php"); '
          '$.getJSON("/api/tandeo?col=1"); var a="data/colonias.geojson"; '
          'src="https://maps.googleapis.com/maps/api/js?key=X&callback=initMap"')
    u = urls_en(js, BASE)
    assert "https://monitoreo.sapalapaz.gob.mx/monitor/zonas.php" in u
    assert "https://tandeo.sapalapaz.gob.mx/api/tandeo?col=1" in u
    assert "https://tandeo.sapalapaz.gob.mx/data/colonias.geojson" in u
    assert not any("googleapis" in x for x in u)


def test_geojson_dentro_del_js():
    js = 'var c = {"type":"FeatureCollection","features":[{"type":"Feature","properties":{},"geometry":null}]};'
    g = geojson_incrustado(js)
    assert len(g) == 1 and len(g[0]["features"]) == 1
