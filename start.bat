@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

set "BACKEND_PORT=8000"
set "FRONTEND_PORT=5173"
if not "%~1"=="" set "BACKEND_PORT=%~1"
if not "%~2"=="" set "FRONTEND_PORT=%~2"
set "LOG_DIR=%CD%\ml\results\logs"
set "RUN_DIR=%CD%\.run"
if not exist "%LOG_DIR%" mkdir "%LOG_DIR%"
if not exist "%RUN_DIR%" mkdir "%RUN_DIR%"

if not exist ".venv\Scripts\python.exe" (
  echo [错误] 未找到 .venv，请先运行 setup.bat。
  exit /b 1
)
if not exist "frontend\node_modules" (
  echo [错误] 未找到前端依赖，请先运行 setup.bat。
  exit /b 1
)
for %%f in (ml\artifacts\ncf_best.pth ml\artifacts\mlp_best.pth ml\artifacts\id_mapping.json ml\artifacts\scaler.json) do (
  if not exist "%%f" (
    echo [错误] 缺少模型文件 %%f
    exit /b 1
  )
)

for /f %%p in ('powershell -NoProfile -Command "(Get-NetTCPConnection -LocalPort %BACKEND_PORT% -State Listen -ErrorAction SilentlyContinue | Measure-Object).Count"') do set BACKEND_BUSY=%%p
for /f %%p in ('powershell -NoProfile -Command "(Get-NetTCPConnection -LocalPort %FRONTEND_PORT% -State Listen -ErrorAction SilentlyContinue | Measure-Object).Count"') do set FRONTEND_BUSY=%%p
if not "%BACKEND_BUSY%"=="0" (
  echo [错误] 端口 %BACKEND_PORT% 已被占用，请先运行 stop.bat 或检查其他程序。
  exit /b 1
)
if not "%FRONTEND_BUSY%"=="0" (
  echo [错误] 端口 %FRONTEND_PORT% 已被占用，请先运行 stop.bat 或检查其他程序。
  exit /b 1
)

echo 启动后端 http://127.0.0.1:%BACKEND_PORT% ...
start "EduAI Backend" /min cmd /c "cd /d "%~dp0backend" && ..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port %BACKEND_PORT% > "%~dp0%LOG_DIR%\uvicorn.log" 2>&1"

echo 启动前端 http://127.0.0.1:%FRONTEND_PORT% ...
start "EduAI Frontend" /min cmd /c "cd /d "%~dp0frontend" && npx vite --host 127.0.0.1 --port %FRONTEND_PORT% > "%~dp0%LOG_DIR%\vite.log" 2>&1"

echo.
echo 前端页面： http://127.0.0.1:%FRONTEND_PORT%
echo 接口文档： http://127.0.0.1:%BACKEND_PORT%/docs
echo 健康检查： http://127.0.0.1:%BACKEND_PORT%/api/v1/health
echo 演示账号（密码均为 EduAI@123）：student / teacher / admin
echo 关闭服务请运行 stop.bat
endlocal
