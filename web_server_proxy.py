#!/usr/bin/env python3
"""
带API代理的Web服务器，用于托管E:\AI\web目录并代理API请求
"""

import http.server
import socketserver
import urllib.request
import urllib.error
import json
import os
import sys
import webbrowser
from datetime import datetime
from urllib.parse import urlparse, parse_qs

# 配置
WEB_ROOT = r"E:\AI\web"
PORT = 8000
HOST = "0.0.0.0"
API_BASE = "http://localhost:8765"  # API服务器地址

class ProxyHTTPRequestHandler(http.server.SimpleHTTPRequestHandler):
    """带API代理的自定义HTTP请求处理器"""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=WEB_ROOT, **kwargs)
    
    def log_message(self, format, *args):
        """自定义日志格式"""
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        client_ip = self.address_string()
        print(f"[{timestamp}] {client_ip} - {self.command} {self.path}")
    
    def end_headers(self):
        """添加CORS头"""
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        super().end_headers()
    
    def do_GET(self):
        """处理GET请求"""
        # 代理API请求
        if self.path.startswith('/api/'):
            self.proxy_api_request()
            return
        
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
    
    def proxy_api_request(self):
        """代理API请求到后端API服务器"""
        try:
            # 构建目标URL，将/api/*直接转发到API服务器
            target_url = f"{API_BASE}{self.path}"
            
            # 转发请求
            req = urllib.request.Request(target_url)
            req.add_header('User-Agent', 'Mozilla/5.0')
            
            # 添加原始请求头
            for header in self.headers:
                if header.lower() not in ['host', 'connection', 'content-length']:
                    req.add_header(header, self.headers[header])
            
            # 发送请求
            with urllib.request.urlopen(req, timeout=10) as response:
                # 读取响应
                data = response.read()
                
                # 设置响应头
                self.send_response(response.status)
                self.send_header('Content-Type', response.getheader('Content-Type', 'application/json'))
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                
                # 返回数据
                self.wfile.write(data)
                
        except urllib.error.HTTPError as e:
            # HTTP错误
            self.send_response(e.code)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            error_data = json.dumps({
                "error": "API代理错误",
                "message": str(e),
                "code": e.code
            }).encode('utf-8')
            self.wfile.write(error_data)
            
        except Exception as e:
            # 其他错误
            self.send_response(500)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            error_data = json.dumps({
                "error": "API代理内部错误",
                "message": str(e)
            }).encode('utf-8')
            self.wfile.write(error_data)
    
    def do_OPTIONS(self):
        """处理OPTIONS请求（CORS预检）"""
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS, PUT, DELETE')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type, Authorization')
        self.send_header('Access-Control-Max-Age', '86400')
        self.end_headers()

def start_server():
    """启动Web服务器"""
    # 切换到web目录
    os.chdir(WEB_ROOT)
    
    # 创建服务器
    with socketserver.TCPServer((HOST, PORT), ProxyHTTPRequestHandler) as httpd:
        print("=" * 60)
        print(f"带API代理的Web服务器已启动!")
        print(f"Web访问地址: http://{HOST}:{PORT}")
        print(f"API代理地址: http://{HOST}:{PORT}/api/ -> {API_BASE}")
        print(f"服务目录: {WEB_ROOT}")
        print("=" * 60)
        print("\n主要功能:")
        print(f"  • 静态文件服务: http://{HOST}:{PORT}/")
        print(f"  • API代理: http://{HOST}:{PORT}/api/kongtiao -> {API_BASE}/api/kongtiao")
        print(f"  • 简化版监控: http://{HOST}:{PORT}/kongtiao_simple.html")
        print(f"  • 完整版仪表盘: http://{HOST}:{PORT}/kongtiao_dashboard.html")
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