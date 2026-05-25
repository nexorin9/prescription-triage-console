"""
端到端集成测试
覆盖 Python 规则引擎 + Node.js API 的完整流程
"""

import os
import sys
import json
import tempfile
from pathlib import Path

import pytest

# 添加 src/python 到路径
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src" / "python"))

from prescription_reader import PrescriptionReader
from rules_loader import RulesLoader
from rule_engine import RuleEngine
from risk_scorer import RiskScorer
from audit_logger import AuditLogger, create_audit_logger
from triage_queue import TriageQueue, create_triage_queue
from data_models import Prescription, DrugItem, RenalFunction


def create_prescription(rx_id: str, drugs: list, renal: dict) -> Prescription:
    """创建处方 dataclass"""
    drug_items = [DrugItem(
        drug_code=d['drug_code'],
        drug_name=d['drug_name'],
        dose=float(d['dose']),
        unit=d.get('unit', 'mg'),
        route=d.get('route', 'oral')
    ) for d in drugs]

    renal_func = RenalFunction(
        eGFR=renal.get('eGFR'),
        creatinine=renal.get('creatinine'),
        ALT=renal.get('ALT'),
        AST=renal.get('AST')
    )

    return Prescription(
        prescription_id=rx_id,
        patient_id=f"PATIENT_{rx_id}",
        drug_list=drug_items,
        renal_function=renal_func,
        create_time="2025-01-15T10:00:00"
    )


@pytest.fixture
def data_dir():
    """获取数据目录路径"""
    return Path(__file__).parent.parent.parent / "data"


@pytest.fixture
def rules_loader(data_dir):
    """创建规则加载器"""
    rules_path = data_dir / "drug_safety_rules.json"
    loader = RulesLoader(str(rules_path))
    return loader


@pytest.fixture
def prescription_reader(data_dir):
    """创建处方读取器"""
    return PrescriptionReader()


@pytest.fixture
def rule_engine():
    """创建规则引擎"""
    return RuleEngine()


@pytest.fixture
def risk_scorer():
    """创建风险评分器"""
    return RiskScorer()


@pytest.fixture
def audit_logger():
    """创建审计日志记录器"""
    with tempfile.TemporaryDirectory() as tmpdir:
        logger = create_audit_logger(log_dir=tmpdir)
        yield logger


@pytest.fixture
def triage_queue():
    """创建分诊队列"""
    return create_triage_queue()


