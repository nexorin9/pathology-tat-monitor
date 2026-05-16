# 病理TAT（周转时间）监控与追踪系统

## 项目概述

病理TAT监控系统将病理标本流转的每一环节时间戳与HIS医嘱和计费系统自动对齐，实时计算各环节TAT，当某环节超时（可配置阈值）时触发预警，输出「标本卡在哪里」的科室级TAT仪表盘和整改建议。

## 核心功能

- **时序对齐引擎**：将LIS各环节时间戳按标本ID串联，构建完整流转链
- **TAT计算引擎**：计算每个环节耗时，与阈值对比判断状态（正常/警告/超时）
- **SPC引擎**：用EWMA控制图检测系统性漂移
- **告警生成器**：综合固定阈值和SPC状态生成告警
- **整改建议生成器**：基于规则生成科室级整改建议清单

## 技术栈

- **Python 3.10+**：核心引擎（时序对齐、TAT计算、SPC、告警）
- **TypeScript/Node.js**：Web可视化看板和CLI工具
- **FastAPI**：Python API服务
- **Express + WebSocket**：Web实时推送

## 目录结构

```
pathology-tat-monitor/
├── src/                    # Python核心引擎
│   ├── data/              # 数据适配层
│   ├── engine/           # 时序对齐、TAT、SPC引擎
│   ├── advisor/          # 整改建议生成器
│   ├── cli/              # CLI工具
│   └── utils/            # 工具函数
├── web/                   # TypeScript/Node.js Web
│   └── src/
├── config/                # 配置文件
├── data/                  # 模拟数据
└── tests/                 # 测试用例
```

## 快速启动

### 1. 生成模拟数据

```bash
cd pathology-tat-monitor
python -m src.data.specimen_generator
```

### 2. 使用CLI查看报告

```bash
python -m src.cli report --hospital 晨星医院
python -m src.cli alert --level critical
python -m src.cli query --specimen-id SP-20260515-001
```

### 3. 启动Web服务

```bash
cd web
npm install
npm run build
npm start
# 访问 http://localhost:3000/dashboard.html
```

## 环境要求

- Python >= 3.10
- Node.js >= 18
- npm

## 安装

```bash
pip install -r requirements.txt
cd web && npm install
```

## 常见问题

### 端口被占用

如果 3000 端口被占用，可通过环境变量修改：

```bash
# Windows
set PORT=3001 && npm start

# Linux/macOS
PORT=3001 npm start
```

### 数据文件找不到

确保已运行模拟数据生成器：

```bash
python -m src.data.specimen_generator
```

### Python 模块导入错误

确保在项目根目录（pathology-tat-monitor/）下执行：

```bash
cd pathology-tat-monitor
python -m src.cli report --hospital 晨星医院
```

### npm install 失败

检查 Node.js 版本：

```bash
node --version  # 需要 >= 18
npm --version
```

如遇到网络问题，可使用国内镜像：

```bash
npm install --registry=https://registry.npmmirror.com
```

### WebSocket 连接失败

检查防火墙设置，确保 3000 端口未被阻止。

## 许可

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |