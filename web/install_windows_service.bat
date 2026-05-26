@echo off
chcp 65001 >nul
title 安装空调设备数据API为Windows服务
color 0B
echo ========================================
echo   安装空调设备数据API为Windows服务
echo ========================================
echo.

:: 检查是否以管理员身份运行
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo [错误] 请以管理员身份运行此脚本
    pause
    exit /b 1
)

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

:: 安装pywin32
echo [信息] 检查并安装pywin32依赖...
pip install pywin32 >nul 2>&1
if errorlevel 1 (
    echo [警告] pywin32安装失败，尝试继续...
)

:: 创建Windows服务安装脚本
echo [信息] 创建Windows服务安装脚本...
(
    echo import win32serviceutil
    echo import win32service
    echo import win32event
    echo import servicemanager
    echo import socket
    echo import time
    echo import sys
    echo import os
    echo.
    echo class KongtiaoAPIService(win32serviceutil.ServiceFramework):
    echo     _svc_name_ = "KongtiaoAPIService"
    echo     _svc_display_name_ = "空调设备数据API服务"
    echo     _svc_description_ = "提供空调设备数据的API接口服务，运行在端口8765"
    echo.
    echo     def __init__(self, args):
    echo         win32serviceutil.ServiceFramework.__init__(self, args)
    echo         self.hWaitStop = win32event.CreateEvent(None, 0, 0, None)
    echo         socket.setdefaulttimeout(60)
    echo.
    echo     def SvcStop(self):
    echo         self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
    echo         win32event.SetEvent(self.hWaitStop)
    echo.
    echo     def SvcDoRun(self):
    echo         servicemanager.LogMsg(servicemanager.EVENTLOG_INFORMATION_TYPE,
    echo                               servicemanager.PYS_SERVICE_STARTED,
    echo                               (self._svc_name_, ''))
    echo         self.main()
    echo.
    echo     def main(self):
    echo         import http.server
    echo         import socketserver
    echo         import sqlite3
    echo         import json
    echo         from urllib.parse import urlparse, parse_qs
    echo         import threading
    echo.
    echo         class MQTTDataAPIHandler(http.server.BaseHTTPRequestHandler):
    echo             def _set_headers(self, content_type='application/json'):
    echo                 self.send_response(200)
    echo                 self.send_header('Content-type', content_type)
    echo                 self.send_header('Access-Control-Allow-Origin', '*')
    echo                 self.send_header('Access-Control-Allow-Methods', 'GET, OPTIONS')
    echo                 self.send_header('Access-Control-Allow-Headers', 'Content-Type')
    echo                 self.end_headers()
    echo.
    echo             def do_OPTIONS(self):
    echo                 self._set_headers()
    echo.
    echo             def do_GET(self):
    echo                 parsed_url = urlparse(self.path)
    echo                 path = parsed_url.path
    echo.
    echo                 if path == '/api/kongtiao':
    echo                     self.handle_kongtiao_data()
    echo                 elif path == '/api/stats':
    echo                     self.handle_stats()
    echo                 elif path == '/api/health':
    echo                     self.handle_health()
    echo                 else:
    echo                     self.send_response(404)
    echo                     self.end_headers()
    echo                     self.wfile.write(b'Not Found')
    echo.
    echo             def handle_kongtiao_data(self):
    echo                 try:
    echo                     conn = sqlite3.connect(r'E:\AI\mqtt_data.db')
    echo                     cursor = conn.cursor()
    echo                     cursor.execute("SELECT payload, stored_at FROM device_msg WHERE topic = 'juji/device_msg/kongtiao' ORDER BY stored_at DESC LIMIT 1")
    echo                     result = cursor.fetchone()
    echo                     conn.close()
    echo.
    echo                     if result:
    echo                         payload_str, stored_at = result
    echo                         try:
    echo                             data = json.loads(payload_str)
    echo                             default_data = {
    echo                                 "state": 0, "CONPress": 0, "PowerPercentage": 0,
    echo                                 "CurrentTemp": 0, "EVPress": 0, "CONoutTemp": 0,
    echo                                 "TargetTemp": 0, "StopTemp": 0, "RestartTemp": 0,
    echo                                 "ElectricCurrent": 0
    echo                             }
    echo                             for key in default_data:
    echo                                 if key in data:
    echo                                     default_data[key] = data[key]
    echo                             default_data["last_updated"] = stored_at
    echo                             response = {"success": True, "data": default_data}
    echo                         except:
    echo                             response = {"success": False, "data": {}}
    echo                     else:
    echo                         response = {"success": False, "data": {}}
    echo.
    echo                 except Exception as e:
    echo                     response = {"success": False, "data": {}}
    echo.
    echo                 self._set_headers()
    echo                 self.wfile.write(json.dumps(response, ensure_ascii=False).encode('utf-8'))
    echo.
    echo             def handle_stats(self):
    echo                 response = {"success": True, "stats": {"status": "running"}}
    echo                 self._set_headers()
    echo                 self.wfile.write(json.dumps(response, ensure_ascii=False).encode('utf-8'))
    echo.
    echo             def handle_health(self):
    echo                 response = {"success": True, "health": {"status": "healthy"}}
    echo                 self._set_headers()
    echo                 self.wfile.write(json.dumps(response, ensure_ascii=False).encode('utf-8'))
    echo.
    echo             def log_message(self, format, *args):
    echo                 pass
    echo.
    echo         PORT = 8765
    echo         with socketserver.TCPServer(("", PORT), MQTTDataAPIHandler) as httpd:
    echo             servicemanager.LogInfoMsg("空调设备数据API服务启动在端口8765")
    echo             httpd.serve_forever()
    echo.
    echo if __name__ == '__main__':
    echo     win32serviceutil.HandleCommandLine(KongtiaoAPIService)
) > "E:\AI\web\kongtiao_service.py"

echo [信息] 安装Windows服务...
python "E:\AI\web\kongtiao_service.py" install

echo [信息] 启动Windows服务...
net start KongtiaoAPIService

echo.
echo ========================================
echo   安装完成！
echo ========================================
echo.
echo 服务名称： KongtiaoAPIService
echo 显示名称： 空调设备数据API服务
echo 服务状态： 已启动
echo API地址： http://localhost:8765
echo.
echo 管理命令：
echo   启动服务： net start KongtiaoAPIService
echo   停止服务： net stop KongtiaoAPIService
echo   重启服务： net stop KongtiaoAPIService ^&^& net start KongtiaoAPIService
echo   删除服务： sc delete KongtiaoAPIService
echo.
echo 按任意键退出...
pause >nul