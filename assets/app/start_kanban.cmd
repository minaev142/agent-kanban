@echo off
setlocal
cd /d "%~dp0"
set "BOARD_URL=http://127.0.0.1:8766"
set "KIMI_URL=http://127.0.0.1:58627"
set "ATTEMPT=0"

if not exist "kanban_server.py" (
  echo kanban_server.py was not next to this launcher.
  pause
  exit /b 1
)
if not exist "kanban_tray.ps1" (
  echo kanban_tray.ps1 was not next to this launcher.
  pause
  exit /b 1
)
if not exist "kanban_tray.vbs" (
  echo kanban_tray.vbs was not next to this launcher.
  pause
  exit /b 1
)

powershell -NoProfile -Command "try { $response = Invoke-WebRequest -UseBasicParsing -Uri '%BOARD_URL%/api/notifications' -TimeoutSec 2; if ($response.StatusCode -eq 200) { exit 0 } } catch {}; exit 1" >nul 2>&1
if %errorlevel%==0 goto check_kimi

where python >nul 2>&1
if errorlevel 1 (
  echo Python was not found in PATH. Install Python and try again.
  pause
  exit /b 1
)

:check_kimi
powershell -NoProfile -Command "try { $response = Invoke-WebRequest -UseBasicParsing -Uri '%KIMI_URL%/api/v1/healthz' -TimeoutSec 2; if ($response.StatusCode -eq 200) { exit 0 } } catch {}; exit 1" >nul 2>&1
if %errorlevel%==0 goto launch_tray

where kimi >nul 2>&1
if errorlevel 1 (
  echo Kimi Code CLI was not found in PATH. Install @moonshot-ai/kimi-code and try again.
  pause
  exit /b 1
)

:launch_tray
start "" wscript.exe //nologo "%~dp0kanban_tray.vbs"

:wait_for_services
powershell -NoProfile -Command "try { $response = Invoke-WebRequest -UseBasicParsing -Uri '%BOARD_URL%/api/notifications' -TimeoutSec 2; if ($response.StatusCode -eq 200) { exit 0 } } catch {}; exit 1" >nul 2>&1
if not %errorlevel%==0 goto service_not_ready
powershell -NoProfile -Command "try { $response = Invoke-WebRequest -UseBasicParsing -Uri '%KIMI_URL%/api/v1/healthz' -TimeoutSec 2; if ($response.StatusCode -eq 200) { exit 0 } } catch {}; exit 1" >nul 2>&1
if %errorlevel%==0 goto open_board

:service_not_ready
set /a ATTEMPT+=1
if %ATTEMPT% GEQ 60 goto start_failed
"%SystemRoot%\System32\ping.exe" 127.0.0.1 -n 2 >nul
goto wait_for_services

:open_board
echo %BOARD_URL%
exit /b 0

:start_failed
echo The board or Kimi Code API did not start. Check the Kimi Code Kanban tray icon for errors.
pause
exit /b 1
