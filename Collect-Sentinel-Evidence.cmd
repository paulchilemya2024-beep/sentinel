@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if not exist compose.yaml (
    echo Move this file beside compose.yaml in your extracted Sentinel folder.
    pause
    exit /b 1
)
if not exist Airflow-Verification.json (
    echo Airflow-Verification.json is missing. Run Verify-Airflow.cmd first.
    pause
    exit /b 1
)
for /f %%D in ('powershell.exe -NoProfile -Command "[datetime]::UtcNow.ToString('yyyyMMddTHHmmssZ')"') do set "EVIDENCE=sentinel-evidence-%%D"
if not defined EVIDENCE exit /b 1
mkdir "%EVIDENCE%" || exit /b 1
docker info --format "{{.ServerVersion}}" > "%EVIDENCE%\docker-version.txt" 2>&1
set "engine_status=%ERRORLEVEL%"
docker compose ps -a > "%EVIDENCE%\container-status.txt" 2>&1
set "container_status=%ERRORLEVEL%"
echo Running the test suite. This can take a few minutes...
docker compose run --rm pipeline python -m pytest -q > "%EVIDENCE%\pytest.txt" 2>&1
set "test_status=%ERRORLEVEL%"
docker compose exec -T api python scripts/smoke.py > "%EVIDENCE%\api-smoke.txt" 2>&1
set "smoke_status=%ERRORLEVEL%"
copy /y Airflow-Verification.json "%EVIDENCE%\Airflow-Verification.json" > nul || exit /b 1
(
    echo Docker engine exit code: %engine_status%
    echo Container status exit code: %container_status%
    echo Pytest exit code: %test_status%
    echo API smoke exit code: %smoke_status%
)> "%EVIDENCE%\check-results.txt"
powershell.exe -NoProfile -Command "$ErrorActionPreference='Stop'; Compress-Archive -LiteralPath $env:EVIDENCE -DestinationPath ($env:EVIDENCE + '.zip')" || exit /b 1
echo.
type "%EVIDENCE%\check-results.txt"
echo Created %EVIDENCE%.zip. Review the files before sharing.
pause

