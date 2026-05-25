"""
处方审核分诊系统 - Python 主程序入口
供 Node.js API 层调用的核心评估逻辑
支持独立运行: python main.py --input <json_file>
"""

import json
import sys
import argparse
from pathlib import Path
from typing import List, Dict, Optional
from datetime import datetime

from data_models import Prescription, RiskResult, RiskLevel, TriageResult, PushStatus
from prescription_reader import PrescriptionReader
from rules_loader import RulesLoader
from rule_engine import RuleEngine
from risk_scorer import RiskScorer


class TriageQueue:
    """优先队列管理器"""

    def __init__(self):
        self._queue: List[RiskResult] = []

    def add_prescription(self, risk_result: RiskResult) -> None:
        self._queue.append(risk_result)

    def get_all_sorted(self) -> List[Dict]:
        """返回全部按 HIGH→MEDIUM→LOW 排序的结果"""
        sorted_queue = sorted(
            self._queue,
            key=lambda x: (
                0 if x.risk_level == RiskLevel.HIGH else
                1 if x.risk_level == RiskLevel.MEDIUM else 2,
                -x.risk_score
            )
        )
        return [self._risk_result_to_dict(r) for r in sorted_queue]

    def get_high_risk_queue(self) -> List[Dict]:
        return [self._risk_result_to_dict(r) for r in self._queue if r.risk_level == RiskLevel.HIGH]

    def get_medium_risk_queue(self) -> List[Dict]:
        return [self._risk_result_to_dict(r) for r in self._queue if r.risk_level == RiskLevel.MEDIUM]

    def get_low_risk_queue(self) -> List[Dict]:
        return [self._risk_result_to_dict(r) for r in self._queue if r.risk_level == RiskLevel.LOW]

    def remove_prescription(self, prescription_id: str) -> bool:
        for i, r in enumerate(self._queue):
            if r.prescription_id == prescription_id:
                self._queue.pop(i)
                return True
        return False

    def get_queue_stats(self) -> Dict:
        high = len([r for r in self._queue if r.risk_level == RiskLevel.HIGH])
        medium = len([r for r in self._queue if r.risk_level == RiskLevel.MEDIUM])
        low = len([r for r in self._queue if r.risk_level == RiskLevel.LOW])
        return {
            "high_count": high,
            "medium_count": medium,
            "low_count": low,
            "total": high + medium + low
        }

    @staticmethod
    def _risk_result_to_dict(r: RiskResult) -> Dict:
        return {
            "prescription_id": r.prescription_id,
            "risk_score": r.risk_score,
            "risk_level": r.risk_level.value if isinstance(r.risk_level, RiskLevel) else r.risk_level,
            "factors": [f.value if hasattr(f, 'value') else str(f) for f in r.factors],
            "matched_rules": [
                {
                    "rule_id": m.rule_id,
                    "rule_type": m.rule_type,
                    "severity": m.severity,
                    "matched_drugs": m.matched_drugs,
                    "description": m.description
                }
                for m in r.matched_rules
            ],
            "triage_result": r.triage_result.value if isinstance(r.triage_result, TriageResult) else r.triage_result,
            "push_status": r.push_status.value if isinstance(r.push_status, PushStatus) else r.push_status
        }


