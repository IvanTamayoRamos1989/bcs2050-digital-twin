# BCS 2050 · Gemelo digital La Paz (piloto de planeación)

Pipelines, framework y documentación del piloto. Los datos viven en GCP:
bucket `bcs2050-twin-lapaz-piloto` y dataset `bcs2050.twin_lapaz`, con las reglas del data lake (ver `docs/adr/0001`).

- `docs/piloto-lapaz/`: alcance, framework de planeación v0.1, órdenes de trabajo
- `docs/adr/`: decisiones técnicas
- `backend/pipeline/lapaz/ingesta/`: descarga e ingesta a bronze
- `backend/pipeline/lapaz/framework/`: criterios y pesos (provisionales hasta el framework de Foster)
