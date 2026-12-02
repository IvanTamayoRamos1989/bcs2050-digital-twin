# Piloto La Paz: gemelo digital para planeación

**Pregunta:** ¿qué conviene desarrollar en cada predio de La Paz y por qué?
**Duración:** 16 semanas. **Framework:** provisional (PDU + criterio técnico), reemplazable por el de Foster + Partners.

## Dónde vive cada cosa
- **Datos:** bucket `bcs2050-twin-lapaz-piloto` y dataset `bcs2050.twin_lapaz`, con las mismas reglas del data lake (ver ADR-0001).
- **Lectura del lake:** solo lectura de gold (`gold_geo`).
- **Código:** `backend/pipeline/lapaz/`.

## Estado al 2026-12-01
- Gold del lake: zonificación La Paz (66,449 polígonos) y predios (190,985).
- Bronze del piloto: edificios Overture 2026-11-18.0 (288,450).
- En curso: alturas de Google Open Buildings 2.5D 2023 (Earth Engine).

## Documentos
- `framework_planeacion_v0.1.md`: filtros, criterios y pesos del motor.
- `orden_edificios_v2.md`: paso de edificios a silver y gold.
