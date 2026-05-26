#!/usr/bin/env python3
"""
API服务器 - 提供空调监控数据接口
"""
import sqlite3
import json
from flask import Flask, jsonify, request
from flask_cors import CORS
import os
import sys

app = Flask(__name__)
CORS(app)  # 允许跨域

# 数据库路径
DB_PATH = r"E:\AI\mqtt_data.db"

def get_db_connection():
    """获取数据库连接"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

@app.route('/api/health', methods=['GET'])
def health():
    """健康检查"""
    return jsonify({"status": "ok", "message": "API服务运行正常"})

@app.route('/api/kongtiao', methods=['GET'])
def get_kongtiao():
    """获取空调数据"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 获取最新数据
    cursor.execute("""
        SELECT stored_at, payload 
        FROM device_msg 
        WHERE topic = 'juji/device_msg/kongtiao'
        ORDER BY stored_at DESC 
        LIMIT 1
    """)
    latest = cursor.fetchone()
    
    # 获取最近1小时数据（用于图表）
    cursor.execute("""
        SELECT stored_at, payload 
        FROM device_msg 
        WHERE topic = 'juji/device_msg/kongtiao' 
        AND stored_at >= datetime('now', '-1 hour')
        ORDER BY stored_at ASC
    """)
    history = cursor.fetchall()
    
    conn.close()
    
    if latest:
        stored_at, payload = latest
        try:
            payload_dict = json.loads(payload)
            # 专业术语转换
            data = {
                "stored_at": stored_at,
                "state": payload_dict.get('state'),  # 主机状态
                "CONPress": payload_dict.get('CONPress'),  # 冷凝压力(高压)
                "PowerPercentage": payload_dict.get('PowerPercentage'),  # 负载率
                "CurrentTemp": payload_dict.get('CurrentTemp'),  # 冷冻水出水温度
                "EVPress": payload_dict.get('EVPress'),  # 蒸发压力
                "CONoutTemp": payload_dict.get('CONoutTemp'),  # 冷却水出水温度
                "TargetTemp": payload_dict.get('TargetTemp'),  # 目标温度
                "StopTemp": payload_dict.get('StopTemp'),  # 停止温度
                "RestartTemp": payload_dict.get('RestartTemp'),  # 重启温度
                "ElectricCurrent": payload_dict.get('ElectricCurrent'),  # 主机电流
                "EVinTemp": payload_dict.get('EVinTemp'),  # 冷冻水进水温度
                "CONinTemp": payload_dict.get('CONinTemp')  # 冷却水回水温度
            }
            
            # 历史数据格式化
            history_list = []
            for row in history:
                h_stored_at, h_payload = row
                try:
                    h_dict = json.loads(h_payload)
                    history_list.append({
                        "stored_at": h_stored_at,
                        "state": h_dict.get('state'),
                        "CONPress": h_dict.get('CONPress'),
                        "CurrentTemp": h_dict.get('CurrentTemp'),
                        "PowerPercentage": h_dict.get('PowerPercentage')
                    })
                except:
                    continue
            
            return jsonify({
                "latest": data,
                "history": history_list,
                "count": len(history_list),
                "success": True
            })
        except json.JSONDecodeError:
            return jsonify({"error": "数据解析失败", "success": False}), 500
    else:
        return jsonify({"error": "No data available", "success": False}), 404

