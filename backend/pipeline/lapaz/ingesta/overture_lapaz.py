import sys, json, datetime, duckdb
release, out, stats_out = sys.argv[1], sys.argv[2], sys.argv[3]
xmin, ymin, xmax, ymax = -111.684, 23.113, -109.695, 25.115
con = duckdb.connect()
for ext in ("httpfs", "spatial"):
    con.install_extension(ext); con.load_extension(ext)
con.execute("SET s3_region='us-west-2'")
src = f"s3://overturemaps-us-west-2/release/{release}/theme=buildings/type=building/*"
query = (f"SELECT * FROM read_parquet('{src}', hive_partitioning=1) "
         f"WHERE bbox.xmin >= {xmin} AND bbox.xmax <= {xmax} AND bbox.ymin >= {ymin} AND bbox.ymax <= {ymax}")
print("Descargando de Overture (5-20 min)...")
con.execute(f"COPY ({query}) TO '{out}' (FORMAT PARQUET, COMPRESSION ZSTD)")
total, h, nf = con.execute(f"SELECT count(*), count(height), count(num_floors) FROM read_parquet('{out}')").fetchone()
try:
    fuentes = {str(k): v for k, v in con.execute(
        f"SELECT s.dataset, count(*) FROM (SELECT unnest(sources) AS s FROM read_parquet('{out}')) GROUP BY 1 ORDER BY 2 DESC").fetchall()}
except Exception as e:
    fuentes = {"error": str(e)}
stats = {"release": release, "origen": src, "consulta": query, "bbox_wgs84": [xmin, ymin, xmax, ymax],
         "registros": total, "con_altura": h, "con_pisos": nf, "registros_por_fuente": fuentes,
         "licencia": "ODbL 1.0 (Overture buildings)",
         "descargado_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()}
json.dump(stats, open(stats_out, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
print(json.dumps({k: stats[k] for k in ("registros", "con_altura", "con_pisos", "registros_por_fuente")}, ensure_ascii=False, indent=2))
