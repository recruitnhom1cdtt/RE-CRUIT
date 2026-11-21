# Start the local development PostgreSQL (conda-forge build, no admin needed).
# Usage (PowerShell):  .\scripts\start-db.ps1
# The log lives OUTSIDE the data directory: a log file inside it can be locked and stall crash recovery.

$bin  = "$env:USERPROFILE\recruit-pg\Library\bin"
$data = "$env:USERPROFILE\recruit-pgdata"
$log  = "$env:USERPROFILE\recruit-pg-server.log"

& "$bin\pg_isready.exe" -h localhost -p 5432 | Out-Null
if ($LASTEXITCODE -eq 0) { Write-Output "PostgreSQL is already running."; exit 0 }

# Launch through WMI (Win32_Process.Create) instead of Start-Process: the server then does not belong
# to the calling terminal's process tree, so it keeps running when that terminal (or the tool that ran
# this script, e.g. an IDE terminal) closes. With Start-Process it was killed together with its parent.
$cmd = "`"$bin\pg_ctl.exe`" -D `"$data`" -l `"$log`" -o `"-p 5432 -c listen_addresses=localhost`" start"
# ShowWindow = 0 keeps its console hidden: closing that console window would kill the server.
$startup = New-CimInstance -ClassName Win32_ProcessStartup -ClientOnly -Property @{ ShowWindow = [uint16]0 }
$res = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine = "cmd.exe /c `"$cmd`""; ProcessStartupInformation = $startup
}
if ($res.ReturnValue -ne 0) {
    Start-Process -FilePath "$bin\pg_ctl.exe" -WindowStyle Hidden -ArgumentList @(
        "-D", "`"$data`"", "-l", "`"$log`"", "-o", "`"-p 5432 -c listen_addresses=localhost`"", "start"
    )
}

for ($i = 0; $i -lt 45; $i++) {
    & "$bin\pg_isready.exe" -h localhost -p 5432 | Out-Null
    if ($LASTEXITCODE -eq 0) { Write-Output "PostgreSQL is ready on localhost:5432."; exit 0 }
    Start-Sleep -Seconds 2
}
Write-Output "PostgreSQL did not become ready. See $log"
exit 1
