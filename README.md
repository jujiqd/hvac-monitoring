# 空调设备远程监控系统

基于 MQTT + Flask + Chart.js 的工业空调设备远程监控系统。

## 项目结构

```
├── api_server.py          # Flask API 服务（端口 8765）：提供空调数据查询接口
├── api_service_manager.py # API 服务管理器（Windows Service 安装/管理脚本）
├── mqtt_subscriber.py     # MQTT 订阅客户端：订阅设备消息并存入 SQLite
├── web_server.py          # 简易 Web 服务器（端口 8080）：托管前端页面
├── web_server_proxy.py    # Nginx 反向代理配置 / 代理服务器
├── web/                   # 前端页面
│   ├── index.html             # 首页导航
│   ├── kongtiao_simple.html   # 空调监控曲线图（温度/压力/状态/频率 + 22字段数据表）
│   └── kongtiao_dashboard.html # 仪表盘视图
├── start_api_service.bat     # 一键启动 API 服务
├── monitor_api_service.bat   # API 服务监控脚本
├── install_windows_service.bat # 安装 Windows 服务
└── .gitignore
```

## 技术栈

- **后端**: Python 3.11 + Flask + Flask-CORS
- **数据库**: SQLite（存储设备 MQTT 消息）
- **前端**: 原生 HTML/JS + Chart.js + chartjs-plugin-zoom
- **数据接入**: MQTT 协议订阅工业设备 telemetry 数据

## 数据字段（22个监控参数）

| 类别 | 字段 |
|------|------|
| 温度 | 冷冻水出水温度、目标温度、冷冻水进水温度、蒸发出水温度、冷却水出水温度、冷却水回水温度、停止温度、重启温度 |
| 压力 | 冷凝压力(高压)、蒸发压力 |
| 温差 | 冷凝温差、蒸发温差 |
| 功率/电流 | 负载率、主机电流、目标功率 |
| 风机 | 风机频率、风机功率、风机电流 |
| 状态 | 主机状态、控制模式、BMS启动、BMS停止 |

## 快速启动

```bash
# 1. 安装依赖
pip install flask flask-cors

# 2. 启动 API 服务
python api_server.py

# 3. 启动 Web 服务器
python web_server.py

# 4. 浏览器访问
http://localhost:8080/kongtiao_simple.html
```

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | /api/health | 健康检查 |
| GET | /api/kongtiao | 空调最新数据 |
| GET | /api/kongtiao/history | 空调历史数据（支持 start/end 时间过滤） |
| GET | /api/bp | 风机频率/功率/电流数据 |
| GET | /api/tower1 | 冷却塔风机/水泵状态 |
| GET | /api/status | 系统运行状态 |