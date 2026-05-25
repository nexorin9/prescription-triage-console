# 处方优先分流控制台（prescription-triage-console）

## 产品说明

处方优先分流控制台是一个面向**药房审核药师**的智能处方风险评估与优先队列管理工具。

### 核心价值

每班次处理 200–500 条处方时，高风险处方（肝肾功能禁忌、多药联用、剂量超标）往往淹没在低风险处方中，无法优先处理。本系统通过多因子风险评分状态机，将处方按 HIGH/MEDIUM/LOW 三档智能分流，高风险处方自动推送到药师优先队列顶端。

### 目标用户

- 药房审核药师
- 信息科系统运维人员
- 临床药学管理人员

## 技术架构

```
┌─────────────────────────────────────────────────────────────┐
│                    Node.js API Layer                         │
│  (Express REST API + WebSocket 实时推送, 端口 3000)         │
└─────────────────────┬───────────────────────────────────────┘
                      │ HTTP / JSON
                      ▼
┌─────────────────────────────────────────────────────────────┐
│                 Python Bridge (端口 5000)                    │
│  桥接层：接收 Node.js 请求，调用规则引擎                     │
└─────────────────────┬───────────────────────────────────────┘
                      │ 调用
                      ▼
┌─────────────────────────────────────────────────────────────┐
│                   Python 规则引擎                            │
│  - 禁忌联用检测 (Drug Interaction)                           │
│  - 剂量超标检测 (Dose Limits)                                │
│  - 肝肾功能禁忌检测 (Organ Function)                        │
│  - 风险评分状态机 (Risk Scorer)                              │
│  - 优先队列管理 (Triage Queue)                               │
│  - 审计日志 (Audit Logger)                                   │
└─────────────────────────────────────────────────────────────┘
```

### 技术栈

- **Python**：规则引擎、风险评分核心、审计日志
- **Node.js/TypeScript**：REST API、WebSocket 实时推送、CLI 命令行工具
- **数据格式**：JSON / CSV

## 核心模块

| 模块 | 说明 |
|------|------|
| 数据采集/解析 | 药品安全规则库加载、处方数据读取、CSV/JSON 格式适配 |
| 规则引擎 | 禁忌联用检测、剂量超标检测、肝肾功能检测 |
| 风险评分状态机 | 三因子加权（禁忌联用→剂量→肝肾功能）→ HIGH/MEDIUM/LOW |
| 输出/报告 | CLI 报表、REST API、WebSocket 实时推送 |
| 持久化/配置 | 审计日志、规则配置热更新 |

## 最小数据契约

### 输入（Prescription）

```json
{
  "prescription_id": "<EXAMPLE_ID>",
  "patient_id": "<EXAMPLE_PATIENT>",
  "drug_list": [
    {
      "drug_code": "N05AH04",
      "drug_name": "<EXAMPLE_DRUG>",
      "dose": 100,
      "unit": "mg",
      "route": "oral"
    }
  ],
  "renal_function": {
    "eGFR": 85,
    "creatinine": 1.1
  }
}
```

### 输出（RiskResult）

```json
{
  "prescription_id": "<EXAMPLE_ID>",
  "risk_score": 85,
  "risk_level": "HIGH",
  "factors": ["RENAL", "CONTRAINDICATED"],
  "matched_rules": [
    {
      "rule_type": "renal_contraindicated",
      "severity": "HIGH",
      "description": "肾功能障碍患者禁用某药物"
    }
  ],
  "triage_result": "HIGH",
  "push_status": "broadcasted"
}
```

## 安装

### 前置依赖

- Python 3.10+
- Node.js 18+
- npm 或 yarn

### 安装步骤

```bash
# 克隆仓库
git clone <repository-url>
cd prescription-triage-console

# 安装 Python 依赖
pip install -r requirements.txt

# 安装 Node.js 依赖
cd src/node
npm install
```

### 环境变量

复制 `.env.example` 为 `.env`，填入必要配置：

