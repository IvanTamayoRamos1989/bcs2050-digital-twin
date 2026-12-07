# Paso 1 del plan de integracion del gemelo La Paz: integrar al piloto los datos que faltan.
# Uso (desde cualquier carpeta):
#   .\integrar_faltantes.ps1                 -> corre la secuencia completa (verificar, promover, ee_iniciar,
#                                               transporte, instrumentos, pendientes)
#   .\integrar_faltantes.ps1 -Accion verificar
#   .\integrar_faltantes.ps1 -Accion ee_estado      (repetir hasta que diga SUCCEEDED)
#   .\integrar_faltantes.ps1 -Accion ee_registrar   (cuando Earth Engine termine)
param(
  [ValidateSet("todo","verificar","promover","ee_iniciar","ee_estado","ee_registrar","transporte","instrumentos","pendientes")]
  [string]$Accion = "todo"
)
$ErrorActionPreference = "Stop"
if (-not $RepoDir) { $RepoDir = "C:\Projects\bcs2050-twin-lapaz\repo" }
if (-not $Trabajo) { $Trabajo = "C:\Projects\bcs2050-twin-lapaz\descargas\edificios" }
if (-not $Py)      { $Py = "$Trabajo\.venv\Scripts\python.exe" }
$Script = "$RepoDir\backend\pipeline\lapaz\ingesta\integrar_faltantes_lapaz.py"
foreach ($p in @($RepoDir, $Py, $Script)) { if (-not (Test-Path $p)) { throw "No encuentro: $p" } }

$Commit = (git -C $RepoDir rev-parse --short HEAD).Trim()
if (git -C $RepoDir status --porcelain -- backend/pipeline/lapaz/ingesta) {
  Write-Warning "Hay cambios sin commit en ingesta/: el linaje registrara el commit $Commit, que no los incluye."
}
$Run = "$Trabajo\corridas\integrar_$(Get-Date -Format yyyyMMdd_HHmm)"
New-Item -ItemType Directory -Force -Path $Run | Out-Null
$env:PYTHONIOENCODING = "utf-8"

function Correr([string]$a) {
  Write-Host "`n===== $a =====" -ForegroundColor Cyan
  & $Py $Script $a $Commit $Run
  if ($LASTEXITCODE -ne 0) { throw "Fallo la accion '$a' (codigo $LASTEXITCODE). Revisa $Run" }
}

if ($Accion -eq "todo") {
  Correr "verificar"
  $r = Read-Host "`nRevisa la verificacion. Continuar con la promocion e ingestas? (s/n)"
  if ($r -ne "s") { Write-Host "Detenido. Nada se escribio."; exit 0 }
  foreach ($a in "promover","ee_iniciar","transporte","instrumentos","pendientes") { Correr $a }
  Write-Host "`nListo. Earth Engine sigue trabajando: corre '-Accion ee_estado' y, cuando termine, '-Accion ee_registrar'." -ForegroundColor Green
} else {
  Correr $Accion
}
Write-Host "Bitacora: $Run"
