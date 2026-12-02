import sys, ee
project, bucket, prefix = sys.argv[1], sys.argv[2], sys.argv[3]
ee.Initialize(project=project)
region = ee.Geometry.Rectangle([-111.684, 23.113, -109.695, 25.115], proj="EPSG:4326", geodesic=False)
col = (ee.ImageCollection("GOOGLE/Research/open-buildings-temporal/v1")
       .filterDate("2023-01-01", "2024-01-01").filterBounds(region))
n = col.size().getInfo(); print(f"Imagenes 2023 sobre La Paz: {n}")
if n == 0: sys.exit("Sin cobertura 2023; no se exporta nada.")
img = col.mosaic().select("building_height").unmask(0).multiply(2).round().toUint8().rename("altura_m_x2")
task = ee.batch.Export.image.toCloudStorage(image=img, description="ob_temporal_2023_lapaz",
    bucket=bucket, fileNamePrefix=prefix, region=region, scale=4, crs="EPSG:6372",
    maxPixels=1e10, fileFormat="GeoTIFF", formatOptions={"cloudOptimized": True})
task.start(); print(f"Tarea: {task.id}  ->  gs://{bucket}/{prefix}*")
