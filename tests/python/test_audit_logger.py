"""
审计日志模块单元测试
"""

import os
import json
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src" / "python"))

from audit_logger import AuditLogger, create_audit_logger
from data_models import (
    RiskResult, RiskFactor, RiskLevel, TriageResult, PushStatus,
    RuleMatch, DrugItem, RenalFunction, PharmacistAction
)


@pytest.fixture
def temp_log_dir():
    """创建临时日志目录"""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield tmpdir


@pytest.fixture
def audit_logger(temp_log_dir):
    """创建审计日志记录器实例"""
    return create_audit_logger(log_dir=temp_log_dir)


@pytest.fixture
def mock_risk_result():
    """创建模拟风险结果"""
    return RiskResult(
        prescription_id="RX001",
        risk_score=75,
        risk_level=RiskLevel.HIGH,
        factors=[RiskFactor.CONTRAINDICATED, RiskFactor.DOSE_EXCEEDED],
        matched_rules=[
            RuleMatch(
                rule_id="CAP001",
                rule_type="contraindicated",
                severity="HIGH",
                matched_drugs=["WARFARIN", "ASPIRIN"],
                description="华法林与阿司匹林联用"
            )
        ],
        triage_result=TriageResult.HIGH,
        push_status=PushStatus.PUSHED
    )


class TestAuditLoggerInit:
    """测试审计日志记录器初始化"""

    def test_create_audit_logger(self, temp_log_dir):
        """测试创建审计日志记录器"""
        logger = create_audit_logger(log_dir=temp_log_dir)
        assert logger.log_dir == Path(temp_log_dir)
        assert logger._audit_file == Path(temp_log_dir) / "audit.jsonl"
        assert logger._pharmacist_action_file == Path(temp_log_dir) / "pharmacist_actions.jsonl"

    def test_log_dir_created_if_not_exists(self, temp_log_dir):
        """测试日志目录自动创建"""
        log_dir = os.path.join(temp_log_dir, "nested", "logs")
        logger = create_audit_logger(log_dir=log_dir)
        assert os.path.exists(log_dir)


class TestLogEvaluation:
    """测试评估日志记录"""

    def test_log_evaluation_basic(self, audit_logger, mock_risk_result):
        """测试基本评估日志记录"""
        audit_logger.log_evaluation(
            prescription_id="RX001",
            risk_result=mock_risk_result,
            duration_ms=50
        )

        entries = audit_logger.get_audit_log()
        assert len(entries) == 1
        assert entries[0]['prescription_id'] == "RX001"
        assert entries[0]['risk_score'] == 75
        assert entries[0]['risk_level'] == "HIGH"
        assert entries[0]['duration_ms'] == 50
        assert len(entries[0]['matched_rules']) == 1

    def test_log_evaluation_multiple(self, audit_logger, mock_risk_result):
        """测试多条评估日志记录"""
        for i in range(3):
            rx_id = f"RX{i:03d}"
            mock_risk_result.prescription_id = rx_id
            audit_logger.log_evaluation(
                prescription_id=rx_id,
                risk_result=mock_risk_result,
                duration_ms=50 + i * 10
            )

        entries = audit_logger.get_audit_log()
        assert len(entries) == 3

    def test_log_evaluation_with_timestamp(self, audit_logger, mock_risk_result):
        """测试指定时间戳的评估日志"""
        timestamp = datetime(2025, 1, 15, 10, 30, 0)
        audit_logger.log_evaluation(
            prescription_id="RX001",
            risk_result=mock_risk_result,
            timestamp=timestamp,
            duration_ms=100
        )

        entries = audit_logger.get_audit_log()
        assert len(entries) == 1
        assert entries[0]['timestamp'] == "2025-01-15T10:30:00"

    def test_log_evaluation_empty_rules(self, audit_logger):
        """测试空规则列表的评估日志"""
        risk_result = RiskResult(
            prescription_id="RX002",
            risk_score=15,
            risk_level=RiskLevel.LOW,
            factors=[RiskFactor.CONTRAINDICATED],
            matched_rules=[],  # 空规则列表
            triage_result=TriageResult.LOW,
            push_status=PushStatus.SKIPPED
        )
        audit_logger.log_evaluation(
            prescription_id="RX002",
            risk_result=risk_result,
            duration_ms=30
        )

        entries = audit_logger.get_audit_log()
        assert len(entries) == 1
        assert entries[0]['matched_rules'] == []


class TestLogPharmacistAction:
    """测试药师操作日志记录"""

    def test_log_pharmacist_action_approved(self, audit_logger):
        """测试记录药师批准操作"""
        audit_logger.log_pharmacist_action(
            prescription_id="RX001",
            action="approved",
            pharmacist_id="PH001",
            note="核对无误",
            duration_ms=120
        )

        actions = audit_logger.get_pharmacist_actions()
        assert len(actions) == 1
        assert actions[0]['prescription_id'] == "RX001"
        assert actions[0]['pharmacist_id'] == "PH001"
        assert actions[0]['action'] == "approved"
        assert actions[0]['note'] == "核对无误"
        assert actions[0]['duration_ms'] == 120

    def test_log_pharmacist_action_deferred(self, audit_logger):
        """测试记录药师推迟操作"""
        audit_logger.log_pharmacist_action(
            prescription_id="RX001",
            action="deferred",
            pharmacist_id="PH002",
            note="需要核对患者用药史",
            duration_ms=200
        )

        actions = audit_logger.get_pharmacist_actions()
        assert len(actions) == 1
        assert actions[0]['action'] == "deferred"

    def test_log_pharmacist_action_rejected(self, audit_logger):
        """测试记录药师拒绝操作"""
        audit_logger.log_pharmacist_action(
            prescription_id="RX001",
            action="rejected",
            pharmacist_id="PH001",
            note="存在禁忌联用",
            duration_ms=150
        )

        actions = audit_logger.get_pharmacist_actions()
        assert len(actions) == 1
        assert actions[0]['action'] == "rejected"


