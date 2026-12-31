@echo off
setlocal
set "ROOT=%~dp0.."
set "PY=%ROOT%\.venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
"%PY%" -m scifig_workflow.maintenance %*
exit /b %ERRORLEVEL%