class AuditLogger:
    """审计日志记录器"""

    def __init__(self):
        self._log: List[Dict] = []

    def log_evaluation(self, prescription_id: str, risk_result: RiskResult, timestamp: str = "") -> None:
        if not timestamp:
            timestamp = datetime.now().isoformat()
        entry = {
            "timestamp": timestamp,
            "prescription_id": prescription_id,
            "risk_score": risk_result.risk_score,
            "risk_level": risk_result.risk_level.value if isinstance(risk_result.risk_level, RiskLevel) else risk_result.risk_level,
            "matched_rules": [
                {
                    "rule_id": m.rule_id,
                    "rule_type": m.rule_type,
                    "severity": m.severity,
                    "matched_drugs": m.matched_drugs,
                    "description": m.description
                }
                for m in risk_result.matched_rules
            ],
            "factors": [f.value if hasattr(f, 'value') else str(f) for f in risk_result.factors],
            "duration_ms": 0
        }
        self._log.append(entry)

    def log_pharmacist_action(
        self,
        prescription_id: str,
        action: str,
        pharmacist_id: str,
        timestamp: str = "",
        note: str = "",
        duration_ms: int = 0
    ) -> None:
        if not timestamp:
            timestamp = datetime.now().isoformat()
        entry = {
            "timestamp": timestamp,
            "prescription_id": prescription_id,
            "action": action,
            "pharmacist_id": pharmacist_id,
            "note": note,
            "duration_ms": duration_ms
        }
        self._log.append(entry)

    def get_audit_log(self, start_date: str = "", end_date: str = "") -> List[Dict]:
        if not start_date and not end_date:
            return self._log
        return [
            e for e in self._log
            if (not start_date or e["timestamp"] >= start_date)
            and (not end_date or e["timestamp"] <= end_date)
        ]

    def export_to_csv(self, output_path: str) -> None:
        import csv
        if not self._log:
            return
        with open(output_path, 'w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=self._log[0].keys())
            writer.writeheader()
            writer.writerows(self._log)


# 全局单例
_global_queue = TriageQueue()
_global_audit_logger = AuditLogger()


def evaluate_prescription(prescription_data: Dict) -> Dict:
    """
    评估单条处方

    Args:
        prescription_data: 处方数据字典，包含 prescription_id, patient_id, drug_list, renal_function

    Returns:
        风险评估结果字典
    """
    # 解析处方数据
    drug_list = []
    for item in prescription_data.get('drug_list', []):
        drug_list.append(DrugItem(
            drug_code=item.get('drug_code', ''),
            drug_name=item.get('drug_name', ''),
            dose=float(item.get('dose', 0)),
            unit=item.get('unit', ''),
            route=item.get('route', '')
        ))

    renal_data = prescription_data.get('renal_function', {})
    renal_function = RenalFunction(
        eGFR=renal_data.get('eGFR'),
        creatinine=renal_data.get('creatinine'),
        urea=renal_data.get('urea'),
        ALT=renal_data.get('ALT'),
        AST=renal_data.get('AST')
    )

    prescription = Prescription(
        prescription_id=prescription_data.get('prescription_id', ''),
        patient_id=prescription_data.get('patient_id', ''),
        drug_list=drug_list,
        renal_function=renal_function,
        create_time=prescription_data.get('create_time', datetime.now().isoformat())
    )

    # 加载规则（使用默认路径或环境变量）
    rules_path = prescription_data.get('rules_path', 'data/drug_safety_rules.json')
    if not Path(rules_path).is_absolute():
        # 相对于当前工作目录
        rules_path = Path(__file__).parent.parent.parent / rules_path

    rules_loader = RulesLoader(str(rules_path))

    # 执行规则引擎
    rule_engine = RuleEngine()
    rule_matches = rule_engine.evaluate(prescription, rules_loader)

    # 风险评分
    risk_scorer = RiskScorer()
    risk_result = risk_scorer.score(rule_matches)
    risk_result.prescription_id = prescription.prescription_id

    # 记录审计日志
    _global_audit_logger.log_evaluation(prescription.prescription_id, risk_result)

    # 加入优先队列
    _global_queue.add_prescription(risk_result)

    # 返回结果
    return _risk_result_to_dict(risk_result)


def evaluate_batch(prescriptions_data: List[Dict]) -> List[Dict]:
    """
    批量评估处方

    Args:
        prescriptions_data: 处方数据列表

    Returns:
        风险评估结果列表
    """
    results = []
    for p_data in prescriptions_data:
        try:
            result = evaluate_prescription(p_data)
            results.append(result)
        except Exception as e:
            # 单条失败不影响整体
            results.append({
                "prescription_id": p_data.get('prescription_id', 'unknown'),
                "error": str(e),
                "risk_score": 0,
                "risk_level": "LOW",
                "triage_result": "LOW",
                "push_status": "SKIPPED"
            })
    return results


def get_triage_queue() -> List[Dict]:
    """返回按风险排序的优先队列"""
    return _global_queue.get_all_sorted()


def get_audit_log(start_date: str = "", end_date: str = "") -> List[Dict]:
    """返回审计日志"""
    return _global_audit_logger.get_audit_log(start_date, end_date)


def _risk_result_to_dict(r: RiskResult) -> Dict:
    """将 RiskResult 转换为字典"""
    return {
        "prescription_id": r.prescription_id,
        "risk_score": r.risk_score,
        "risk_level": r.risk_level.value if isinstance(r.risk_level, RiskLevel) else r.risk_level,
        "factors": [f.value if hasattr(f, 'value') else str(f) for f in r.factors],
        "matched_rules": [
            {
                "rule_id": m.rule_id,
                "rule_type": m.rule_type,
                "severity": m.severity,
                "matched_drugs": m.matched_drugs,
                "description": m.description
            }
            for m in r.matched_rules
        ],
        "triage_result": r.triage_result.value if isinstance(r.triage_result, TriageResult) else r.triage_result,
        "push_status": r.push_status.value if isinstance(r.push_status, PushStatus) else r.push_status
    }


def main():
    """独立运行入口"""
    parser = argparse.ArgumentParser(description='处方审核分诊系统 - Python 评估引擎')
    parser.add_argument('--input', '-i', required=True, help='输入 JSON 文件路径')
    parser.add_argument('--rules', '-r', default='data/drug_safety_rules.json', help='规则 JSON 文件路径')
    parser.add_argument('--output', '-o', help='输出结果 JSON 文件路径（可选）')
    parser.add_argument('--csv', help='输出审计日志 CSV 文件路径（可选）')

    args = parser.parse_args()

    # 读取输入文件
    with open(args.input, 'r', encoding='utf-8') as f:
        data = json.load(f)

    # 判断是单个还是批量
    if isinstance(data, list):
        results = evaluate_batch(data)
    else:
        # 设置规则路径
        data['rules_path'] = args.rules
        results = [evaluate_prescription(data)]

    # 输出结果
    output = {
        "evaluation_time": datetime.now().isoformat(),
        "total_evaluated": len(results),
        "high_risk": len([r for r in results if r.get('risk_level') == 'HIGH']),
        "medium_risk": len([r for r in results if r.get('risk_level') == 'MEDIUM']),
        "low_risk": len([r for r in results if r.get('risk_level') == 'LOW']),
        "results": results
    }

    print(json.dumps(output, ensure_ascii=False, indent=2))

    # 保存结果文件
    if args.output:
        with open(args.output, 'w', encoding='utf-8') as f:
            json.dump(output, f, ensure_ascii=False, indent=2)

    # 保存审计日志
    if args.csv:
        _global_audit_logger.export_to_csv(args.csv)
        print(f"\n审计日志已导出至: {args.csv}")


if __name__ == '__main__':
    main()