class TestGetAuditLog:
    """测试获取审计日志"""

    def test_get_audit_log_empty(self, audit_logger):
        """测试空日志查询"""
        entries = audit_logger.get_audit_log()
        assert len(entries) == 0

    def test_get_audit_log_by_date_range(self, audit_logger, mock_risk_result):
        """测试按日期范围查询"""
        # 记录多条不同时间的日志
        base_time = datetime(2025, 1, 15, 10, 0, 0)
        for i in range(5):
            mock_risk_result.prescription_id = f"RX{i:03d}"
            audit_logger.log_evaluation(
                prescription_id=f"RX{i:03d}",
                risk_result=mock_risk_result,
                timestamp=base_time + timedelta(hours=i),
                duration_ms=50
            )

        # 查询时间范围 [11:00, 14:00)
        start = datetime(2025, 1, 15, 11, 0, 0)
        end = datetime(2025, 1, 15, 14, 0, 0)
        entries = audit_logger.get_audit_log(start_date=start, end_date=end)
        # 11:00, 12:00, 13:00, 14:00 (end is exclusive, start is inclusive)
        assert len(entries) == 4

    def test_get_audit_log_by_prescription_id(self, audit_logger, mock_risk_result):
        """测试按处方ID查询"""
        for i in range(3):
            mock_risk_result.prescription_id = f"RX{i:03d}"
            audit_logger.log_evaluation(
                prescription_id=f"RX{i:03d}",
                risk_result=mock_risk_result,
                duration_ms=50
            )

        entries = audit_logger.get_audit_log(prescription_id="RX001")
        assert len(entries) == 1
        assert entries[0]['prescription_id'] == "RX001"


class TestGetPharmacistActions:
    """测试获取药师操作日志"""

    def test_get_pharmacist_actions_empty(self, audit_logger):
        """测试空药师操作日志查询"""
        actions = audit_logger.get_pharmacist_actions()
        assert len(actions) == 0

    def test_get_pharmacist_actions_by_date_range(self, audit_logger):
        """测试按日期范围查询药师操作"""
        base_time = datetime(2025, 1, 15, 10, 0, 0)
        for i in range(5):
            audit_logger.log_pharmacist_action(
                prescription_id=f"RX{i:03d}",
                action="approved",
                pharmacist_id="PH001",
                timestamp=base_time + timedelta(hours=i),
                duration_ms=100
            )

        start = datetime(2025, 1, 15, 11, 0, 0)
        end = datetime(2025, 1, 15, 14, 0, 0)
        actions = audit_logger.get_pharmacist_actions(start_date=start, end_date=end)
        # 11:00, 12:00, 13:00, 14:00 (end is exclusive)
        assert len(actions) == 4


class TestExportToCsv:
    """测试 CSV 导出"""

    def test_export_to_csv_basic(self, audit_logger, mock_risk_result):
        """测试基本 CSV 导出"""
        # 记录一些评估
        for i in range(3):
            mock_risk_result.prescription_id = f"RX{i:03d}"
            audit_logger.log_evaluation(
                prescription_id=f"RX{i:03d}",
                risk_result=mock_risk_result,
                duration_ms=50
            )

        csv_path = os.path.join(audit_logger.log_dir, "export.csv")
        audit_logger.export_to_csv(csv_path)

        assert os.path.exists(csv_path)
        with open(csv_path, 'r', encoding='utf-8-sig') as f:
            lines = f.readlines()
            # 表头 + 3 条数据
            assert len(lines) == 4
            assert "timestamp" in lines[0]
            assert "RX000" in lines[1]


class TestAuditStats:
    """测试审计统计"""

    def test_get_audit_stats_empty(self, audit_logger):
        """测试空日志统计"""
        stats = audit_logger.get_audit_stats()
        assert stats['total_evaluations'] == 0
        assert stats['high_risk_count'] == 0

    def test_get_audit_stats_with_data(self, audit_logger, mock_risk_result):
        """测试带数据的统计"""
        # 记录不同风险等级的评估
        risk_levels = [
            (RiskLevel.HIGH, 75),
            (RiskLevel.HIGH, 80),
            (RiskLevel.MEDIUM, 55),
            (RiskLevel.MEDIUM, 45),
            (RiskLevel.LOW, 20),
            (RiskLevel.LOW, 15),
            (RiskLevel.LOW, 10),
        ]

        for i, (level, score) in enumerate(risk_levels):
            mock_risk_result.prescription_id = f"RX{i:03d}"
            mock_risk_result.risk_level = level
            mock_risk_result.risk_score = score
            audit_logger.log_evaluation(
                prescription_id=f"RX{i:03d}",
                risk_result=mock_risk_result,
                duration_ms=50
            )

        stats = audit_logger.get_audit_stats()
        assert stats['total_evaluations'] == 7
        assert stats['high_risk_count'] == 2
        assert stats['medium_risk_count'] == 2
        assert stats['low_risk_count'] == 3
        assert abs(stats['avg_risk_score'] - 42.86) < 0.1  # (75+80+55+45+20+15+10)/7 ≈ 42.86


if __name__ == "__main__":
    pytest.main([__file__, "-v"])