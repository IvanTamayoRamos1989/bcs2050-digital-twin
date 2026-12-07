"""Paquete 2.2 - Contrato de evidencia del piloto La Paz.

Lee framework/contrato_evidencia.yaml (mismo vocabulario que el gemelo de Ivan) y:
  1. crea, si no existe, la tabla bcs2050.twin_lapaz.gov_evidencia (solo se agregan filas; nunca se borran);
  2. revisa que TODA capa vigente del catalogo tenga clasificacion, y que el YAML no tenga capas inexistentes;
  3. agrega una fila por capa solo si su clasificacion cambio respecto a la ultima registrada;
  4. crea o actualiza la vista v_catalogo_evidencia (catalogo + ultima clasificacion), que es la que lee el visor.

Uso: python contrato_evidencia.py <verificar|aplicar> <commit_git>
"""
import sys
from pathlib import Path

from google.cloud import bigquery

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from comun.evidencia import CAMPOS, cargar  # noqa: E402

ACCION, COMMIT = sys.argv[1], sys.argv[2]
SCRIPT = "backend/pipeline/lapaz/gobierno/contrato_evidencia.py"
DS = "bcs2050.twin_lapaz"
bq = bigquery.Client(project="bcs2050")


def q(sql, params=()):
    return list(bq.query(sql, job_config=bigquery.QueryJobConfig(query_parameters=list(params))).result())


filas, errores = cargar()
if errores:
    sys.exit("ALTO, el YAML tiene errores:\n  " + "\n  ".join(errores))
yaml_ids = {f["layer_id"] for f in filas}
vigentes = {r.layer_id for r in q(f"SELECT DISTINCT layer_id FROM `{DS}.gov_layer_catalog` WHERE estado='vigente'")}
sin_contrato, sobran = sorted(vigentes - yaml_ids), sorted(yaml_ids - vigentes)
print(f"Capas vigentes: {len(vigentes)} | en el contrato: {len(yaml_ids)}")
if sin_contrato:
    print("  SIN clasificar (agregalas al YAML):", *sin_contrato, sep="\n    ")
if sobran:
    print("  En el YAML pero no vigentes en el catalogo:", *sobran, sep="\n    ")
for c in CAMPOS:
    cuenta = {}
    for f in filas:
        cuenta[f[c]] = cuenta.get(f[c], 0) + 1
    print(f"  {c}: " + ", ".join(f"{k} {v}" for k, v in sorted(cuenta.items())))
if ACCION == "verificar":
    sys.exit(1 if (sin_contrato or sobran) else 0)
if sin_contrato or sobran:
    sys.exit("ALTO: corrige el YAML antes de aplicar.")

q(f"""CREATE TABLE IF NOT EXISTS `{DS}.gov_evidencia` (
        layer_id STRING NOT NULL, version STRING NOT NULL, origen STRING NOT NULL, tipo_valor STRING NOT NULL,
        papel_legal STRING NOT NULL, estado_revision STRING NOT NULL, nota STRING, script STRING, commit_git STRING,
        asignado_en TIMESTAMP NOT NULL)
      OPTIONS (description = 'Contrato de evidencia del piloto (paquete 2.2). Solo se agregan filas; vale la mas reciente.')""")
P = bigquery.ScalarQueryParameter
for f in filas:
    q(f"""INSERT INTO `{DS}.gov_evidencia` (layer_id, version, origen, tipo_valor, papel_legal, estado_revision, nota,
              script, commit_git, asignado_en)
          WITH ult AS (SELECT * FROM `{DS}.gov_evidencia` WHERE layer_id = @l
                       QUALIFY ROW_NUMBER() OVER (PARTITION BY version ORDER BY asignado_en DESC) = 1)
          SELECT c.layer_id, c.version, @o, @t, @p, @e, @n, @s, @c, CURRENT_TIMESTAMP()
          FROM `{DS}.gov_layer_catalog` c LEFT JOIN ult u ON u.version = c.version
          WHERE c.layer_id = @l AND c.estado = 'vigente'
            AND (u.layer_id IS NULL OR NOT (u.origen = @o AND u.tipo_valor = @t AND u.papel_legal = @p
                 AND u.estado_revision = @e AND IFNULL(u.nota, '') = IFNULL(@n, '')))""",
          [P("l", "STRING", f["layer_id"]), P("o", "STRING", f["origen"]), P("t", "STRING", f["tipo_valor"]),
           P("p", "STRING", f["papel_legal"]), P("e", "STRING", f["estado_revision"]), P("n", "STRING", f["nota"]),
           P("s", "STRING", SCRIPT), P("c", "STRING", COMMIT)])
nuevas = q(f"SELECT COUNT(*) n FROM `{DS}.gov_evidencia` WHERE commit_git = @c AND asignado_en > "
           f"TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 1 HOUR)", [P("c", "STRING", COMMIT)])[0].n
q(f"""CREATE OR REPLACE VIEW `{DS}.v_catalogo_evidencia`
      OPTIONS (description = 'Catalogo vigente del piloto con su ultima clasificacion de evidencia (paquete 2.2)') AS
      SELECT c.layer_id, c.version, c.zona, c.clase, c.tema, c.subtema, c.fuente, c.autor_institucional, c.fecha_corte,
             c.n_features, c.tabla_bq, c.uri_silver, c.licencia, c.limitaciones,
             e.origen, e.tipo_valor, e.papel_legal, e.estado_revision, e.nota AS nota_evidencia, e.asignado_en,
             e.origen IS NULL AS sin_contrato
      FROM `{DS}.gov_layer_catalog` c
      LEFT JOIN (SELECT * FROM `{DS}.gov_evidencia`
                 QUALIFY ROW_NUMBER() OVER (PARTITION BY layer_id, version ORDER BY asignado_en DESC) = 1) e
        USING (layer_id, version)
      WHERE c.estado = 'vigente'""")
print(f"Listo: {nuevas} clasificaciones nuevas o cambiadas en esta corrida | vista {DS}.v_catalogo_evidencia")