@app.route('/api/kongtiao/history', methods=['GET'])
def get_kongtiao_history():
    """获取空调历史数据"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 获取时间范围参数
    start_time = request.args.get('start')
    end_time = request.args.get('end')
    
    # 构建查询
    query = """
        SELECT stored_at, payload 
        FROM device_msg 
        WHERE topic = 'juji/device_msg/kongtiao'
    """
    params = []
    
    if start_time:
        query += " AND stored_at >= ?"
        params.append(start_time)
    if end_time:
        query += " AND stored_at <= ?"
        params.append(end_time)
    
    query += " ORDER BY stored_at DESC LIMIT 500"
    
    cursor.execute(query, params)
    rows = cursor.fetchall()
    conn.close()
    
    data = []
    for row in rows:
        stored_at, payload = row
        try:
            payload_dict = json.loads(payload)
            # 提取关键字段
            item = {
                "stored_at": stored_at,
                "state": payload_dict.get('state'),
                "controlmod": payload_dict.get('Controlmode'),
                "CONPress": payload_dict.get('CONPress'),
                "EVPress": payload_dict.get('EVPress'),
                "CONtempGap": payload_dict.get('CONtempGap'),
                "EVtempGap": payload_dict.get('EVtempGap'),
                "PowerPercentage": payload_dict.get('PowerPercentage'),
                "CurrentTemp": payload_dict.get('CurrentTemp'),
                "TargetTemp": payload_dict.get('TargetTemp'),
                "EVinTemp": payload_dict.get('EVinTemp'),
                "EVoutTemp": payload_dict.get('EVoutTemp'),
                "CONoutTemp": payload_dict.get('CONoutTemp'),
                "CONinTemp": payload_dict.get('CONinTemp'),
                "StopTemp": payload_dict.get('StopTemp'),
                "RestartTemp": payload_dict.get('RestartTemp'),
                "ElectricCurrent": payload_dict.get('ElectricCurrent'),
                "TargetPower": payload_dict.get('TargetPower'),
                "风机频率": payload_dict.get('风机频率'),
                "风机功率": payload_dict.get('风机功率'),
                "风机电流": payload_dict.get('风机电流'),
                "BMSStart": payload_dict.get('BMSStart'),
                "BMSStop": payload_dict.get('BMSStop'),
            }
            data.append(item)
        except:
            # 跳过解析失败的数据
            continue
    
    # 获取数据库总记录数
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM device_msg WHERE topic = 'juji/device_msg/kongtiao'")
    total_db_count = cursor.fetchone()[0]
    conn.close()
    
    return jsonify({
        "success": True,
        "data": data,
        "total_db_count": total_db_count
    })

@app.route('/api/bp', methods=['GET'])
def get_bp():
    """获取BP数据（风机频率/功率/电流）"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 获取最新数据
    cursor.execute("""
        SELECT stored_at, payload 
        FROM device_msg 
        WHERE topic = 'juji/device_msg/BP'
        ORDER BY stored_at DESC 
        LIMIT 1
    """)
    latest = cursor.fetchone()
    
    # 获取最近1小时历史数据
    cursor.execute("""
        SELECT stored_at, payload 
        FROM device_msg 
        WHERE topic = 'juji/device_msg/BP' 
        AND stored_at >= datetime('now', '-1 hours')
        ORDER BY stored_at ASC
        LIMIT 200
    """)
    history = cursor.fetchall()
    
    conn.close()
    
    if latest:
        stored_at, payload = latest
        try:
            data = json.loads(payload)
            history_list = []
            for row in history:
                h_stored_at, h_payload = row
                try:
                    h_dict = json.loads(h_payload)
                    history_list.append({
                        "stored_at": h_stored_at,
                        "Prequency": (h_dict.get("Prequency") or 0) / 10,
                        "ElectriCurrent": (h_dict.get("ElectriCurrent") or 0) / 10,
                        "Power": h_dict.get("Power") or 0
                    })
                except:
                    continue
            
            return jsonify({
                "latest": {
                    "stored_at": stored_at,
                    "Prequency": (data.get("Prequency") or 0) / 10,
                    "ElectriCurrent": (data.get("ElectriCurrent") or 0) / 10,
                    "Power": data.get("Power") or 0
                },
                "history": history_list,
                "count": len(history_list),
                "success": True
            })
        except json.JSONDecodeError:
            return jsonify({"error": "数据解析失败", "success": False}), 500
    else:
        return jsonify({"error": "No BP data available", "success": False}), 404

