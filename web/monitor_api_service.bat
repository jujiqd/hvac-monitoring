@echo off
chcp 65001 >nul
title 空调设备数据API服务监控
color 0A
echo ========================================
echo   空调设备数据API服务监控脚本
echo   确保API服务器持续运行在后台
echo ========================================
echo.

:: 检查Python是否安装
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 未找到Python，请先安装Python 3.x
    pause
    exit /b 1
)

:: 检查数据库文件是否存在
if not exist "E:\AI\mqtt_data.db" (
    echo [错误] 数据库文件不存在: E:\AI\mqtt_data.db
    pause
    exit /b 1
)

:: 检查API服务器文件是否存在
if not exist "E:\AI\web\api_server.py" (
    echo [错误] API服务器文件不存在: E:\AI\web\api_server.py
    pause
    exit /b 1
)

:: 设置工作目录
cd /d "E:\AI\web"

:: 检查并停止可能存在的旧进程
echo [信息] 检查现有进程...
for /f "tokens=2" %%a in ('netstat -ano ^| findstr :8765') do (
    for /f "tokens=5" %%b in ('tasklist /FI "PID eq %%a" /NH') do (
        if not "%%b"=="0" (
            echo [信息] 停止现有进程 PID: %%a
            taskkill /F /PID %%a >nul 2>&1
        )
    )
)

:: 等待端口释放
timeout /t 2 /nobreak >nul

:: 启动API服务器
echo [信息] 启动API服务器...
echo [信息] API地址: http://localhost:8765
echo [信息] 接口列表:
echo     GET /api/kongtiao          - 最新空调数据
echo     GET /api/kongtiao/history  - 全部空调历史数据
echo     GET /api/stats             - 统计信息
echo     GET /api/health            - 健康检查
echo.

:: 启动API服务器（后台运行）
start /B python api_server.py

:: 等待启动
timeout /t 3 /nobreak >nul

:: 检查是否启动成功
netstat -ano | findstr :8765 >nul
if errorlevel 1 (
    echo [错误] API服务器启动失败
    pause
    exit /b 1
)

echo [成功] API服务器已启动
echo [信息] 服务监控中... 按 Ctrl+C 停止

:: 监控循环
:monitor_loop
timeout /t 30 /nobreak >nul

:: 检查服务是否存活
netstat -ano | findstr :8765 >nul
if errorlevel 1 (
    echo [警告] API服务器已停止，尝试重启...
    start /B python api_server.py
    timeout /t 3 /nobreak >nul
    netstat -ano | findstr :8765 >nul
    if errorlevel 1 (
        echo [错误] 重启失败
    ) else (
        echo [信息] 重启成功
    )
)

:: 检查数据库更新状态
if exist "E:\AI\mqtt_data.db" (
    for /f "tokens=1-3 delims= " %%a in ('powershell -Command "Get-ItemProperty 'E:\AI\mqtt_data.db' | Select-Object -ExpandProperty LastWriteTime"') do (
        set "db_time=%%a %%b %%c"
    )
    echo [%time%] 数据库最后更新时间: %db_time%
)

goto monitor_loop

:cleanup
echo.
echo [信息] 正在停止服务...
for /f "tokens=2" %%a in ('netstat -ano ^| findstr :8765') do (
    taskkill /F /PID %%a >nul 2>&1
)
echo [信息] 服务已停止
pause
exit /b 0