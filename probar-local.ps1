# Prueba CIENCIA Y DIOS en tu PC con una base propia, sin tocar la base publica. No necesita Docker.
# Uso:  powershell -ExecutionPolicy Bypass -File .\probar-local.ps1
#       (anade -Reiniciar para rehacer la base local; las investigaciones guardadas se recuperan)
param([switch]$Reiniciar, [switch]$SinNavegador)
$ErrorActionPreference = "Stop"
$api = Join-Path (Join-Path $PSScriptRoot "apps") "api"
$py = Join-Path $api ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = Join-Path $api ".venv/bin/python" }
if (-not (Test-Path $py)) {
  Write-Host "Falta el entorno de Python. Crealo con: cd $api ; python -m venv .venv ; .\.venv\Scripts\pip install -e '.[dev]'" -ForegroundColor Red
  exit 1
}
$opts = @()
if ($Reiniciar) { $opts += "--reiniciar" }
if ($SinNavegador) { $opts += "--sin-navegador" }
$env:PYTHONUTF8 = "1"
Push-Location $api
try {
  & $py -m pip install --quiet --disable-pip-version-check "pixeltable-pgserver==0.7.2" "pypdf>=5"
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
  & $py -m cdd.probar_local @opts
  $code = $LASTEXITCODE
} finally { Pop-Location }
exit $code
