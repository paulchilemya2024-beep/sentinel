@echo off
setlocal
cd /d "%~dp0" || goto failed

echo Checking the Docker engine...
docker info --format "{{.ServerVersion}}" || goto failed

if not exist ".env" (
    powershell.exe -NoProfile -Command "$token = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N'); $password = [guid]::NewGuid().ToString('N'); @('SENTINEL_API_TOKEN=' + $token; 'NEO4J_PASSWORD=' + $password) | Set-Content -LiteralPath '.env' -Encoding ascii -ErrorAction Stop" || goto failed
)

echo Building Sentinel and the dashboard...
docker compose build pipeline dashboard || goto failed
echo Running the automated tests...
docker compose run --rm pipeline python -m pytest -q || goto failed
echo Running Spark ETL, training, and evaluation...
docker compose run --rm pipeline python -m sentinel.batch all || goto failed
echo Starting Neo4j and importing the authentication graph...
docker compose up -d --wait neo4j || goto failed
docker compose run --rm pipeline python -m sentinel.batch graph || goto failed
echo Starting the API and dashboard...
docker compose up -d api dashboard || goto failed
powershell.exe -NoProfile -Command "for ($attempt = 0; $attempt -lt 30; $attempt++) { try { $null = Invoke-RestMethod 'http://127.0.0.1:8000/health' -TimeoutSec 2 -ErrorAction Stop; exit 0 } catch { Start-Sleep -Seconds 2 } }; Write-Error 'The Sentinel API did not become ready.'; exit 1" || goto failed
docker compose exec -T api python scripts/smoke.py || goto failed
curl.exe --fail --silent --show-error --output NUL http://127.0.0.1:8080/ || goto failed
echo.
echo Sentinel is running at http://localhost:8080
echo Enter the SENTINEL_API_TOKEN value from .env locally in the dashboard.
echo The batch report is in runs\demo\report.json.
pause
exit /b 0

:failed
echo.
echo Sentinel stopped. The command above shows the first error.
pause
exit /b 1
