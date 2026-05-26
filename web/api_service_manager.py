#!/usr/bin/env python3
"""
空调设备数据API服务 - 后台任务管理器
功能：
1. 启动API服务器作为后台进程
2. 监控API服务器运行状态
3. 自动重启崩溃的服务器
4. 记录运行日志
"""

import subprocess
import time
import sys
import os
import signal
import logging
from datetime import datetime

# 配置
API_SCRIPT = r'E:\AI\web\api_server.py'
LOG_FILE = r'E:\AI\web\api_service.log'
CHECK_INTERVAL = 30  # 健康检查间隔（秒）
MAX_RESTART_COUNT = 5  # 最大连续重启次数
RESTART_COOLDOWN = 60  # 重启冷却时间（秒）

# 设置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler(LOG_FILE, encoding='utf-8'),
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger(__name__)

class APIServiceManager:
    def __init__(self):
        self.process = None
        self.restart_count = 0
        self.last_restart_time = 0
        self.start_time = datetime.now()
    
    def start_api_server(self):
        """启动API服务器进程"""
        try:
            logger.info("正在启动API服务器...")
            self.process = subprocess.Popen(
                [sys.executable, API_SCRIPT],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
            )
            logger.info(f"API服务器已启动，PID: {self.process.pid}")
            return True
        except Exception as e:
            logger.error(f"启动API服务器失败: {e}")
            return False
    
    def check_health(self):
        """检查API服务器健康状态"""
        import urllib.request
        try:
            req = urllib.request.Request('http://localhost:8765/api/health')
            req.add_header('User-Agent', 'APIServiceManager/1.0')
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        return False
    
    def stop_api_server(self):
        """停止API服务器"""
        if self.process:
            try:
                logger.info(f"正在停止API服务器 PID: {self.process.pid}")
                if sys.platform == 'win32':
                    self.process.terminate()
                else:
                    self.process.send_signal(signal.SIGTERM)
                
                try:
                    self.process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    logger.warning("强制终止API服务器")
                    self.process.kill()
                    self.process.wait()
                
                logger.info("API服务器已停止")
            except Exception as e:
                logger.error(f"停止API服务器失败: {e}")
            finally:
                self.process = None
    
    def restart_api_server(self):
        """重启API服务器"""
        current_time = time.time()
        
        # 检查冷却时间
        if current_time - self.last_restart_time < RESTART_COOLDOWN:
            logger.warning(f"重启冷却中，跳过本次重启")
            return False
        
        # 检查重启次数
        if self.restart_count >= MAX_RESTART_COUNT:
            logger.error(f"连续重启次数达到上限({MAX_RESTART_COUNT})，停止自动重启")
            return False
        
        self.stop_api_server()
        time.sleep(2)
        
        self.restart_count += 1
        self.last_restart_time = current_time
        
        logger.info(f"第 {self.restart_count} 次重启API服务器")
        return self.start_api_server()
    
    def run(self):
        """主运行循环"""
        logger.info("=" * 50)
        logger.info("空调设备数据API服务管理器启动")
        logger.info(f"API脚本: {API_SCRIPT}")
        logger.info(f"日志文件: {LOG_FILE}")
        logger.info(f"健康检查间隔: {CHECK_INTERVAL}秒")
        logger.info("=" * 50)
        
        if not self.start_api_server():
            logger.error("无法启动API服务器，退出")
            return
        
        # 等待服务器启动
        time.sleep(3)
        
        try:
            while True:
                time.sleep(CHECK_INTERVAL)
                
                # 检查进程是否存活
                if self.process and self.process.poll() is not None:
                    exit_code = self.process.poll()
                    logger.error(f"API服务器进程退出，退出码: {exit_code}")
                    
                    # 读取错误输出
                    if self.process.stderr:
                        stderr_output = self.process.stderr.read()
                        if stderr_output:
                            logger.error(f"错误输出: {stderr_output[:500]}")
                    
                    self.restart_api_server()
                    continue
                
                # 健康检查
                if not self.check_health():
                    logger.warning("API服务器健康检查失败")
                    self.restart_api_server()
                else:
                    # 健康检查通过，重置重启计数
                    if self.restart_count > 0:
                        logger.info("API服务器恢复正常，重置重启计数")
                        self.restart_count = 0
                    
                    # 定期输出运行状态
                    uptime = datetime.now() - self.start_time
                    if int(uptime.total_seconds()) % 300 < CHECK_INTERVAL:  # 每5分钟输出一次
                        logger.info(f"API服务器运行正常，已运行: {uptime}")
        
        except KeyboardInterrupt:
            logger.info("收到停止信号")
        finally:
            self.stop_api_server()
            logger.info("服务管理器已停止")

def main():
    manager = APIServiceManager()
    manager.run()

if __name__ == "__main__":
    main()