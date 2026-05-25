#!/bin/bash
# Prescription Triage Console - 演示启动脚本

echo "=== 处方分诊控制台 - 演示脚本 ==="
echo ""

# 获取脚本所在目录
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"

cd "$PROJECT_DIR" || exit 1

echo "[1/3] 启动 Python Bridge Server (端口 5000)..."
echo "      命令: python -m bridge --rules data/drug_safety_rules.json"
python -m bridge --rules data/drug_safety_rules.json &
PYTHON_BRIDGE_PID=$!
sleep 2

echo ""
echo "[2/3] 启动 Node.js API Server (端口 3000)..."
echo "      命令: npm start"
npm start &
NODE_PID=$!
sleep 3

echo ""
echo "[3/3] 运行演示..."
echo ""

# 检查服务是否就绪
echo "检查服务状态..."
curl -s http://localhost:3000/health > /dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✓ Node.js API 服务已就绪 (http://localhost:3000)"
else
    echo "✗ Node.js API 服务未就绪"
fi

curl -s http://localhost:5000/health > /dev/null 2>&1
if [ $? -eq 0 ]; then
    echo "✓ Python Bridge 服务已就绪 (http://localhost:5000)"
else
    echo "✗ Python Bridge 服务未就绪"
fi

echo ""
echo "=== 演示命令 ==="
echo ""
echo "1. 提交测试处方 (华法林 + 阿司匹林):"
echo "   curl -X POST http://localhost:3000/api/prescriptions/submit \\"
echo "     -H 'Content-Type: application/json' \\"
echo "     -d '{\"prescription_id\":\"TEST001\",\"patient_id\":\"P001\",\"drug_list\":[{\"drug_code\":\"WARFARIN\",\"drug_name\":\"华法林\",\"dose\":5,\"unit\":\"mg\",\"route\":\"oral\"},{\"drug_code\":\"ASPIRIN\",\"drug_name\":\"阿司匹林\",\"dose\":100,\"unit\":\"mg\",\"route\":\"oral\"}],\"renal_function\":{\"eGFR\":90}}'"
echo ""
echo "2. 查看优先队列:"
echo "   curl http://localhost:3000/api/triage-queue"
echo ""
echo "3. 查看队列统计:"
echo "   curl http://localhost:3000/api/triage-queue/stats"
echo ""
echo "4. 查看审计日志:"
echo "   curl http://localhost:3000/api/audit-log"
echo ""
echo "5. 查看规则版本:"
echo "   curl http://localhost:3000/api/config/rules/version"
echo ""
echo "按 Ctrl+C 停止所有服务"
echo ""

# 等待中断信号
wait