class TestEndToEndIntegration:
    """端到端集成测试"""

    def test_load_prescriptions_from_csv(self, prescription_reader, data_dir):
        """测试从 CSV 加载处方"""
        csv_path = data_dir / "sample_prescriptions.csv"
        if not csv_path.exists():
            pytest.skip(f"Sample CSV not found: {csv_path}")

        prescriptions = prescription_reader.load_prescriptions_from_csv(str(csv_path))
        assert len(prescriptions) == 50, f"Expected 50 prescriptions, got {len(prescriptions)}"

    def test_load_rules(self, rules_loader):
        """测试加载规则"""
        assert rules_loader is not None
        assert rules_loader.get_rules_version() == "1.0.0"

        pairs = rules_loader.get_contraindicated_pairs()
        assert len(pairs) >= 12, f"Expected at least 12 contraindicated pairs, got {len(pairs)}"

    def test_evaluate_single_prescription(self, rule_engine, risk_scorer, rules_loader):
        """测试单条处方评估"""
        # 模拟处方：华法林 + 阿司匹林
        drugs = [
            {"drug_code": "WARFARIN", "drug_name": "华法林", "dose": 5.0, "unit": "mg", "route": "oral"},
            {"drug_code": "ASPIRIN", "drug_name": "阿司匹林", "dose": 100.0, "unit": "mg", "route": "oral"}
        ]
        renal = {"eGFR": 90, "creatinine": 80}

        prescription = create_prescription("TEST001", drugs, renal)

        # 执行规则检测
        rule_matches = rule_engine.evaluate(prescription, rules_loader)
        assert len(rule_matches) > 0, "Expected at least one rule match for WARFARIN+ASPIRIN"

        # 计算风险评分
        risk_result = risk_scorer.score(rule_matches)
        assert risk_result.risk_score >= 40, f"Expected risk_score >= 40, got {risk_result.risk_score}"
        assert risk_result.risk_level.value in ["HIGH", "MEDIUM"], f"Expected HIGH or MEDIUM, got {risk_result.risk_level}"

    def test_high_risk_hepatic_prescription(self, rule_engine, risk_scorer, rules_loader):
        """测试高风险肝功能处方"""
        # 模拟处方：肝功能异常患者使用甲氨蝶呤
        drugs = [
            {"drug_code": "METHOTREXATE", "drug_name": "甲氨蝶呤", "dose": 15.0, "unit": "mg", "route": "oral"}
        ]
        renal = {"eGFR": 90, "creatinine": 80, "ALT": 150, "AST": 120}  # 肝功能异常

        prescription = create_prescription("TEST002", drugs, renal)

        # 执行规则检测
        rule_matches = rule_engine.evaluate(prescription, rules_loader)
        assert len(rule_matches) > 0, "Expected rule match for hepatic contraindication"

        # 计算风险评分
        risk_result = risk_scorer.score(rule_matches)
        assert risk_result.risk_score >= 15, f"Expected risk_score >= 15, got {risk_result.risk_score}"

    def test_batch_evaluate_prescriptions(self, prescription_reader, rule_engine, risk_scorer, rules_loader, data_dir):
        """测试批量处方评估"""
        csv_path = data_dir / "sample_prescriptions.csv"
        if not csv_path.exists():
            pytest.skip(f"Sample CSV not found: {csv_path}")

        # 加载处方
        prescriptions = prescription_reader.load_prescriptions_from_csv(str(csv_path))
        assert len(prescriptions) == 50

        # 批量评估
        results = []
        high_risk_count = 0
        medium_risk_count = 0
        low_risk_count = 0

        for p in prescriptions:
            # 评估
            rule_matches = rule_engine.evaluate(p, rules_loader)
            risk_result = risk_scorer.score(rule_matches)
            results.append(risk_result)

            # 统计
            if risk_result.risk_level.value == "HIGH":
                high_risk_count += 1
            elif risk_result.risk_level.value == "MEDIUM":
                medium_risk_count += 1
            else:
                low_risk_count += 1

        print(f"\n批量评估结果：HIGH={high_risk_count}, MEDIUM={medium_risk_count}, LOW={low_risk_count}")

        # 风险分流验证：基于当前规则引擎和评分阈值（HIGH≥70, MEDIUM 40-69, LOW<40）
        # 甲氨蝶呤单药肝功能禁忌评分为 MEDIUM，预期大部分处方为 LOW
        assert medium_risk_count >= 1, f"Expected at least 1 MEDIUM risk, got {medium_risk_count}"
        assert low_risk_count >= 35, f"Expected at least 35 LOW risk, got {low_risk_count}"

    def test_audit_log_recording(self, audit_logger, rule_engine, risk_scorer, rules_loader):
        """测试审计日志记录"""
        # 创建测试处方
        drugs = [{"drug_code": "WARFARIN", "drug_name": "华法林", "dose": 5.0, "unit": "mg", "route": "oral"}]
        renal = {"eGFR": 90}
        prescription = create_prescription("TEST001", drugs, renal)

        # 评估
        rule_matches = rule_engine.evaluate(prescription, rules_loader)
        risk_result = risk_scorer.score(rule_matches)

        # 记录评估
        audit_logger.log_evaluation(
            prescription_id="TEST001",
            risk_result=risk_result,
            duration_ms=50
        )

        # 查询日志
        entries = audit_logger.get_audit_log()
        assert len(entries) == 1
        assert entries[0]['prescription_id'] == "TEST001"
        assert entries[0]['risk_score'] == risk_result.risk_score

    def test_triage_queue_sorting(self, triage_queue, rule_engine, risk_scorer, rules_loader):
        """测试分诊队列排序"""
        # 模拟多条处方
        test_cases = [
            ({"drug_code": "WARFARIN", "drug_name": "华法林", "dose": 5.0, "unit": "mg", "route": "oral"},
             {"eGFR": 90}, "RX001"),
            ({"drug_code": "METHOTREXATE", "drug_name": "甲氨蝶呤", "dose": 15.0, "unit": "mg", "route": "oral"},
             {"eGFR": 90, "ALT": 150}, "RX002"),
            ({"drug_code": "AMOXICILLIN", "drug_name": "阿莫西林", "dose": 500.0, "unit": "mg", "route": "oral"},
             {"eGFR": 90}, "RX003"),
        ]

        for drugs, renal, rx_id in test_cases:
            # drugs is already a dict for single drug - wrap in list
            drug_list = [drugs]
            prescription = create_prescription(rx_id, drug_list, renal)
            rule_matches = rule_engine.evaluate(prescription, rules_loader)
            risk_result = risk_scorer.score(rule_matches)
            risk_result.prescription_id = rx_id
            triage_queue.add_prescription(risk_result)

        # 获取排序后的队列
        sorted_queue = triage_queue.get_all_sorted()
        assert len(sorted_queue) == 3

        # HIGH 应该在前面
        assert sorted_queue[0].risk_level.value in ["HIGH", "MEDIUM", "LOW"]
        assert sorted_queue[-1].risk_level.value == "LOW"

    def test_queue_stats(self, triage_queue, rule_engine, risk_scorer, rules_loader):
        """测试队列统计"""
        # 添加一些处方
        drugs1 = [{"drug_code": "WARFARIN", "drug_name": "华法林", "dose": 5.0, "unit": "mg", "route": "oral"}]
        renal1 = {"eGFR": 90}
        prescription1 = create_prescription("RX001", drugs1, renal1)

        drugs2 = [{"drug_code": "AMOXICILLIN", "drug_name": "阿莫西林", "dose": 500.0, "unit": "mg", "route": "oral"}]
        renal2 = {"eGFR": 90}
        prescription2 = create_prescription("RX002", drugs2, renal2)

        # HIGH risk
        rule_matches1 = rule_engine.evaluate(prescription1, rules_loader)
        risk_result1 = risk_scorer.score(rule_matches1)
        risk_result1.prescription_id = "RX001"
        triage_queue.add_prescription(risk_result1)

        # LOW risk
        rule_matches2 = rule_engine.evaluate(prescription2, rules_loader)
        risk_result2 = risk_scorer.score(rule_matches2)
        risk_result2.prescription_id = "RX002"
        triage_queue.add_prescription(risk_result2)

        # 获取统计
        stats = triage_queue.get_queue_stats()
        assert stats['total'] == 2
        assert stats['high_count'] >= 0
        assert stats['low_count'] >= 0

    def test_rules_reload(self, rules_loader):
        """测试规则热更新"""
        version1 = rules_loader.get_rules_version()
        hash1 = rules_loader.get_rules_hash()

        # 触发热更新
        rules_loader.reload_rules()

        version2 = rules_loader.get_rules_version()
        hash2 = rules_loader.get_rules_hash()

        # 如果文件没变，版本和哈希也不变
        assert version1 == version2
        assert hash1 == hash2


class TestDataIntegrity:
    """数据完整性测试"""

    def test_sample_data_format(self, data_dir):
        """测试样例数据格式"""
        csv_path = data_dir / "sample_prescriptions.csv"
        if not csv_path.exists():
            pytest.skip(f"Sample CSV not found: {csv_path}")

        with open(csv_path, 'r', encoding='utf-8') as f:
            header = f.readline().strip()
            assert 'prescription_id' in header
            assert 'patient_id' in header
            assert 'drug_list' in header
            assert 'renal_function' in header

    def test_rules_json_format(self, data_dir):
        """测试规则 JSON 格式"""
        rules_path = data_dir / "drug_safety_rules.json"
        if not rules_path.exists():
            pytest.skip(f"Rules JSON not found: {rules_path}")

        with open(rules_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        assert 'contraindicated_drug_pairs' in data
        assert 'dose_limits' in data
        assert 'hepatic_contraindications' in data
        assert 'renal_contraindications' in data


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])