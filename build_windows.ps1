<#
.SYNOPSIS
    1-Click Clean Windows Packager for A.L.G.O.R.A 2.1.0
    Creates dist\ALGORA\ALGORA.exe, Output\ALGORA-2.1.0-Windows-Portable.zip,
    Output\ALGORA-2.1.0-Windows-Setup.exe (when Inno Setup is installed), and Output\SHA256SUMS.txt.
#>
param(
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

$py = if (Test-Path ".\venv2\Scripts\python.exe") { ".\venv2\Scripts\python.exe" } else { "python" }
Write-Host "[1/5] Using Python: $py"

$hasPyInstaller = (& $py -c "import importlib.util; print('1' if importlib.util.find_spec('PyInstaller') else '0')").Trim()
if ($hasPyInstaller -ne "1") {
    Write-Host "[2/5] Installing PyInstaller..."
    & $py -m pip install pyinstaller
    if ($LASTEXITCODE -ne 0) { throw "Failed to install PyInstaller" }
} else {
    Write-Host "[2/5] PyInstaller ready."
}

Write-Host "[3/5] Building standalone Windows bundle via algora.spec..."
& $py -m PyInstaller --noconfirm --clean algora.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed" }

$distDir = Join-Path $PSScriptRoot "dist\ALGORA"
if (-not (Test-Path (Join-Path $distDir "ALGORA.exe"))) {
    throw "Expected executable not found at $distDir\ALGORA.exe"
}

# Strict privacy audit on packaged output
$forbiddenRelPaths = @(
    ".env",
    "_internal\.env",
    "data\history.json",
    "data\long_term.json",
    "data\algora_knowledge.db",
    "data\command_diagnostics.jsonl",
    "data\auth.json",
    "data\rl_brain.db",
    "data\rl_policy.npz",
    "data\app_settings.json",
    "data\persona_profile.json",
    "data\notes.json",
    "updates",
    "data\updates",
    "_internal\data\history.json",
    "_internal\data\command_diagnostics.jsonl",
    "_internal\data\rl_brain.db",
    "_internal\data\rl_policy.npz",
    "_internal\data\app_settings.json",
    "_internal\data\notes.json",
    "_internal\data\algora_knowledge.db",
    "_internal\data\long_term.json",
    "_internal\data\persona_profile.json",
    "_internal\data\memory.json",
    "_internal\data\token_stats.json",
    "_internal\data\translation_cache.db",
    "_internal\data\plan_cache.db"
)
foreach ($rel in $forbiddenRelPaths) {
    $chk = Join-Path $distDir $rel
    if (Test-Path $chk) {
        throw "SECURITY BLOCK: Private file leaked into build output: $chk"
    }
}
Write-Host "[OK] Privacy audit passed (no .env or personal runtime data inside bundle)."

Write-Host "[4/5] Packaging Portable ZIP..."
$outDir = Join-Path $PSScriptRoot "Output"
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
Get-ChildItem -Path $outDir -File -ErrorAction SilentlyContinue | Where-Object {
    $_.Name -like "ALGORA-*-Windows-Portable.zip" -or $_.Name -like "ALGORA-*-Windows-Setup.exe"
} | Remove-Item -Force -ErrorAction SilentlyContinue
$zipPath = Join-Path $outDir "ALGORA-2.1.0-Windows-Portable.zip"
if (Test-Path $zipPath) { Remove-Item -Force $zipPath }
Compress-Archive -Path "$distDir\*" -DestinationPath $zipPath -CompressionLevel Optimal
Write-Host "[OK] Created $zipPath"

if (-not $SkipInstaller) {
    $iscc = $null
    $cmd = Get-Command iscc -ErrorAction SilentlyContinue
    if ($cmd) {
        $iscc = $cmd.Source
    } elseif (Test-Path "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") {
        $iscc = "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe"
    } elseif (Test-Path "C:\Program Files (x86)\Inno Setup 6\ISCC.exe") {
        $iscc = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
    } elseif (Test-Path "C:\Program Files\Inno Setup 6\ISCC.exe") {
        $iscc = "C:\Program Files\Inno Setup 6\ISCC.exe"
    }

    if ($iscc) {
        Write-Host "[5/5] Compiling 1-Click Windows Setup (.exe) via Inno Setup..."
        & $iscc ".\installer\algora_setup.iss"
        if ($LASTEXITCODE -ne 0) { throw "Inno Setup build failed" }
        Write-Host "[OK] Created Output\ALGORA-2.1.0-Windows-Setup.exe"
    } else {
        Write-Host "[INFO] Inno Setup 6 (ISCC.exe) not found locally -- skipped Setup.exe creation."
        Write-Host "       Install once with: winget install -e --id JRSoftware.InnoSetup"
    }
}

Write-Host "Generating Output\SHA256SUMS.txt..."
$hashLines = Get-ChildItem -Path $outDir -File | Where-Object { $_.Name -ne "SHA256SUMS.txt" } | Sort-Object Name | ForEach-Object {
    $h = (Get-FileHash -Path $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    "$h  $($_.Name)"
}
$hashLines | Set-Content -Path (Join-Path $outDir "SHA256SUMS.txt") -Encoding UTF8
Write-Host "[DONE] Windows release artifacts ready in Output\"
