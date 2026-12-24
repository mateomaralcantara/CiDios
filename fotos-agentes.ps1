# Crea con IA una foto para cada agente de ChatDe. Tiene coste (Gemini): muestra el precio y pregunta antes de gastar.
# Uso:  powershell -ExecutionPolicy Bypass -File .\fotos-agentes.ps1 -Prueba          (tres fotos, para ver el estilo)
#       powershell -ExecutionPolicy Bypass -File .\fotos-agentes.ps1                  (las que falten)
#       powershell -ExecutionPolicy Bypass -File .\fotos-agentes.ps1 -Rehacer EMA-015 (repetir una)
param([switch]$Prueba, [string]$Rehacer)
$ErrorActionPreference = "Stop"
$api = Join-Path (Join-Path $PSScriptRoot "apps") "api"
$py = Join-Path $api ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) { $py = Join-Path $api ".venv/bin/python" }
if (-not (Test-Path $py)) { Write-Host "Falta el entorno de Python. Ejecuta antes probar-local.ps1" -ForegroundColor Red; exit 1 }
$opts = @()
if ($Prueba) { $opts += "--prueba" }
if ($Rehacer) { $opts += "--rehacer"; $opts += ($Rehacer -split "[, ]+") }
$env:PYTHONUTF8 = "1"
Push-Location $api
try {
  & $py -m pip install --quiet --disable-pip-version-check "pillow>=11"
  if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
  & $py -m cdd.portraits @opts
  $code = $LASTEXITCODE
} finally { Pop-Location }
exit $code
