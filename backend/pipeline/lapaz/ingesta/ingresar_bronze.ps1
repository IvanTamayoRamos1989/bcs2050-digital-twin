# Ingesta a bronze del piloto con las reglas del lake (dedup por sha256 + gov_bronze_indice + gov_ocurrencias)
# Uso: . .\ingresar_bronze.ps1 ; Ingresar-Bronze -Archivo <ruta> -Origen F10 -TipoUbicacion web_descarga -Ubicacion <url>
$Proyecto = "bcs2050"; $Bucket = "bcs2050-twin-lapaz-piloto"
function Ingresar-Bronze {
  param([Parameter(Mandatory)][string]$Archivo, [Parameter(Mandatory)][string]$Origen,
        [Parameter(Mandatory)][string]$TipoUbicacion, [Parameter(Mandatory)][string]$Ubicacion,
        [string]$Entrega = (Get-Date -Format "yyyy-MM-dd"))
  $f = Get-Item $Archivo
  $sha = (Get-FileHash $f.FullName -Algorithm SHA256).Hash.ToLower()
  $ext = $f.Extension.TrimStart('.').ToLower()
  $existe = (bq --quiet --project_id=$Proyecto query --nouse_legacy_sql --format=csv "SELECT COUNT(*) FROM (SELECT sha256 FROM bcs2050.gov_control.bronze_indice WHERE sha256='$sha' UNION ALL SELECT sha256 FROM bcs2050.twin_lapaz.gov_bronze_indice WHERE sha256='$sha')" | Select-Object -Last 1).Trim()
  if ($existe -eq "0") {
    $uri = "gs://$Bucket/bronze/origen=$Origen/entrega=$Entrega/sha256=$sha/$($f.Name)"
    gcloud storage cp $f.FullName $uri | Out-Null
    $meta = (gcloud storage objects describe $uri --format="value(md5_hash,crc32c_hash)") -split "\s+"
    bq --quiet --project_id=$Proyecto query --nouse_legacy_sql "INSERT INTO bcs2050.twin_lapaz.gov_bronze_indice (sha256, uri_bronze, bytes, extension, origen_primero, entrega_primera, md5_gcs, crc32c_gcs, ingestado_en) VALUES ('$sha', '$uri', $($f.Length), '$ext', '$Origen', DATE '$Entrega', '$($meta[0])', '$($meta[1])', CURRENT_TIMESTAMP())" | Out-Null
  }
  bq --quiet --project_id=$Proyecto query --nouse_legacy_sql "INSERT INTO bcs2050.twin_lapaz.gov_ocurrencias (sha256, origen, ubicacion, tipo_ubicacion, ruta_interna_zip, nombre_original, bytes, entrega, registrado_en) VALUES ('$sha', '$Origen', '$Ubicacion', '$TipoUbicacion', NULL, '$($f.Name)', $($f.Length), DATE '$Entrega', CURRENT_TIMESTAMP())" | Out-Null
  return $sha
}
