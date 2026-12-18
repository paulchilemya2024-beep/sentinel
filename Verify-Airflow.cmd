@echo off
setlocal
cd /d "%~dp0" || goto failed
if not exist "compose.yaml" (
    echo Put this file beside compose.yaml in your extracted Sentinel folder.
    goto failed
)
if not exist ".env" (
    echo Run Run-Sentinel.cmd first to create this project's local credentials.
    goto failed
)
docker info --format "{{.ServerVersion}}" || goto failed
docker compose build pipeline || goto failed
docker compose --profile orchestration build airflow || goto failed
docker compose up -d --wait neo4j || goto failed
docker compose --profile orchestration run --rm --no-deps airflow /opt/airflow-venv/bin/airflow db migrate || goto failed
for /f %%D in ('powershell.exe -NoProfile -Command "[datetime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ss+00:00')"') do set "SENTINEL_DAG_DATE=%%D"
if not defined SENTINEL_DAG_DATE goto failed
docker compose --profile orchestration run --rm --no-deps airflow /opt/airflow-venv/bin/airflow dags test sentinel_security_analytics "%SENTINEL_DAG_DATE%" || goto failed
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; $batch='scheduled-' + ([datetimeoffset]::Parse($env:SENTINEL_DAG_DATE)).UtcDateTime.ToString('yyyyMMddTHHmmss'); $published=(Get-Content 'runs/latest.json' -Raw | ConvertFrom-Json).batch; if ($published -ne $batch) { throw 'The new DAG batch was not published.' }; $folder=Join-Path 'runs' $batch; foreach ($step in @('ingest','transform','train','evaluate','graph')) { if (-not (Test-Path (Join-Path $folder ($step + '.done.json')))) { throw ('Missing stage: ' + $step) } }; $report=Join-Path $folder 'report.json'; Copy-Item -LiteralPath $report -Destination 'Airflow-Verification.json' -Force; Write-Host ('Published Airflow batch: ' + $batch)" || goto failed
docker compose up -d --force-recreate api || goto failed
docker compose restart dashboard || goto failed
powershell.exe -NoProfile -Command "for ($attempt = 0; $attempt -lt 30; $attempt++) { try { $null = Invoke-RestMethod 'http://127.0.0.1:8000/health' -TimeoutSec 2 -ErrorAction Stop; exit 0 } catch { Start-Sleep -Seconds 2 } }; Write-Error 'The Sentinel API did not become ready.'; exit 1" || goto failed
docker compose exec -T api python scripts/smoke.py || goto failed
echo.
echo Airflow and API smoke verification passed.
echo Share Airflow-Verification.json to review the new batch.
pause
exit /b 0

:failed
echo.
echo Verification stopped. Copy the first error above.
pause
exit /b 1

