#!/usr/bin/env python3
"""
简易Web服务器，用于托管E:\AI\web目录
"""

import http.server
import socketserver
import os
import sys
import webbrowser
from datetime import datetime

# 配置
WEB_ROOT = r"E:\AI\web"
PORT = 8000
HOST = "0.0.0.0"

class CustomHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    """自定义HTTP请求处理器"""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=WEB_ROOT, **kwargs)
    
    def log_message(self, format, *args):
        """自定义日志格式"""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        client_ip = self.address_string()
        print(f"[{timestamp}] {client_ip} - {self.command} {self.path}")
    
    def end_headers(self):
        """添加CORS头，方便跨域访问"""
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        super().end_headers()
    
    def do_GET(self):
        """处理GET请求"""
        # 如果请求根路径，重定向到index.html
        if self.path == '/':
            self.send_response(302)
            self.send_header('Location', '/index.html')
            self.end_headers()
            return
        
        # 检查文件是否存在
        file_path = os.path.join(WEB_ROOT, self.path.lstrip('/'))
        if not os.path.exists(file_path):
            self.send_error(404, f"文件不存在: {self.path}")
            return
        
        super().do_GET()

def start_server():
    """启动Web服务器"""
    # 切换到web目录
    os.chdir(WEB_ROOT)
    
    # 创建服务器
    with socketserver.TCPServer((HOST, PORT), CustomHTTPRequestHandler) as httpd:
        print("=" * 60)
        print(f"Web服务器已启动!")
        print(f"访问地址: http://{HOST}:{PORT}")
        print(f"服务目录: {WEB_ROOT}")
        print("=" * 60)
        print("\n可用文件:")
        print(f"  • http://{HOST}:{PORT}/kongtiao_simple.html - 空调设备监控(简化版)")
        print(f"  • http://{HOST}:{PORT}/kongtiao_dashboard.html - 空调设备监控(完整版)")
        print("\n按 Ctrl+C 停止服务器")
        print("=" * 60)
        
        # 自动打开浏览器
        try:
            webbrowser.open(f"http://{HOST}:{PORT}")
        except:
            print("无法自动打开浏览器，请手动访问上述地址")
        
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n服务器正在关闭...")
            httpd.shutdown()
            print("服务器已停止")

if __name__ == "__main__":
    # 检查web目录是否存在
    if not os.path.exists(WEB_ROOT):
        print(f"错误: Web目录不存在: {WEB_ROOT}")
        print(f"请确保目录 {WEB_ROOT} 存在")
        sys.exit(1)
    
    # 检查端口是否被占用
    import socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind((HOST, PORT))
        sock.close()
    except socket.error:
        print(f"错误: 端口 {PORT} 已被占用")
        print("请关闭占用该端口的程序或使用其他端口")
        sys.exit(1)
    
    # 启动服务器
    start_server()