@app.route('/api/tower1', methods=['GET'])
def get_tower1():
    """获取冷却塔风机/水泵状态数据"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 获取最新数据
    cursor.execute("""
        SELECT stored_at, payload 
        FROM device_msg 
        WHERE topic = 'juji/device_msg/tower1'
        ORDER BY stored_at DESC 
        LIMIT 1
    """)
    latest = cursor.fetchone()
    
    # 获取最近1小时历史数据
    cursor.execute("""
        SELECT stored_at, payload 
        FROM device_msg 
        WHERE topic = 'juji/device_msg/tower1' 
        AND stored_at >= datetime('now', '-1 hours')
        ORDER BY stored_at ASC
        LIMIT 200
    """)
    history = cursor.fetchall()
    
    conn.close()
    
    if latest:
        stored_at, payload = latest
        try:
            data = json.loads(payload)
            history_list = []
            for row in history:
                h_stored_at, h_payload = row
                try:
                    h_dict = json.loads(h_payload)
                    history_list.append({
                        "stored_at": h_stored_at,
                        "fan1": h_dict.get("fan1", 0),
                        "fan2": h_dict.get("fan2", 0),
                        "fan3": h_dict.get("fan3", 0),
                        "pump1": h_dict.get("pump1", 0),
                        "pump2": h_dict.get("pump2", 0)
                    })
                except:
                    continue
            
            return jsonify({
                "latest": {
                    "stored_at": stored_at,
                    "fan1": data.get("fan1", 0),
                    "fan2": data.get("fan2", 0),
                    "fan3": data.get("fan3", 0),
                    "pump1": data.get("pump1", 0),
                    "pump2": data.get("pump2", 0)
                },
                "history": history_list,
                "count": len(history_list),
                "success": True
            })
        except json.JSONDecodeError:
            return jsonify({"error": "数据解析失败", "success": False}), 500
    else:
        return jsonify({"error": "No tower1 data available", "success": False}), 404

@app.route('/api/stats', methods=['GET'])
def get_stats():
    """获取统计信息"""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # 获取数据量
    cursor.execute("SELECT COUNT(*) FROM kongtiao")
    kongtiao_count = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM BP")
    bp_count = cursor.fetchone()[0]
    
    # 获取最新时间
    cursor.execute("SELECT MAX(timestamp) FROM kongtiao")
    kongtiao_latest = cursor.fetchone()[0]
    
    cursor.execute("SELECT MAX(timestamp) FROM BP")
    bp_latest = cursor.fetchone()[0]
    
    conn.close()
    
    return jsonify({
        "kongtiao": {
            "count": kongtiao_count,
            "latest": kongtiao_latest
        },
        "bp": {
            "count": bp_count,
            "latest": bp_latest
        },
        "total": kongtiao_count + bp_count
    })

@app.route('/api/status', methods=['GET'])
def get_status():
    """获取系统状态"""
    import psutil
    import datetime
    
    # 检查数据库文件
    db_exists = os.path.exists(DB_PATH)
    db_size = os.path.getsize(DB_PATH) if db_exists else 0
    
    # 检查进程
    processes = []
    for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
        try:
            cmdline = ' '.join(proc.info['cmdline']) if proc.info['cmdline'] else ''
            if 'mqtt_subscriber' in cmdline or 'api_server' in cmdline or 'web_server' in cmdline:
                processes.append({
                    "pid": proc.info['pid'],
                    "name": proc.info['name'],
                    "cmdline": cmdline[:100]
                })
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
    
    return jsonify({
        "timestamp": datetime.datetime.now().isoformat(),
        "database": {
            "exists": db_exists,
            "path": DB_PATH,
            "size": db_size
        },
        "processes": processes,
        "system": {
            "cpu_percent": psutil.cpu_percent(),
            "memory_percent": psutil.virtual_memory().percent
        }
    })

if __name__ == '__main__':
    print("启动API服务器 (端口: 8765)...")
    print(f"数据库路径: {DB_PATH}")
    print("可用接口:")
    print("  GET /api/health - 健康检查")
    print("  GET /api/kongtiao - 空调最新数据")
    print("  GET /api/kongtiao/history?hours=24 - 空调历史数据")
    print("  GET /api/bp - BP最新数据")
    print("  GET /api/stats - 统计信息")
    print("  GET /api/status - 系统状态")
    
    app.run(host='0.0.0.0', port=8765, debug=False)