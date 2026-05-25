"""
审计日志模块
记录每次评分的完整审计信息（评分因子、规则匹配、处理结果）
与飞检/内审语境自洽
"""

import json
import os
from datetime import datetime
from typing import List, Optional, Dict, Any
from pathlib import Path

from data_models import AuditEntry, RiskResult, PharmacistAction, RiskLevel


class AuditLogger:
    """
    审计日志记录器
    支持文件存储和 JSON 格式
    确保日志不可篡改（追加写入）
    """

    def __init__(self, log_dir: str = "logs"):
        """
        初始化审计日志记录器

        Args:
            log_dir: 日志文件存储目录
        """
        self.log_dir = Path(log_dir)
        self._ensure_log_dir()
        self._audit_file = self.log_dir / "audit.jsonl"
        self._pharmacist_action_file = self.log_dir / "pharmacist_actions.jsonl"

    def _ensure_log_dir(self) -> None:
        """确保日志目录存在"""
        self.log_dir.mkdir(parents=True, exist_ok=True)

    def _serialize_datetime(self, dt: datetime) -> str:
        """序列化日期时间"""
        return dt.isoformat()

    def _serialize_enum(self, enum_val) -> str:
        """序列化枚举值"""
        if hasattr(enum_val, 'value'):
            return enum_val.value
        return str(enum_val)

    def _rule_match_to_dict(self, rule_match) -> dict:
        """将 RuleMatch 转换为字典"""
        return {
            'rule_id': rule_match.rule_id,
            'rule_type': rule_match.rule_type,
            'severity': rule_match.severity,
            'matched_drugs': rule_match.matched_drugs,
            'description': rule_match.description
        }

    def _risk_result_to_dict(self, risk_result: RiskResult) -> dict:
        """将 RiskResult 转换为字典（用于序列化）"""
        return {
            'prescription_id': risk_result.prescription_id,
            'risk_score': risk_result.risk_score,
            'risk_level': self._serialize_enum(risk_result.risk_level),
            'factors': [self._serialize_enum(f) for f in risk_result.factors],
            'matched_rules': [self._rule_match_to_dict(rm) for rm in risk_result.matched_rules],
            'triage_result': self._serialize_enum(risk_result.triage_result),
            'push_status': self._serialize_enum(risk_result.push_status)
        }

    def _pharmacist_action_to_dict(self, action: PharmacistAction) -> dict:
        """将 PharmacistAction 转换为字典"""
        return {
            'prescription_id': action.prescription_id,
            'pharmacist_id': action.pharmacist_id,
            'action': action.action,
            'note': action.note,
            'duration_ms': action.duration_ms,
            'timestamp': action.timestamp
        }

    def log_evaluation(
        self,
        prescription_id: str,
        risk_result: RiskResult,
        timestamp: Optional[datetime] = None,
        duration_ms: int = 0
    ) -> None:
        """
        记录处方评估日志

        Args:
            prescription_id: 处方ID
            risk_result: 风险评估结果
            timestamp: 评估时间（默认当前时间）
            duration_ms: 评估耗时（毫秒）
        """
        if timestamp is None:
            timestamp = datetime.now()

        entry: AuditEntry = AuditEntry(
            timestamp=self._serialize_datetime(timestamp),
            prescription_id=prescription_id,
            risk_score=risk_result.risk_score,
            risk_level=risk_result.risk_level,
            matched_rules=risk_result.matched_rules,
            duration_ms=duration_ms
        )

        # 序列化为 JSON 行（追加写入）
        entry_dict = {
            'timestamp': entry.timestamp,
            'prescription_id': entry.prescription_id,
            'risk_score': entry.risk_score,
            'risk_level': self._serialize_enum(entry.risk_level),
            'matched_rules': [self._rule_match_to_dict(rm) for rm in entry.matched_rules],
            'duration_ms': entry.duration_ms
        }

        with open(self._audit_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(entry_dict, ensure_ascii=False) + '\n')

    def log_pharmacist_action(
        self,
        prescription_id: str,
        action: str,
        pharmacist_id: str,
        timestamp: Optional[datetime] = None,
        note: Optional[str] = None,
        duration_ms: int = 0
    ) -> None:
        """
        记录药师操作日志

        Args:
            prescription_id: 处方ID
            action: 操作类型 ('approved' | 'deferred' | 'rejected')
            pharmacist_id: 药师ID
            timestamp: 操作时间（默认当前时间）
            note: 操作备注
            duration_ms: 处理耗时（毫秒）
        """
        if timestamp is None:
            timestamp = datetime.now()

        pharmacist_action = PharmacistAction(
            prescription_id=prescription_id,
            pharmacist_id=pharmacist_id,
            action=action,
            note=note,
            duration_ms=duration_ms,
            timestamp=self._serialize_datetime(timestamp)
        )

        action_dict = self._pharmacist_action_to_dict(pharmacist_action)

        with open(self._pharmacist_action_file, 'a', encoding='utf-8') as f:
            f.write(json.dumps(action_dict, ensure_ascii=False) + '\n')

    def get_audit_log(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        prescription_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        按时间范围查询审计日志

        Args:
            start_date: 开始时间
            end_date: 结束时间
            prescription_id: 处方ID（可选，精确匹配）

        Returns:
            审计日志条目列表
        """
        entries = []

        if not self._audit_file.exists():
            return entries

        with open(self._audit_file, 'r', encoding='utf-8') as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    entry = json.loads(line)
                    # 按时间过滤
                    if start_date:
                        entry_time = datetime.fromisoformat(entry['timestamp'])
                        if entry_time < start_date:
                            continue
                    if end_date:
                        entry_time = datetime.fromisoformat(entry['timestamp'])
                        if entry_time > end_date:
                            continue
                    # 按处方ID过滤
                    if prescription_id and entry.get('prescription_id') != prescription_id:
                        continue
                    entries.append(entry)
                except (json.JSONDecodeError, KeyError):
                    continue

        return entries

    def get_pharmacist_actions(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        prescription_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        按时间范围查询药师操作日志

        Args:
            start_date: 开始时间
            end_date: 结束时间
            prescription_id: 处方ID（可选，精确匹配）

        Returns:
            药师操作日志条目列表
        """
        entries = []

        if not self._pharmacist_action_file.exists():
            return entries

        with open(self._pharmacist_action_file, 'r', encoding='utf-8') as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    entry = json.loads(line)
                    # 按时间过滤
                    if start_date:
                        entry_time = datetime.fromisoformat(entry['timestamp'])
                        if entry_time < start_date:
                            continue
                    if end_date:
                        entry_time = datetime.fromisoformat(entry['timestamp'])
                        if entry_time > end_date:
                            continue
                    # 按处方ID过滤
                    if prescription_id and entry.get('prescription_id') != prescription_id:
                        continue
                    entries.append(entry)
                except (json.JSONDecodeError, KeyError):
                    continue

        return entries

    def export_to_csv(self, output_path: str) -> None:
        """
        导出审计日志到 CSV 文件

        Args:
            output_path: CSV 文件输出路径
        """
        import csv

        entries = self.get_audit_log()

        with open(output_path, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.writer(f)
            # 写入表头
            writer.writerow([
                'timestamp',
                'prescription_id',
                'risk_score',
                'risk_level',
                'matched_rules_count',
                'duration_ms'
            ])
            # 写入数据行
            for entry in entries:
                writer.writerow([
                    entry.get('timestamp', ''),
                    entry.get('prescription_id', ''),
                    entry.get('risk_score', ''),
                    entry.get('risk_level', ''),
                    len(entry.get('matched_rules', [])),
                    entry.get('duration_ms', '')
                ])

    def get_audit_stats(self) -> Dict[str, Any]:
        """
        获取审计统计信息

        Returns:
            统计信息字典
        """
        entries = self.get_audit_log()

        if not entries:
            return {
                'total_evaluations': 0,
                'high_risk_count': 0,
                'medium_risk_count': 0,
                'low_risk_count': 0,
                'avg_risk_score': 0.0
            }

        high_count = sum(1 for e in entries if e.get('risk_level') == 'HIGH')
        medium_count = sum(1 for e in entries if e.get('risk_level') == 'MEDIUM')
        low_count = sum(1 for e in entries if e.get('risk_level') == 'LOW')
        total_score = sum(e.get('risk_score', 0) for e in entries)

        return {
            'total_evaluations': len(entries),
            'high_risk_count': high_count,
            'medium_risk_count': medium_count,
            'low_risk_count': low_count,
            'avg_risk_score': total_score / len(entries) if entries else 0.0
        }


def create_audit_logger(log_dir: str = "logs") -> AuditLogger:
    """
    工厂函数：创建审计日志记录器

    Args:
        log_dir: 日志文件存储目录

    Returns:
        AuditLogger 实例
    """
    return AuditLogger(log_dir=log_dir)


if __name__ == "__main__":
    # 演示用法
    import tempfile

    with tempfile.TemporaryDirectory() as tmpdir:
        logger = create_audit_logger(log_dir=tmpdir)

        # 创建模拟风险结果
        from data_models import RiskResult, RiskFactor, TriageResult, PushStatus

        mock_risk_result = RiskResult(
            prescription_id="RX001",
            risk_score=75,
            risk_level=RiskLevel.HIGH,
            factors=[RiskFactor.CONTRAINDICATED],
            matched_rules=[],
            triage_result=TriageResult.HIGH,
            push_status=PushStatus.PUSHED
        )

        # 记录评估
        logger.log_evaluation(
            prescription_id="RX001",
            risk_result=mock_risk_result,
            duration_ms=50
        )

        # 记录药师操作
        logger.log_pharmacist_action(
            prescription_id="RX001",
            action="approved",
            pharmacist_id="PH001",
            note="核对无误，批准通过",
            duration_ms=120
        )

        # 查询日志
        entries = logger.get_audit_log()
        print(f"审计日志条目数: {len(entries)}")

        stats = logger.get_audit_stats()
        print(f"统计: {stats}")

        # 导出 CSV
        csv_path = os.path.join(tmpdir, "audit_export.csv")
        logger.export_to_csv(csv_path)
        print(f"CSV 导出至: {csv_path}")