```bash
OPENAI_API_KEY=your_api_key_here  # 可选，用于 LLM 审核建议
```

## 快速演示

### Windows (PowerShell)

```powershell
.\demo\run_demo.ps1
```

### Linux / macOS

```bash
./demo/run_demo.sh
```

### 手动启动

```bash
# 启动 Python Bridge (端口 5000)
cd src/python
python -m bridge

# 启动 Node.js API (端口 3000)
cd src/node
npm run start
```

### API 演示

```bash
# 提交处方
curl -X POST http://localhost:3000/api/prescriptions/submit \
  -H "Content-Type: application/json" \
  -d @data/sample_prescriptions.json

# 查看优先队列
curl http://localhost:3000/api/triage-queue

# 查看队列统计
curl http://localhost:3000/api/triage-queue/stats
```

## CLI 使用

```bash
# 查看优先队列
cd src/node
npx ts-node src/cli/commands.ts triage queue list

# 查看队列统计
npx ts-node src/cli/commands.ts triage queue stats

# 查看规则配置
npx ts-node src/cli/commands.ts config rules show
```

## API 文档

### REST API

| 端点 | 方法 | 说明 |
|------|------|------|
| `/api/prescriptions/submit` | POST | 提交处方 |
| `/api/prescriptions/:id/risk-result` | GET | 查询风险结果 |
| `/api/triage-queue` | GET | 获取优先队列 |
| `/api/triage-queue/stats` | GET | 获取队列统计 |
| `/api/audit-log` | GET | 获取审计日志 |
| `/api/rules/reload` | POST | 触发规则热更新 |
| `/api/config/rules/version` | GET | 获取规则版本 |
| `/health` | GET | 健康检查 |

### WebSocket

WebSocket 服务监听 `ws://localhost:3000`，支持以下消息类型：

- `high_risk_prescription`：高风险处方提醒
- `triage_update`：队列更新通知
- `queue_stats`：队列统计更新

## 架构说明

### 风险评分规则

| 风险因子 | 描述 | 权重 |
|----------|------|------|
| CONTRAINDICATED | 禁忌联用 | +40 |
| DOSE_EXCEEDED | 剂量超标 | +25 |
| HEPATIC | 肝功能禁忌 | +30 |
| RENAL | 肾功能禁忌 | +30 |

### 分流阈值

| 风险评分 | 分流等级 | 处理建议 |
|----------|----------|----------|
| ≥70 | HIGH | 立即推送到优先队列顶端 |
| 40–69 | MEDIUM | 正常队列中等优先级 |
| <40 | LOW | 自动通过，延迟审核 |

## 项目结构

```
prescription-triage-console/
├── .gitignore
├── README.md
├── buymeacoffee.png
├── requirements.txt
├── data/
│   ├── drug_safety_rules.json   # 药品安全规则库
│   └── sample_prescriptions.csv # 脱敏样例数据
├── src/
│   ├── python/                  # Python 规则引擎
│   │   ├── __init__.py
│   │   ├── data_models.py       # 数据模型
│   │   ├── prescription_reader.py
│   │   ├── rules_loader.py
│   │   ├── rule_engine.py
│   │   ├── risk_scorer.py
│   │   ├── triage_queue.py
│   │   ├── audit_logger.py
│   │   ├── rules_config_manager.py
│   │   ├── llm_suggester.py
│   │   ├── main.py
│   │   ├── cli.py
│   │   └── bridge.py            # Python Bridge 服务
│   └── node/                    # Node.js API 层
│       ├── package.json
│       ├── tsconfig.json
│       └── src/
│           ├── index.ts
│           ├── api/
│           │   ├── routes.ts
│           │   ├── websocket.ts
│           │   └── ...
│           └── cli/
│               └── commands.ts
├── tests/
│   ├── python/
│   ├── node/
│   └── integration/
└── demo/
    ├── run_demo.sh
    └── run_demo.ps1
```

## License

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