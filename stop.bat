@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

set "BACKEND_PORT=8000"
set "FRONTEND_PORT=5173"
if not "%~1"=="" set "BACKEND_PORT=%~1"
if not "%~2"=="" set "FRONTEND_PORT=%~2"

echo 正在停止本项目占用的端口 %BACKEND_PORT% / %FRONTEND_PORT% ...

for /f %%p in ('powershell -NoProfile -Command "(Get-NetTCPConnection -LocalPort %BACKEND_PORT% -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique) -join ' '"') do (
  for %%i in (%%p) do (
    echo   停止 %BACKEND_PORT% 端口进程 %%i
    taskkill /PID %%i /T /F >nul 2>nul
  )
)
for /f %%p in ('powershell -NoProfile -Command "(Get-NetTCPConnection -LocalPort %FRONTEND_PORT% -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique) -join ' '"') do (
  for %%i in (%%p) do (
    echo   停止 %FRONTEND_PORT% 端口进程 %%i
    taskkill /PID %%i /T /F >nul 2>nul
  )
)

echo 完成。仅停止了占用本项目端口的进程。
endlocal
