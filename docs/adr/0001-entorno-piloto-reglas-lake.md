# ADR-0001 · Entorno del piloto separado del data lake, con sus mismas reglas

**Fecha:** 2026-12-01 · **Estado:** aceptada (Yair; pendiente visto bueno de Iván)

## Decisión
El piloto escribe solo en `gs://bcs2050-twin-lapaz-piloto` y `bcs2050.twin_lapaz`. El lake es de solo lectura.

## Reglas (idénticas al lake)
- **Bronze inmutable:** `bronze/origen=<F##>/entrega=<YYYY-MM-DD>/sha256=<hash>/<nombre_original>`. Las descargas web usan `F10` / `web_descarga`.
- **Silver y gold:** `<zona>/<clase>/<tema>/<subtema>/<geografia>/<layer_id>/<vNN>/<layer_id>_<vNN>.<ext>`.
- **Gobierno:** `twin_lapaz.gov_{bronze_indice,ocurrencias,linaje,layer_catalog,rechazos}`, con el mismo esquema que `gov_control`.
- **Deduplicación:** por sha256 contra el lake y contra el piloto.

## Promoción al lake
Copiar a la misma ruta relativa en `bcs2050-lake-*` e insertar las mismas filas de gobierno en `gov_control`. Solo con el visto bueno de Iván.
