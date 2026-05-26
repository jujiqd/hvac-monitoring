#!/usr/bin/env python3
"""
MQTT 订阅客户端 — 订阅 juji/device_msg/+ 主题，每分钟批量写入 SQLite 数据库。
连接信息：tcp://1.95.59.148:30818  账号：juji-dev  密码：I1jjdTdAtRJpYN6DSUa4
"""

import json
import os
import sqlite3
import time
import threading
from datetime import datetime

import paho.mqtt.client as mqtt

# ============ 配置 ============
MQTT_BROKER = "1.95.59.148"
MQTT_PORT = 30818
MQTT_USERNAME = "juji-dev"
MQTT_PASSWORD = "I1jjdTdAtRJpYN6DSUa4"
MQTT_TOPICS = [
    "juji/device_msg/kongtiao",
    "juji/device_msg/tower1",
    "juji/device_msg/BP",
]

# 脚本所在目录作为输出目录
OUTPUT_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(OUTPUT_DIR, "mqtt_data.db")
FLUSH_INTERVAL = 60  # 每60秒批量写入一次
LOG_PATH = os.path.join(OUTPUT_DIR, "mqtt_subscriber.log")

# ============ 全局缓冲 & 锁 ============
buffer = []
buffer_lock = threading.Lock()

# ============ Kongtiao 合并缓冲 ============
# 合并短消息(state+CONPress)和完整消息(所有字段)，每分钟输出一条
kongtiao_merge = {}      # 合并后的字段字典
kongtiao_dirty = False   # 是否有新数据需要写入
kongtiao_lock = threading.Lock()

# ============ BP 最近值缓存 ============
# 缓存最近一次 BP 消息的值（已除以10），每分钟 kongtiao 合并时自动补充
last_bp_values = {}  # {"风机频率": 13.7, "风机功率": 0.4, "风机电流": 44.8}


def log(msg: str):
    """写日志并打印到控制台"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{now}] {msg}"
    print(line)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def init_db():
    """创建数据库表"""
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS device_msg (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            topic TEXT NOT NULL,
            payload TEXT NOT NULL,
            received_at TEXT NOT NULL,
            stored_at TEXT NOT NULL
        )
    """)
    # 为 received_at 建索引便于后续按时间查询
    cur.execute("CREATE INDEX IF NOT EXISTS idx_received_at ON device_msg(received_at)")
    conn.commit()
    conn.close()
    log(f"数据库已就绪：{DB_PATH}")


