# Start the local development PostgreSQL (conda-forge build, no admin needed).
# Usage (PowerShell):  .\scripts\start-db.ps1
# The log lives OUTSIDE the data directory: a log file inside it can be locked and stall crash recovery.

$bin  = "$env:USERPROFILE\recruit-pg\Library\bin"
$data = "$env:USERPROFILE\recruit-pgdata"
$log  = "$env:USERPROFILE\recruit-pg-server.log"

& "$bin\pg_isready.exe" -h localhost -p 5432 | Out-Null
if ($LASTEXITCODE -eq 0) { Write-Output "PostgreSQL is already running."; exit 0 }

Start-Process -FilePath "$bin\pg_ctl.exe" -WindowStyle Hidden -ArgumentList @(
    "-D", "`"$data`"", "-l", "`"$log`"", "-o", "`"-p 5432 -c listen_addresses=localhost`"", "start"
)

for ($i = 0; $i -lt 45; $i++) {
    & "$bin\pg_isready.exe" -h localhost -p 5432 | Out-Null
    if ($LASTEXITCODE -eq 0) { Write-Output "PostgreSQL is ready on localhost:5432."; exit 0 }
    Start-Sleep -Seconds 2
}
Write-Output "PostgreSQL did not become ready. See $log"
exit 1
