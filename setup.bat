@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo  EduAI 环境初始化 (Windows)
echo ============================================
echo  项目目录：%CD%

where python >nul 2>nul
if errorlevel 1 (
  echo [错误] 未找到 python，请安装 Python 3.10 及以上版本。
  exit /b 1
)
python -c "import sys; sys.exit(0 if sys.version_info[:2] >= (3, 10) else 1)"
if errorlevel 1 (
  echo [错误] Python 版本过低，需要 3.10 及以上。
  exit /b 1
)

if not exist "backend" goto :badlayout
if not exist "frontend" goto :badlayout
if not exist "ml" goto :badlayout
goto :layout_ok
:badlayout
echo [错误] 目录不完整：缺少 backend\、frontend\ 或 ml\。
exit /b 1
:layout_ok

if exist ".venv\Scripts\python.exe" (
  echo [1/4] 复用已有虚拟环境 .venv
) else (
  echo [1/4] 创建虚拟环境 .venv
  python -m venv .venv
  if errorlevel 1 (
    echo [错误] 虚拟环境创建失败。
    exit /b 1
  )
)

set "PIP_CACHE_DIR=%CD%\.cache\pip"
set "npm_config_cache=%CD%\.cache\npm"

echo [2/4] 安装后端依赖 backend\requirements.txt
call ".venv\Scripts\python.exe" -m pip install -q --upgrade pip
call ".venv\Scripts\python.exe" -m pip install -q -r backend\requirements.txt
if errorlevel 1 (
  echo [错误] 后端依赖安装失败。
  exit /b 1
)
if not "%INSTALL_ML%"=="0" (
  echo       安装深度学习依赖 backend\requirements-ml.txt（CPU 推理）
  call ".venv\Scripts\python.exe" -m pip install -q -r backend\requirements-ml.txt
  if errorlevel 1 (
    echo [错误] 深度学习依赖安装失败。
    exit /b 1
  )
)

if not "%SKIP_FRONTEND%"=="1" (
  where node >nul 2>nul
  if errorlevel 1 (
    echo [错误] 未找到 node，请安装 Node.js 22 及以上版本。
    exit /b 1
  )
  for /f %%v in ('node -p "process.versions.node.split('.')[0]"') do set NODE_MAJOR=%%v
  if %NODE_MAJOR% LSS 18 (
    echo [错误] 当前 Node 版本低于 Vite 6 要求的 18，请升级到 Node 22。
    exit /b 1
  )
  echo [3/4] 安装前端依赖
  pushd frontend
  if exist package-lock.json (
    call npm ci --no-audit --no-fund
  ) else (
    call npm install --no-audit --no-fund
  )
  set "NPM_RESULT=%errorlevel%"
  popd
  if not "%NPM_RESULT%"=="0" (
    echo [错误] 前端依赖安装失败。
    exit /b 1
  )
) else (
  echo [3/4] 跳过前端依赖
)

echo [4/4] 检查演示数据
if exist "data\eduai.db" (
  echo       已存在 data\eduai.db，跳过初始化。
) else (
  if not exist "data" mkdir data
  call ".venv\Scripts\python.exe" scripts\seed_data.py
  if errorlevel 1 (
    echo [错误] 演示数据初始化失败。
    exit /b 1
  )
)

echo.
echo 环境准备完成。
echo 启动服务： start.bat    停止服务： stop.bat
endlocal