def init_last_bp_values():
    """从数据库最近一条 kongtiao 合并记录中恢复 BP 缓存值"""
    global last_bp_values
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        SELECT payload FROM device_msg 
        WHERE topic = 'juji/device_msg/kongtiao'
        ORDER BY stored_at DESC LIMIT 1
    """)
    row = cur.fetchone()
    conn.close()
    if row:
        try:
            data = json.loads(row[0])
            for k in ("风机频率", "风机功率", "风机电流"):
                if k in data:
                    last_bp_values[k] = data[k]
            if last_bp_values:
                log(f"从数据库恢复 BP 缓存: {last_bp_values}")
        except json.JSONDecodeError:
            pass
    if not last_bp_values:
        log("数据库中无历史 BP 数据，缓存初始为空")


def flush_buffer():
    """将缓冲区数据批量写入数据库，并处理 Kongtiao 合并记录"""
    global buffer, kongtiao_dirty

    # ===== 处理 Kongtiao 合并记录（每分钟一条）=====
    with kongtiao_lock:
        if kongtiao_dirty and kongtiao_merge:
            # 补充最近一次 BP 值（若本轮没有 BP 消息则用缓存值填充）
            for k, v in last_bp_values.items():
                if k not in kongtiao_merge:
                    kongtiao_merge[k] = v
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            payload = json.dumps(kongtiao_merge, ensure_ascii=False)
            received_at = kongtiao_merge.pop("_received_at", now)
            with buffer_lock:
                buffer.append({
                    "topic": "juji/device_msg/kongtiao",
                    "payload": payload,
                    "received_at": received_at,
                })
            log(f"Kongtiao 合并写入 (字段数={len(kongtiao_merge)})")
            kongtiao_dirty = False
    # ===== Kongtiao 合并处理结束 =====

    with buffer_lock:
        if not buffer:
            return 0
        batch = buffer[:]
        buffer = []

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    rows = [(item["topic"], item["payload"], item["received_at"], now) for item in batch]
    cur.executemany(
        "INSERT INTO device_msg (topic, payload, received_at, stored_at) VALUES (?, ?, ?, ?)",
        rows,
    )
    conn.commit()
    conn.close()
    log(f"批量写入 {len(rows)} 条记录")
    return len(rows)


def flush_loop():
    """定时刷新线程"""
    while True:
        time.sleep(FLUSH_INTERVAL)
        try:
            flush_buffer()
        except Exception as e:
            log(f"刷新数据失败：{e}")


# ============ MQTT 回调 ============
def on_connect(client, userdata, flags, rc, properties=None):
    if rc == 0:
        log("MQTT 连接成功")
        for topic in MQTT_TOPICS:
            client.subscribe(topic)
            log(f"已订阅主题：{topic}")
    else:
        log(f"连接失败，返回码：{rc}")


def on_message(client, userdata, msg):
    global kongtiao_dirty
    try:
        payload_str = msg.payload.decode("utf-8", errors="replace")
    except Exception as e:
        payload_str = str(msg.payload)
    received_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # ===== Kongtiao 合并缓冲：短消息只取state，完整消息全量覆盖 =====
    if "kongtiao" in msg.topic.lower():
        try:
            data = json.loads(payload_str)
            with kongtiao_lock:
                if len(data) <= 2 and "state" in data:
                    # 高频短消息（仅 state）：只取 state
                    if data["state"] is not None:
                        kongtiao_merge["state"] = data["state"]
                else:
                    # 低频完整消息：全量覆盖所有字段
                    for k, v in data.items():
                        if v is not None:
                            kongtiao_merge[k] = v
                kongtiao_merge["_received_at"] = received_at
                kongtiao_dirty = True
            return  # 不直接写入buffer，由flush_loop每分钟处理
        except json.JSONDecodeError:
            pass
    # ===== Kongtiao 合并结束 =====

    # ===== BP 数据并入 Kongtiao 合并记录 =====
    if "BP" in msg.topic:
        try:
            data = json.loads(payload_str)
            changed = False
            with kongtiao_lock:
                if "Prequency" in data and data["Prequency"] is not None:
                    val = round(data["Prequency"] / 10, 2)
                    kongtiao_merge["风机频率"] = val
                    last_bp_values["风机频率"] = val
                    changed = True
                if "Power" in data and data["Power"] is not None:
                    val = round(data["Power"] / 10, 2)
                    kongtiao_merge["风机功率"] = val
                    last_bp_values["风机功率"] = val
                    changed = True
                if "ElectriCurrent" in data and data["ElectriCurrent"] is not None:
                    val = round(data["ElectriCurrent"] / 10, 2)
                    kongtiao_merge["风机电流"] = val
                    last_bp_values["风机电流"] = val
                    changed = True
                if changed:
                    kongtiao_merge["_received_at"] = received_at
                    kongtiao_dirty = True
            if changed:
                return  # 已合并到kongtiao记录，不需单独写入buffer
        except json.JSONDecodeError:
            pass
    # ===== BP 合并结束 =====

    # tower1 消息正常入缓冲
    item = {
        "topic": msg.topic,
        "payload": payload_str,
        "received_at": received_at,
    }
    with buffer_lock:
        buffer.append(item)

    # 收到消息简要提示
    log(f"收到消息 | 主题: {msg.topic} | 缓冲区: {len(buffer) + 1}")


def on_disconnect(client, userdata, rc, properties=None):
    log(f"MQTT 断开连接，返回码：{rc}，将自动重连")


def main():
    log("===== MQTT 订阅客户端启动 =====")
    log(f"服务器: {MQTT_BROKER}:{MQTT_PORT}")
    log(f"主题: {', '.join(MQTT_TOPICS)}")
    log(f"数据库: {DB_PATH}")

    init_db()

    # 初始化 BP 缓存（从数据库恢复最近值）
    init_last_bp_values()
    # 启动定时刷新线程
    t = threading.Thread(target=flush_loop, daemon=True)
    t.start()

    # 配置 MQTT 客户端 (paho-mqtt v2)
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)
    client.on_connect = on_connect
    client.on_message = on_message
    client.on_disconnect = on_disconnect

    # 自动重连
    client.reconnect_delay_set(min_delay=1, max_delay=30)

    try:
        client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)
        log("开始 MQTT 消息循环（按 Ctrl+C 停止）...")
        client.loop_forever()
    except KeyboardInterrupt:
        log("收到停止信号，正在退出...")
    except Exception as e:
        log(f"运行异常：{e}")
    finally:
        # 退出前把缓冲数据写入
        count = flush_buffer()
        log(f"退出前写入剩余 {count} 条记录")
        client.disconnect()
        log("===== MQTT 订阅客户端已停止 =====")


if __name__ == "__main__":
    main()