@echo off
chcp 65001 >nul
title 空调设备数据API服务
color 0A
echo ========================================
echo   空调设备数据API服务启动脚本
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

:: 检查端口是否被占用
netstat -ano | findstr :8765 >nul
if not errorlevel 1 (
    echo [警告] 端口 8765 已被占用，尝试停止现有进程...
    for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8765') do (
        taskkill /F /PID %%a >nul 2>&1
    )
    timeout /t 2 /nobreak >nul
)

:: 启动API服务器
echo [信息] 正在启动API服务器...
echo [信息] API服务器将运行在: http://localhost:8765
echo [信息] 按 Ctrl+C 停止服务器
echo.

cd /d "E:\AI\web"
python api_server.py

if errorlevel 1 (
    echo [错误] API服务器启动失败
    pause
    exit /b 1
)

echo.
echo [信息] API服务器已停止
pause