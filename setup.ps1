# One-time setup on Windows: .\setup.ps1
# Creates .venv, installs dependencies, creates .env, runs the tests.
Set-Location $PSScriptRoot

# Find Python 3.11+ ("py -3" is the Windows launcher; the "python" Store alias is skipped if it is a stub).
$py = $null
foreach ($cand in @(@("py", "-3"), @("python3"), @("python"))) {
    if (-not (Get-Command $cand[0] -ErrorAction SilentlyContinue)) { continue }
    $args_ = @($cand | Select-Object -Skip 1) + @("-c", "import sys; print(sys.executable if sys.version_info >= (3, 11) else '')")
    try { $exePath = (& $cand[0] @args_ 2>$null | Select-Object -Last 1) } catch { $exePath = $null }
    if ($exePath -and (Test-Path $exePath)) { $py = $exePath; break }
}
if (-not $py) { throw "Python 3.11+ not found. Install it from https://www.python.org/downloads/ and re-run." }
Write-Host "Using $py"

$ErrorActionPreference = "Stop"
if (-not (Test-Path .venv)) { & $py -m venv .venv }
.\.venv\Scripts\python.exe -m pip install --quiet --disable-pip-version-check -r requirements-dev.txt

if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    Write-Host "Created .env. Add your GEMINI_API_KEY to it (or set MODEL_PROVIDER=ollama)." -ForegroundColor Yellow
}
New-Item -ItemType Directory -Force briefs, output | Out-Null

.\.venv\Scripts\python.exe -m pytest -q
Write-Host "`nReady. Dashboard:  .\.venv\Scripts\streamlit run app.py" -ForegroundColor Green
Write-Host "CLI:        .\.venv\Scripts\python -m src.cli --brief briefs\customer.docx --customer `"Name`"" -ForegroundColor Green
