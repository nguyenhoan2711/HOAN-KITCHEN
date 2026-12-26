@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo [LOI] Chua cai moi truong .venv.>>"%~dp0foodapi_errors.log"
  exit /b 1
)
"%~dp0.venv\Scripts\python.exe" "%~dp0manage.py" sync_foodapi_prices --limit 20 >>"%~dp0foodapi_sync.log" 2>&1
exit /b %ERRORLEVEL%
