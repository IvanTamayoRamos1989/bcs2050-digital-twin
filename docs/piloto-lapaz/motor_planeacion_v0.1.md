# Motor de planeación v0.1 · cómo correrlo

**Código:** `backend/pipeline/lapaz/planeacion/` · **Configuración:** `backend/pipeline/lapaz/framework/`

## Qué hace
Para cada celda H3 r9 de la malla v03 decide qué conviene desarrollar (vivienda, comercio y servicios, turismo, equipamiento o conservación) con los filtros F1–F4, los criterios C1–C7 y los pesos de `planeacion_lapaz_v0.1.yaml`. Publica tres capas gold en el piloto, cada una con catálogo y linaje:

| layer_id | contenido |
|---|---|
| `03-003_planeacion_indicadores-h3r9_twin_<fecha>` | indicadores crudos y filtros por celda |
| `03-003_planeacion_recomendacion-h3r9_twin_<fecha>` | recomendación, motivo, puntajes por tipo, margen, completitud, robustez (p05–p95), top 3 criterios; con geometría |
| `03-003_planeacion_contribuciones-h3r9_twin_<fecha>` | aporte de cada criterio y sus `layer_id` de origen |

## Correr (PowerShell)
```powershell
cd $RepoDir
git pull
$Commit = git rev-parse --short HEAD
$Run = "$Trabajo\corridas\motor_v01_$(Get-Date -Format yyyyMMdd_HHmm)"
& $Py backend\pipeline\lapaz\planeacion\motor_planeacion_v01.py $Commit $Run 20261203 v01
```
Prueba sin escribir nada: `& $Py backend\pipeline\lapaz\planeacion\motor_sql.py test 200` genera una consulta de solo lectura con el resumen.

## Decisiones de esta versión
- **Unidad:** celda H3 r9, no predio. El paso a predio queda para v0.2.
- **Normalización:** percentil entre las celdas candidatas (desarrollables que pasan F2–F4). Por eso el umbral de 0.40 es relativo, no absoluto.
- **F1:** `compatibilidad_zona_tipo.csv` es un borrador hecho a partir de los nombres de uso. Hay que validarlo contra el texto de cada PDU. Interés Paisajístico se trata como turismo hasta que Iván decida.
- **F2:** zona núcleo de ANP y UGA con sufijo `_PT`. **F3:** manglar, humedal y Ramsar. En los tres casos se usa el centroide de la celda.
- **C2 agua:** tandeo solo existe dentro de la red urbana; fuera de ella se usa la distancia a tanques INEGI.
- **C3 accesibilidad:** distancias euclidianas, todavía sin red peatonal.
- **C6 riesgo:** parcial (costa y cauces); faltan cota y escurrimiento.
- **Monte Carlo:** 1,000 corridas con pesos Dirichlet(50·w) y semilla fija. La robustez queda vacía si solo hay un tipo compatible.
- **Lectura del lake:** lee capas `silver_geo` en solo lectura. Es una excepción a la nota del README del piloto (que dice solo `gold_geo`), porque las capas de C2–C7 solo existen en silver.

## Prueba en solo lectura (2026-12-03, 200 corridas)
26,835 celdas zonificadas: conservación por norma 18,779; conservación por umbral 2,846; agropecuario 1,626; vivienda 1,080; turismo 1,072; vialidad 405; F3 385; equipamiento 279; comercio 191; F2 108; consolidado 64. Robustez promedio entre 0.88 y 0.98 según el tipo. La suma de aportes reproduce el puntaje (error 0).
