<#
.SYNOPSIS
  Toro Seduto installer for Windows.
.EXAMPLE
  .\install.bat                     # core + MetaTrader 5
  .\install.bat -WithKG             # + PDF conversion and embeddings (large download)
  .\install.bat -WithOllama         # + Ollama and the local models from config/routing.yaml
  .\install.bat -WithKG -WithOllama -Dev
#>
param(
  [switch]$WithKG,
  [switch]$WithOllama,
  [switch]$Dev
)
$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

function Step($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }
function Fail($msg) { Write-Host "ERROR: $msg" -ForegroundColor Red; exit 1 }

# 1. Python >= 3.11
Step "Looking for Python 3.11+"
$py = $null
foreach ($cand in @("py -3.13", "py -3.12", "py -3.11", "python")) {
  $exe, $arg = $cand.Split(" ", 2)
  if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
  try { $ver = & $exe $arg -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null } catch { continue }
  if ($ver -and [version]$ver -ge [version]"3.11") { $py = $cand; break }
}
if (-not $py) { Fail "Python 3.11+ not found. Install it from https://www.python.org (64-bit, 'Add to PATH')." }
Write-Host "    using: $py ($ver)"

# 2. Virtual environment
if (-not (Test-Path ".venv\Scripts\python.exe")) {
  Step "Creating virtual environment .venv"
  $exe, $arg = $py.Split(" ", 2)
  if ($arg) { & $exe $arg -m venv .venv } else { & $exe -m venv .venv }
  if ($LASTEXITCODE -ne 0) { Fail "venv creation failed" }
}
$vpy = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

# 3. Packages
$extras = @("mt5")
if ($WithKG) { $extras += "kg" }
if ($Dev) { $extras += "dev" }
$spec = ".[" + ($extras -join ",") + "]"
Step "Installing Toro Seduto $spec"
& $vpy -m pip install --upgrade pip --quiet
& $vpy -m pip install -e $spec --quiet
if ($LASTEXITCODE -ne 0) { Fail "pip install failed" }

# 4. .env
if (-not (Test-Path ".env")) {
  Copy-Item ".env.example" ".env"
  Write-Host "    created .env from .env.example (fill in your MT5 demo login)"
}

# 5. Knowledge graph database
Step "Creating the knowledge graph database"
& $vpy -m toro kg init
if ($LASTEXITCODE -ne 0) { Fail "toro kg init failed" }

# 6. Ollama (optional)
if ($WithOllama) {
  if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Step "Installing Ollama with winget"
    winget install --id Ollama.Ollama -e --accept-source-agreements --accept-package-agreements
    $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")
  }
  Step "Pulling local models (config/routing.yaml)"
  & $vpy -m toro models pull
}

# 7. Health check
Step "Health check"
& $vpy -m toro doctor
Write-Host ""
Write-Host "Done. Activate the environment with:  .venv\Scripts\activate" -ForegroundColor Green
Write-Host "Then try:  toro --help   |   toro doctor --mt5   |   toro mt5 check"
