#!/usr/bin/env python3
"""
空调设备数据API服务器
动态读取mqtt_data.db数据库，提供JSON API接口
"""

import sqlite3
import json
import http.server
import socketserver
import time
from datetime import datetime
from urllib.parse import urlparse, parse_qs
import os

# 数据库路径
DB_PATH = r'E:\AI\mqtt_data.db'
PORT = 8765

start_time = time.time()

class MQTTDataAPIHandler(http.server.BaseHTTPRequestHandler):
    def _set_headers(self, content_type='application/json'):
        self.send_response(200)
        self.send_header('Content-type', content_type)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.send_header('Cache-Control', 'no-cache, no-store, must-revalidate')
        self.end_headers()
    
    def do_OPTIONS(self):
        self._set_headers()
    
    def do_GET(self):
        parsed_url = urlparse(self.path)
        path = parsed_url.path
        
        if path == '/api/kongtiao':
            self.handle_kongtiao_latest()
        elif path == '/api/kongtiao/history':
            self.handle_kongtiao_history()
        elif path == '/api/cooling_tower':
            self.handle_cooling_tower()
        elif path == '/api/cooling_tower/history':
            self.handle_cooling_tower_history()
        elif path == '/api/bp':
            self.handle_bp()
        elif path == '/api/stats':
            self.handle_stats()
        elif path == '/api/health':
            self.handle_health()
        elif path == '/api/kongtiao/device-status':
            self.handle_kongtiao_device_status()
        elif path == '/':
            self._set_headers('text/html; charset=utf-8')
            html = """<html><body style="font-family:sans-serif;padding:30px;">
            <h1>空调设备数据API服务</h1><p>运行中</p>
            <ul>
            <li><a href="/api/kongtiao">/api/kongtiao</a> - 最新数据</li>
            <li><a href="/api/kongtiao/history">/api/kongtiao/history</a> - 全部历史</li>
            <li><a href="/api/cooling_tower">/api/cooling_tower</a> - 冷却塔数据</li>
            <li><a href="/api/bp">/api/bp</a> - BP变频器数据</li>
            <li><a href="/api/stats">/api/stats</a> - 统计信息</li>
            <li><a href="/api/health">/api/health</a> - 健康检查</li>
            </ul></body></html>"""
            self.wfile.write(html.encode('utf-8'))
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b'Not Found')
    
    def _merge_by_second(self, records):
        """按秒聚合合并多条记录"""
        merged = {}
        for payload_str, stored_at in records:
            try:
                data = json.loads(payload_str)
                sec = stored_at[:19]
                if sec not in merged:
                    merged[sec] = {"stored_at": stored_at}
                merged[sec].update(data)
            except json.JSONDecodeError:
                continue
        result = []
        for sec, data in sorted(merged.items()):
            data["stored_at"] = sec
            result.append(data)
        return result
    
    def handle_kongtiao_latest(self):
        """返回最新一条合并后的空调完整数据"""
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            
            cursor.execute("""
                SELECT payload, stored_at FROM device_msg 
                WHERE topic = 'juji/device_msg/kongtiao' 
                ORDER BY stored_at DESC LIMIT 1
            """)
            latest = cursor.fetchone()
            
            if not latest:
                conn.close()
                self._set_headers()
                self.wfile.write(json.dumps({"success": False, "data": {}}).encode('utf-8'))
                return
            
            latest_time = latest[1]
            # 仅合并 kongtiao 主题的数据，不混入其他设备
            cursor.execute("""
                SELECT payload, stored_at FROM device_msg 
                WHERE topic = 'juji/device_msg/kongtiao'
                AND stored_at BETWEEN datetime(?, '-2 seconds') AND datetime(?, '+2 seconds')
                ORDER BY stored_at DESC
            """, (latest_time, latest_time))
            
            all_records = cursor.fetchall()
            conn.close()
            
            merged = self._merge_by_second(all_records)
            
            default_fields = {
                "state": 0, "CONPress": 0, "PowerPercentage": 0,
                "CurrentTemp": 0, "EVPress": 0, "CONoutTemp": 0, "CONinTemp": 0,
                "TargetTemp": 0, "StopTemp": 0, "RestartTemp": 0,
                "ElectricCurrent": 0
            }
            
            if merged:
                latest_merged = merged[-1]
                for k, v in default_fields.items():
                    if k not in latest_merged:
                        latest_merged[k] = v
                latest_merged["timestamp"] = latest_merged.pop("stored_at", latest_time)
                response = {"success": True, "data": latest_merged}
            else:
                response = {"success": False, "data": {}}
            
        except Exception as e:
            response = {"success": False, "data": {}, "message": str(e)}
        
        self._set_headers()
        self.wfile.write(json.dumps(response, ensure_ascii=False).encode('utf-8'))
    
    def handle_kongtiao_history(self):
        """返回全部历史记录，支持时间范围过滤，并合并 BP 的频率和功率数据"""
        try:
            # 解析查询参数
            parsed_url = urlparse(self.path)
            query_params = parse_qs(parsed_url.query)
            
            start_time = query_params.get('start', [None])[0]
            end_time = query_params.get('end', [None])[0]
            
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            
            # 查询总数（不受时间过滤影响）
            cursor.execute("SELECT COUNT(*) FROM device_msg WHERE topic = 'juji/device_msg/kongtiao'")
            total_db_count = cursor.fetchone()[0]
            
            # 构建 SQL 查询（仅 kongtiao 主题）
            sql = """
                SELECT payload, stored_at FROM device_msg 
                WHERE topic = 'juji/device_msg/kongtiao' 
            """
            params = []
            
            if start_time:
                sql += " AND stored_at >= ? "
                params.append(start_time)
            if end_time:
                sql += " AND stored_at <= ? "
                params.append(end_time)
            
            sql += " ORDER BY stored_at ASC"
            
            cursor.execute(sql, params)
            kongtiao = cursor.fetchall()
            
            # 查询相同时间范围的 BP 数据
            sql_bp = """
                SELECT payload, stored_at FROM device_msg 
                WHERE topic = 'juji/device_msg/BP' 
            """
            params_bp = []
            if start_time:
                sql_bp += " AND stored_at >= ? "
                params_bp.append(start_time)
            if end_time:
                sql_bp += " AND stored_at <= ? "
                params_bp.append(end_time)
            
            sql_bp += " ORDER BY stored_at ASC"
            
            cursor.execute(sql_bp, params_bp)
            bp_records = cursor.fetchall()
            
            conn.close()
            
            # 仅合并 kongtiao 主题数据（不混入其他设备数据，避免 state 等字段被污染）
            merged = self._merge_by_second(kongtiao)
            
            # 创建 BP 数据映射（按秒）并记录最近的有效值
            bp_map = {}
            last_valid_bp = {}  # 记录最近的有效频率和功率
            
            for payload_str, stored_at in bp_records:
                try:
                    data = json.loads(payload_str)
                    sec = stored_at[:19]
                    # 保留频率、功率和电流，并做单位转换
                    if "Prequency" in data:
                        data["Prequency"] = data["Prequency"] / 10.0  # 转换为 Hz
                        last_valid_bp["Prequency"] = data["Prequency"]
                    if "Power" in data:
                        data["Power"] = data["Power"]  # 保持 kW
                        last_valid_bp["Power"] = data["Power"]
                    if "ElectriCurrent" in data:
                        data["ElectriCurrent"] = data["ElectriCurrent"] / 10.0  # 转换为 A
                        last_valid_bp["ElectriCurrent"] = data["ElectriCurrent"]
                    bp_map[sec] = data
                except json.JSONDecodeError:
                    continue
            
            # 将 BP 的频率和功率合并到 kongtiao 数据中
            # 如果没有精确匹配的秒级数据，使用最近一次的有效值
            for item in merged:
                sec = item.get("stored_at", "")[:19]
                if sec in bp_map:
                    # 精确匹配：使用该秒的 BP 数据
                    if "Prequency" in bp_map[sec]:
                        item["Prequency"] = bp_map[sec]["Prequency"]
                    if "Power" in bp_map[sec]:
                        item["Power"] = bp_map[sec]["Power"]
                    if "ElectriCurrent" in bp_map[sec]:
                        item["ElectriCurrent_BP"] = bp_map[sec]["ElectriCurrent"]
                elif last_valid_bp:
                    # 无精确匹配：使用最近的有效 BP 数据
                    if "Prequency" in last_valid_bp:
                        item["Prequency"] = last_valid_bp["Prequency"]
                    if "Power" in last_valid_bp:
                        item["Power"] = last_valid_bp["Power"]
                    if "ElectriCurrent" in last_valid_bp:
                        item["ElectriCurrent_BP"] = last_valid_bp["ElectriCurrent"]
            
            response = {
                "success": True, 
                "data": merged, 
                "count": len(merged),
                "total_db_count": total_db_count,
                "query": {
                    "start": start_time,
                    "end": end_time,
                    "has_time_filter": bool(start_time or end_time)
                }
            }
            
        except Exception as e:
            response = {"success": False, "data": [], "message": str(e)}
        
        self._set_headers()
        self.wfile.write(json.dumps(response, ensure_ascii=False).encode('utf-8'))
    
    def handle_kongtiao_device_status(self):
        """返回 fan1 运行状态和 BP 频率的历史数据，支持时间范围过滤"""
        try:
            parsed_url = urlparse(self.path)
            query_params = parse_qs(parsed_url.query)
            start_time = query_params.get('start', [None])[0]
            end_time = query_params.get('end', [None])[0]
            
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            
            # 查询 tower1 的 fan1 历史
            sql_fan = "SELECT payload, stored_at FROM device_msg WHERE topic = 'juji/device_msg/tower1'"
            params_fan = []
            if start_time:
                sql_fan += " AND stored_at >= ?"
                params_fan.append(start_time)
            if end_time:
                sql_fan += " AND stored_at <= ?"
                params_fan.append(end_time)
            sql_fan += " ORDER BY stored_at ASC"
            cursor.execute(sql_fan, params_fan)
            tower1_records = cursor.fetchall()
            
            # 查询 BP 频率历史
            sql_bp = "SELECT payload, stored_at FROM device_msg WHERE topic = 'juji/device_msg/BP'"
            params_bp = []
            if start_time:
                sql_bp += " AND stored_at >= ?"
                params_bp.append(start_time)
            if end_time:
                sql_bp += " AND stored_at <= ?"
                params_bp.append(end_time)
            sql_bp += " ORDER BY stored_at ASC"
            cursor.execute(sql_bp, params_bp)
            bp_records = cursor.fetchall()
            
            conn.close()
            
            # 解析 fan1 数据
            fan1_data = []
            for payload_str, stored_at in tower1_records:
                try:
                    data = json.loads(payload_str)
                    if "fan1" in data:
                        fan1_data.append({
                            "timestamp": stored_at,
                            "value": int(data["fan1"])
                        })
                except json.JSONDecodeError:
                    continue
            
            # 解析 BP 频率数据
            bp_freq_data = []
            for payload_str, stored_at in bp_records:
                try:
                    data = json.loads(payload_str)
                    if "Prequency" in data:
                        bp_freq_data.append({
                            "timestamp": stored_at,
                            "value": round(data["Prequency"] / 10.0, 1)  # 转换为 Hz
                        })
                except json.JSONDecodeError:
                    continue
            
            response = {
                "success": True,
                "fan1": fan1_data,
                "bpFrequency": bp_freq_data,
                "fan1_count": len(fan1_data),
                "bpFrequency_count": len(bp_freq_data)
            }
            
        except Exception as e:
            response = {"success": False, "fan1": [], "bpFrequency": [], "message": str(e)}
        
        self._set_headers()
        self.wfile.write(json.dumps(response, ensure_ascii=False).encode('utf-8'))

    def handle_stats(self):
        """返回统计信息"""
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            
            cursor.execute("SELECT COUNT(*) FROM device_msg")
            total = cursor.fetchone()[0]
            
            cursor.execute("SELECT COUNT(*) FROM device_msg WHERE topic = 'juji/device_msg/kongtiao'")
            kt_count = cursor.fetchone()[0]
            
            cursor.execute("SELECT MIN(stored_at), MAX(stored_at) FROM device_msg WHERE topic = 'juji/device_msg/kongtiao'")
            tr = cursor.fetchone()
            
            conn.close()
            
            stats = {
                "total_records": total,
                "kongtiao_records": kt_count,
                "first_record_time": tr[0] or "N/A",
                "last_record_time": tr[1] or "N/A",
                "database_size_bytes": os.path.getsize(DB_PATH) if os.path.exists(DB_PATH) else 0,
                "api_uptime_seconds": int(time.time() - start_time)
            }
            
            response = {"success": True, "stats": stats}
            
        except Exception as e:
            response = {"success": False, "stats": {}, "message": str(e)}
        
        self._set_headers()
        self.wfile.write(json.dumps(response, ensure_ascii=False).encode('utf-8'))
    
    def handle_health(self):
        """健康检查"""
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM device_msg")
            count = cursor.fetchone()[0]
            conn.close()
            
            response = {"success": True, "health": {"status": "healthy", "record_count": count}}
        except Exception as e:
            response = {"success": False, "health": {"status": "unhealthy", "error": str(e)}}
        
        self._set_headers()
        self.wfile.write(json.dumps(response, ensure_ascii=False).encode('utf-8'))
    
    def handle_cooling_tower(self):
        """返回冷却塔数据（tower1/tower2）"""
        try:
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            
            # Get latest tower1 data
            cursor.execute("""
                SELECT payload, stored_at FROM device_msg 
                WHERE topic = 'juji/device_msg/tower1' 
                ORDER BY stored_at DESC LIMIT 1
            """)
            tower1 = cursor.fetchone()
            
            # Get latest tower2 data
            cursor.execute("""
                SELECT payload, stored_at FROM device_msg 
                WHERE topic = 'juji/device_msg/tower2' 
                ORDER BY stored_at DESC LIMIT 1
            """)
            tower2 = cursor.fetchone()
            
            conn.close()
            
            # Parse data
            tower1_data = {}
            tower2_data = {}
            
            if tower1:
                try:
                    tower1_data = json.loads(tower1[0])
                    tower1_data["timestamp"] = tower1[1]
                except:
                    tower1_data = {"timestamp": tower1[1] if tower1 else None}
            
            if tower2:
                try:
                    tower2_data = json.loads(tower2[0])
                    tower2_data["timestamp"] = tower2[1]
                except:
                    tower2_data = {"timestamp": tower2[1] if tower2 else None}
            
            # Ensure all fan and pump fields exist with default 0
            for i in range(1, 7):
                if f"fan{i}" not in tower1_data:
                    tower1_data[f"fan{i}"] = 0
                if f"fan{i}" not in tower2_data:
                    tower2_data[f"fan{i}"] = 0
            
            for i in range(1, 5):
                if f"pump{i}" not in tower1_data:
                    tower1_data[f"pump{i}"] = 0
                if f"pump{i}" not in tower2_data:
                    tower2_data[f"pump{i}"] = 0
            
            response = {
                "success": True,
                "tower1": tower1_data,
                "tower2": tower2_data
            }
            
        except Exception as e:
            response = {"success": False, "message": str(e)}
        
        self._set_headers()
        self.wfile.write(json.dumps(response, ensure_ascii=False).encode('utf-8'))
    
    def handle_cooling_tower_history(self):
        """返回冷却塔历史数据（tower1/tower2 + BP数据），支持时间范围过滤，只返回fan1-fan6状态和Prequency/10频率数据"""
        try:
            parsed_url = urlparse(self.path)
            query_params = parse_qs(parsed_url.query)
            
            start_time = query_params.get('start', [None])[0]
            end_time = query_params.get('end', [None])[0]
            
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            
            # Get tower1 history
            sql1 = "SELECT payload, stored_at FROM device_msg WHERE topic = 'juji/device_msg/tower1'"
            params1 = []
            if start_time:
                sql1 += " AND stored_at >= ?"
                params1.append(start_time)
            if end_time:
                sql1 += " AND stored_at <= ?"
                params1.append(end_time)
            sql1 += " ORDER BY stored_at ASC"
            cursor.execute(sql1, params1)
            tower1_records = cursor.fetchall()
            
            # Get tower2 history
            sql2 = "SELECT payload, stored_at FROM device_msg WHERE topic = 'juji/device_msg/tower2'"
            params2 = []
            if start_time:
                sql2 += " AND stored_at >= ?"
                params2.append(start_time)
            if end_time:
                sql2 += " AND stored_at <= ?"
                params2.append(end_time)
            sql2 += " ORDER BY stored_at ASC"
            cursor.execute(sql2, params2)
            tower2_records = cursor.fetchall()
            
            # Get BP data for the same time range
            sql_bp = "SELECT payload, stored_at FROM device_msg WHERE topic = 'juji/device_msg/BP'"
            params_bp = []
            if start_time:
                sql_bp += " AND stored_at >= ?"
                params_bp.append(start_time)
            if end_time:
                sql_bp += " AND stored_at <= ?"
                params_bp.append(end_time)
            sql_bp += " ORDER BY stored_at ASC"
            cursor.execute(sql_bp, params_bp)
            bp_records = cursor.fetchall()
            
            conn.close()
            
            # Process tower1 data
            tower1_data = []
            for payload_str, stored_at in tower1_records:
                try:
                    data = json.loads(payload_str)
                    data["timestamp"] = stored_at
                    tower1_data.append(data)
                except:
                    continue
            
            # Process tower2 data
            tower2_data = []
            for payload_str, stored_at in tower2_records:
                try:
                    data = json.loads(payload_str)
                    data["timestamp"] = stored_at
                    tower2_data.append(data)
                except:
                    continue
            
            # Process BP data - 只处理Prequency，不处理ElectriCurrent
            bp_data = []
            for payload_str, stored_at in bp_records:
                try:
                    data = json.loads(payload_str)
                    # Apply division by 10 for Prequency only
                    if "Prequency" in data:
                        data["Prequency"] = data["Prequency"] / 10.0
                    # 不返回ElectriCurrent数据
                    data["timestamp"] = stored_at
                    bp_data.append(data)
                except:
                    continue
            
            # Merge tower1 and tower2 data by timestamp (closest match within 5 seconds)
            merged = []
            # Use tower1 as base, merge tower2 fields
            t2_map = {}
            for t2 in tower2_data:
                t2_map[t2["timestamp"][:19]] = t2  # index by second
            
            # Build BP data map
            bp_map = {}
            for bp in bp_data:
                bp_map[bp["timestamp"][:19]] = bp  # index by second
            
            for t1 in tower1_data:
                ts_key = t1["timestamp"][:19]
                merged_point = dict(t1)
                if ts_key in t2_map:
                    for k, v in t2_map[ts_key].items():
                        if k != "timestamp":
                            merged_point[k] = v
                if ts_key in bp_map:
                    # 只合并Prequency，不合并ElectriCurrent
                    if "Prequency" in bp_map[ts_key]:
                        merged_point["Prequency"] = bp_map[ts_key]["Prequency"]
                merged.append(merged_point)
            
            response = {
                "success": True,
                "data": merged,
                "count": len(merged)
            }
            
        except Exception as e:
            response = {"success": False, "data": [], "message": str(e)}
        
        self._set_headers()
        self.wfile.write(json.dumps(response, ensure_ascii=False).encode('utf-8'))
    
    def handle_bp(self):
        """返回BP变频器数据，支持时间范围过滤"""
        try:
            parsed_url = urlparse(self.path)
            query_params = parse_qs(parsed_url.query)
            
            start_time = query_params.get('start', [None])[0]
            end_time = query_params.get('end', [None])[0]
            
            conn = sqlite3.connect(DB_PATH)
            cursor = conn.cursor()
            
            # Build SQL query
            sql = """
                SELECT payload, stored_at FROM device_msg 
                WHERE topic = 'juji/device_msg/BP' 
            """
            params = []
            
            if start_time:
                sql += " AND stored_at >= ? "
                params.append(start_time)
            if end_time:
                sql += " AND stored_at <= ? "
                params.append(end_time)
            
            sql += " ORDER BY stored_at ASC"
            
            cursor.execute(sql, params)
            bp_records = cursor.fetchall()
            
            conn.close()
            
            # Process BP data
            bp_data = []
            for payload_str, stored_at in bp_records:
                try:
                    data = json.loads(payload_str)
                    # Apply division by 10 for Prequency and ElectriCurrent
                    if "Prequency" in data:
                        data["Prequency"] = data["Prequency"] / 10.0
                    if "ElectriCurrent" in data:
                        data["ElectriCurrent"] = data["ElectriCurrent"] / 10.0
                    data["timestamp"] = stored_at
                    bp_data.append(data)
                except:
                    continue
            
            response = {
                "success": True,
                "data": bp_data,
                "count": len(bp_data)
            }
            
        except Exception as e:
            response = {"success": False, "message": str(e)}
        
        self._set_headers()
        self.wfile.write(json.dumps(response, ensure_ascii=False).encode('utf-8'))
    
    def log_message(self, format, *args):
        pass

def run_api_server():
    with socketserver.TCPServer(("", PORT), MQTTDataAPIHandler) as httpd:
        print(f"API服务器启动在 http://localhost:{PORT}")
        print(f"接口列表:")
        print(f"  GET /api/kongtiao          - 最新空调数据")
        print(f"  GET /api/kongtiao/history  - 全部空调历史数据")
        print(f"  GET /api/cooling_tower     - 冷却塔数据")
        print(f"  GET /api/bp                - BP变频器数据")
        print(f"  GET /api/stats             - 统计信息")
        print(f"  GET /api/health            - 健康检查")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\n服务器停止")

if __name__ == "__main__":
    run_api_server()