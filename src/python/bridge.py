"""
Python-Node.js 进程间通信桥接层
通过 HTTP 让 Node.js 调用 Python 评估逻辑
"""

import json
import os
import sys
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Optional, Dict, Any, List
from dataclasses import dataclass

# 添加 src/python 到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

from data_models import RiskResult, RiskLevel, RiskFactor, TriageResult, PushStatus, Prescription
from prescription_reader import PrescriptionReader
from rules_loader import RulesLoader
from rule_engine import RuleEngine
from risk_scorer import RiskScorer
from audit_logger import AuditLogger, create_audit_logger
from triage_queue import TriageQueue, create_triage_queue


@dataclass
class BridgeConfig:
    """桥接服务配置"""
    host: str = "127.0.0.1"
    port: int = 5000
    rules_path: str = "data/drug_safety_rules.json"
    prescriptions_path: str = "data/sample_prescriptions.csv"


class BridgeRequestHandler(BaseHTTPRequestHandler):
    """HTTP 请求处理器"""

    # 类级别的状态（单例模式）
    _rules_loader: Optional[RulesLoader] = None
    _rule_engine: Optional[RuleEngine] = None
    _risk_scorer: Optional[RiskScorer] = None
    _audit_logger: Optional[AuditLogger] = None
    _triage_queue: Optional[TriageQueue] = None
    _prescription_reader: Optional[PrescriptionReader] = None
    _config: Optional[BridgeConfig] = None

    @classmethod
    def initialize(cls, config: BridgeConfig):
        """初始化桥接服务"""
        cls._config = config
        cls._audit_logger = create_audit_logger(log_dir="logs")
        cls._triage_queue = create_triage_queue()
        cls._prescription_reader = PrescriptionReader()

        # 加载规则
        if os.path.exists(config.rules_path):
            cls._rules_loader = RulesLoader(config.rules_path)
            cls._rule_engine = RuleEngine()
            cls._risk_scorer = RiskScorer()
        else:
            print(f"警告: 规则文件不存在 {config.rules_path}")

    def _parse_prescription(self, data: dict) -> Optional[Prescription]:
        """解析处方数据"""
        try:
            drug_list = []
            for drug in data.get('drug_list', []):
                drug_list.append({
                    'drug_code': drug.get('drug_code', ''),
                    'drug_name': drug.get('drug_name', ''),
                    'dose': float(drug.get('dose', 0)),
                    'unit': drug.get('unit', ''),
                    'route': drug.get('route', '')
                })

            renal_function = data.get('renal_function', {})
            renal = {
                'eGFR': renal_function.get('eGFR'),
                'creatinine': renal_function.get('creatinine'),
                'ALT': renal_function.get('alt') or renal_function.get('ALT'),
                'AST': renal_function.get('ast') or renal_function.get('AST')
            }

            return {
                'prescription_id': data.get('prescription_id', ''),
                'patient_id': data.get('patient_id', ''),
                'drug_list': drug_list,
                'renal_function': renal,
                'create_time': data.get('create_time', '')
            }
        except Exception as e:
            print(f"解析处方失败: {e}")
            return None

    def _evaluate_prescription(self, prescription: dict) -> dict:
        """评估处方"""
        if not self._rule_engine or not self._risk_scorer:
            return {'error': '规则引擎未初始化'}

        try:
            # 准备数据格式
            drugs = prescription.get('drug_list', [])
            renal = prescription.get('renal_function', {})

            # 执行规则检测
            rule_matches = self._rule_engine.evaluate(drugs, renal)

            # 计算风险评分
            risk_result = self._risk_scorer.score(rule_matches)

            # 记录审计日志
            if self._audit_logger:
                self._audit_logger.log_evaluation(
                    prescription_id=prescription.get('prescription_id', ''),
                    risk_result=risk_result,
                    duration_ms=0
                )

            # 添加到队列
            self._triage_queue.add_prescription(risk_result)

            # 转换为字典
            return {
                'prescription_id': risk_result.prescription_id,
                'risk_score': risk_result.risk_score,
                'risk_level': risk_result.risk_level.value if hasattr(risk_result.risk_level, 'value') else str(risk_result.risk_level),
                'factors': [f.value if hasattr(f, 'value') else str(f) for f in risk_result.factors],
                'matched_rules': [
                    {
                        'rule_id': rm.rule_id,
                        'rule_type': rm.rule_type,
                        'severity': rm.severity,
                        'matched_drugs': rm.matched_drugs,
                        'description': rm.description
                    }
                    for rm in risk_result.matched_rules
                ],
                'triage_result': risk_result.triage_result.value if hasattr(risk_result.triage_result, 'value') else str(risk_result.triage_result),
                'push_status': risk_result.push_status.value if hasattr(risk_result.push_status, 'value') else str(risk_result.push_status)
            }
        except Exception as e:
            print(f"评估处方失败: {e}")
            return {'error': str(e)}

    def do_GET(self):
        """处理 GET 请求"""
        if self.path == '/health':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            response = {
                'status': 'ok',
                'python_bridge': 'running',
                'rules_loaded': self._rules_loader is not None,
                'rules_version': self._rules_loader.get_rules_version() if self._rules_loader else None
            }
            self.wfile.write(json.dumps(response).encode('utf-8'))

        elif self.path == '/triage-queue':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            response = self._triage_queue.to_dict() if self._triage_queue else {'queue': [], 'total': 0}
            self.wfile.write(json.dumps(response, ensure_ascii=False).encode('utf-8'))

        elif self.path == '/audit-log':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            entries = self._audit_logger.get_audit_log() if self._audit_logger else []
            self.wfile.write(json.dumps(entries, ensure_ascii=False).encode('utf-8'))

        elif self.path == '/config/rules/version':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            response = {'version': self._rules_loader.get_rules_version() if self._rules_loader else ''}
            self.wfile.write(json.dumps(response).encode('utf-8'))

        elif self.path == '/config/rules/hash':
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            response = {'hash': self._rules_loader.get_rules_hash() if self._rules_loader else ''}
            self.wfile.write(json.dumps(response).encode('utf-8'))

        else:
            self.send_response(404)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'error': 'Not found'}).encode('utf-8'))

    def do_POST(self):
        """处理 POST 请求"""
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length).decode('utf-8')

        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            self.send_response(400)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'error': 'Invalid JSON'}).encode('utf-8'))
            return

        if self.path == '/evaluate':
            prescription = self._parse_prescription(data)
            if not prescription:
                self.send_response(400)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'error': 'Invalid prescription data'}).encode('utf-8'))
                return

            result = self._evaluate_prescription(prescription)
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(result, ensure_ascii=False).encode('utf-8'))

        elif self.path == '/batch-evaluate':
            prescriptions = data.get('prescriptions', [])
            results = []
            for p in prescriptions:
                prescription = self._parse_prescription(p)
                if prescription:
                    result = self._evaluate_prescription(prescription)
                    results.append(result)

            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'results': results}, ensure_ascii=False).encode('utf-8'))

        elif self.path == '/rules/reload':
            if self._rules_loader and self._config:
                self._rules_loader.reload_rules()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({
                    'status': 'reloaded',
                    'version': self._rules_loader.get_rules_version()
                }).encode('utf-8'))
            else:
                self.send_response(500)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'error': 'Rules loader not initialized'}).encode('utf-8'))

        elif self.path == '/pharmacist-action':
            prescription_id = data.get('prescription_id')
            action = data.get('action')
            pharmacist_id = data.get('pharmacist_id', 'UNKNOWN')
            note = data.get('note')
            duration_ms = data.get('duration_ms', 0)

            if prescription_id and action:
                if self._audit_logger:
                    self._audit_logger.log_pharmacist_action(
                        prescription_id=prescription_id,
                        action=action,
                        pharmacist_id=pharmacist_id,
                        note=note,
                        duration_ms=duration_ms
                    )

                if self._triage_queue and action in ['approved', 'rejected']:
                    self._triage_queue.remove_prescription(prescription_id)

                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'status': 'recorded'}).encode('utf-8'))
            else:
                self.send_response(400)
                self.send_header('Content-Type', 'application/json')
                self.end_headers()
                self.wfile.write(json.dumps({'error': 'Missing required fields'}).encode('utf-8'))

        else:
            self.send_response(404)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps({'error': 'Not found'}).encode('utf-8'))

    def log_message(self, format, *args):
        """自定义日志格式"""
        print(f"[{self.log_date_time_string()}] {format % args}")


