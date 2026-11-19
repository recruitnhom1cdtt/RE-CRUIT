# One-time setup of RE:CRUIT on a fresh Windows 10/11 machine (no admin rights needed).
# Safe to run again: every step checks what already exists and skips it.
#
#   powershell -ExecutionPolicy Bypass -File scripts\setup-windows.ps1
#
# What it does:
#   1. Installs Git, Python 3.11, Node.js LTS, Miniforge (conda) with winget, user scope.
#   2. Creates PostgreSQL 16 + pgvector from conda-forge in %USERPROFILE%\recruit-pg
#      (data in %USERPROFILE%\recruit-pgdata, role "recruit" with a random password).
#   3. Creates backend\.env from backend\.env.example with that password (Gemini key left empty).
#   4. Creates the Python venv, installs backend packages, runs database migrations.
#   5. Installs frontend packages.
# It never asks for or stores a Gemini API key: the user pastes it into backend\.env.

param(
    [int]$Port = 5432,
    [string]$PgHome = "$env:USERPROFILE\recruit-pg",
    [string]$PgData = "$env:USERPROFILE\recruit-pgdata",
    [switch]$SkipTools,      # skip winget installs (step 1)
    [switch]$SkipApp         # only set up the database (steps 1-2)
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
function Say($msg) { Write-Host "`n=== $msg" -ForegroundColor Cyan }
function RefreshPath {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
}
function Have($cmd) { [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }

# ---------------------------------------------------------------- 1. tools
if (-not $SkipTools) {
    Say "1/5 Cai Git, Python 3.11, Node.js, Miniforge (winget)"
    if (-not (Have winget)) { throw "Khong tim thay winget. Cap nhat 'App Installer' trong Microsoft Store roi chay lai." }
    $pkgs = @(
        @{ id = "Git.Git";              test = { Have git } },
        @{ id = "Python.Python.3.11";   test = { (Have python) -and ((python --version 2>&1) -match "3\.11") } },
        @{ id = "OpenJS.NodeJS.LTS";    test = { Have node } },
        @{ id = "CondaForge.Miniforge3"; test = { (Have conda) -or (Test-Path "$env:USERPROFILE\miniforge3\Scripts\conda.exe") -or (Test-Path "$env:LOCALAPPDATA\miniforge3\Scripts\conda.exe") } }
    )
    foreach ($p in $pkgs) {
        if (& $p.test) { Write-Host "  - $($p.id): da co, bo qua"; continue }
        Write-Host "  - Dang cai $($p.id) ..."
        winget install --id $p.id -e --scope user --silent --accept-source-agreements --accept-package-agreements | Out-Host
        RefreshPath
    }
}
RefreshPath

# ---------------------------------------------------------------- 2. PostgreSQL + pgvector
Say "2/5 PostgreSQL 16 + pgvector"
$bin = "$PgHome\Library\bin"
if (-not (Test-Path "$bin\pg_ctl.exe")) {
    $conda = @("conda", "$env:USERPROFILE\miniforge3\Scripts\conda.exe", "$env:LOCALAPPDATA\miniforge3\Scripts\conda.exe",
               "$env:USERPROFILE\AppData\Local\miniforge3\Scripts\conda.exe") |
             Where-Object { ($_ -eq "conda" -and (Have conda)) -or ($_ -ne "conda" -and (Test-Path $_)) } | Select-Object -First 1
    if (-not $conda) { throw "Khong tim thay conda (Miniforge). Chay lai script, hoac cai Miniforge3." }
    Write-Host "  - Tao moi truong conda tai $PgHome (tai khoang 150 MB) ..."
    & $conda create -y -p $PgHome -c conda-forge postgresql=16 pgvector | Out-Host
} else { Write-Host "  - PostgreSQL da co tai $PgHome, bo qua" }

$envFile = Join-Path $Root "backend\.env"
$password = $null
if (Test-Path $envFile) {
    $m = Select-String -Path $envFile -Pattern "^DATABASE_URL=postgresql\+psycopg://recruit:([^@]+)@" | Select-Object -First 1
    if ($m) { $password = $m.Matches[0].Groups[1].Value }
}
if (-not (Test-Path "$PgData\PG_VERSION")) {
    if (-not $password -or $password -eq "<password>") {
        $password = -join ((48..57) + (65..90) + (97..122) | Get-Random -Count 24 | ForEach-Object { [char]$_ })
    }
    $pw = [IO.Path]::GetTempFileName()
    Set-Content -Path $pw -Value $password -NoNewline -Encoding ascii
    Write-Host "  - Khoi tao du lieu tai $PgData ..."
    $p = Start-Process -FilePath "$bin\initdb.exe" -NoNewWindow -Wait -PassThru -ArgumentList @(
        "-D", "`"$PgData`"", "-U", "recruit", "--pwfile=`"$pw`"", "-A", "scram-sha-256", "-E", "UTF8", "--locale=C")
    Remove-Item $pw
    if ($p.ExitCode -ne 0) { throw "initdb loi (ma $($p.ExitCode))." }
} else { Write-Host "  - Thu muc du lieu da co, bo qua initdb" }
if (-not $password) { throw "Thu muc du lieu da co nhung backend\.env khong co mat khau. Kiem tra backend\.env." }

# start (log outside the data dir; never pipe pg_ctl output)
$log = if ($Port -eq 5432) { "$env:USERPROFILE\recruit-pg-server.log" } else { "$env:USERPROFILE\recruit-pg-server-$Port.log" }
& "$bin\pg_isready.exe" -h localhost -p $Port | Out-Null
if ($LASTEXITCODE -ne 0) {
    Start-Process -FilePath "$bin\pg_ctl.exe" -WindowStyle Hidden -ArgumentList @(
        "-D", "`"$PgData`"", "-l", "`"$log`"", "-o", "`"-p $Port -c listen_addresses=localhost`"", "start")
    for ($i = 0; $i -lt 45; $i++) {
        Start-Sleep -Seconds 2
        & "$bin\pg_isready.exe" -h localhost -p $Port | Out-Null
        if ($LASTEXITCODE -eq 0) { break }
    }
    if ($LASTEXITCODE -ne 0) { throw "PostgreSQL khong khoi dong duoc. Xem $log" }
}
$env:PGPASSWORD = $password
$env:PGOPTIONS = "-c client_min_messages=warning"
foreach ($db in @("recruit", "recruit_test")) {
    $exists = & "$bin\psql.exe" -h localhost -p $Port -U recruit -d postgres -tAc "SELECT 1 FROM pg_database WHERE datname='$db'"
    if ($exists -ne "1") { & "$bin\createdb.exe" -h localhost -p $Port -U recruit $db; Write-Host "  - Tao database $db" }
    & "$bin\psql.exe" -h localhost -p $Port -U recruit -d $db -qc "CREATE EXTENSION IF NOT EXISTS vector" | Out-Null
}
Remove-Item Env:\PGPASSWORD, Env:\PGOPTIONS
Write-Host "  - PostgreSQL dang chay tren localhost:$Port"
if ($SkipApp) { exit 0 }

# ---------------------------------------------------------------- 3. backend\.env
Say "3/5 File cau hinh backend\.env"
if (-not (Test-Path $envFile)) {
    $text = Get-Content (Join-Path $Root "backend\.env.example") -Raw -Encoding utf8
    $text = $text.Replace("<password>", $password).Replace("localhost:5432", "localhost:$Port")
    $text = $text -replace "(?m)^GEMINI_MODEL=\s*$", "GEMINI_MODEL=gemini-3.5-flash-lite"
    $text = $text -replace "(?m)^GEMINI_EMBEDDING_MODEL=\s*$", "GEMINI_EMBEDDING_MODEL=gemini-embedding-001"
    [IO.File]::WriteAllText($envFile, $text, (New-Object Text.UTF8Encoding($false)))
    Write-Host "  - Da tao backend\.env (con thieu GEMINI_API_KEY: dan khoa vao file nay)"
} else { Write-Host "  - backend\.env da co, giu nguyen" }

# ---------------------------------------------------------------- 4. backend
Say "4/5 Backend Python (venv + thu vien + migration)"
$py = Join-Path $Root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    $launcher = if (Have py) { @("py", "-3.11") } else { @("python") }
    & $launcher[0] $launcher[1..9] -m venv (Join-Path $Root "backend\.venv")
}
& $py -m pip install --upgrade pip -q
& $py -m pip install -r (Join-Path $Root "backend\requirements.txt") -q
if ($LASTEXITCODE -ne 0) { throw "Cai thu vien Python loi." }
Push-Location (Join-Path $Root "backend")
& $py -m alembic upgrade head
$code = $LASTEXITCODE
Pop-Location
if ($code -ne 0) { throw "Migration loi." }

# ---------------------------------------------------------------- 5. frontend
Say "5/5 Frontend (npm install)"
Push-Location (Join-Path $Root "frontend")
npm.cmd install --no-audit --no-fund
$code = $LASTEXITCODE
Pop-Location
if ($code -ne 0) { throw "npm install loi." }

Say "XONG. Viec con lai: dan GEMINI_API_KEY vao backend\.env, roi chay backend va frontend (xem CLAUDE.md)."
