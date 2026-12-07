@echo off
setlocal
set "SKILL_ROOT=%~dp0.."
if "%~1"=="" (
  echo Usage: %~nx0 "C:\path\to\new\kanban"
  exit /b 1
)
python "%~dp0bootstrap.py" --target "%~1"
if errorlevel 1 exit /b 1
python "%~dp0validate_deployment.py" --target "%~1"