class BridgeServer:
    """桥接服务器"""

    def __init__(self, config: Optional[BridgeConfig] = None):
        self.config = config or BridgeConfig()
        self.server: Optional[HTTPServer] = None

    def start(self):
        """启动桥接服务器"""
        BridgeRequestHandler.initialize(self.config)

        self.server = HTTPServer(
            (self.config.host, self.config.port),
            BridgeRequestHandler
        )

        print(f"Python Bridge Server 启动于 http://{self.config.host}:{self.config.port}")
        print(f"  - POST /evaluate - 评估单个处方")
        print(f"  - POST /batch-evaluate - 批量评估处方")
        print(f"  - POST /rules/reload - 热更新规则")
        print(f"  - POST /pharmacist-action - 记录药师操作")
        print(f"  - GET /health - 健康检查")
        print(f"  - GET /triage-queue - 获取优先队列")
        print(f"  - GET /audit-log - 获取审计日志")
        print(f"  - GET /config/rules/version - 获取规则版本")
        print(f"  - GET /config/rules/hash - 获取规则哈希")

        self.server.serve_forever()

    def stop(self):
        """停止桥接服务器"""
        if self.server:
            self.server.shutdown()
            print("Python Bridge Server 已停止")


def main():
    """主入口"""
    import argparse

    parser = argparse.ArgumentParser(description='Python-Node.js Bridge Server')
    parser.add_argument('--host', default='127.0.0.1', help='监听地址')
    parser.add_argument('--port', type=int, default=5000, help='监听端口')
    parser.add_argument('--rules', default='data/drug_safety_rules.json', help='规则文件路径')
    parser.add_argument('--prescriptions', default='data/sample_prescriptions.csv', help='处方数据路径')

    args = parser.parse_args()

    config = BridgeConfig(
        host=args.host,
        port=args.port,
        rules_path=args.rules,
        prescriptions_path=args.prescriptions
    )

    server = BridgeServer(config)

    try:
        server.start()
    except KeyboardInterrupt:
        print("\n收到中断信号，正在停止服务器...")
        server.stop()


if __name__ == "__main__":
    main()