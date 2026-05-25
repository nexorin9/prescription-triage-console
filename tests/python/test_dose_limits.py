"""
剂量超标检测规则测试
"""

import pytest
import sys
import os
import json
import tempfile

# 添加 src/python 到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src', 'python'))

from data_models import DrugItem, Prescription, RenalFunction, RuleMatch
from rules_loader import RulesLoader
from rule_engine import DoseLimitRule


@pytest.fixture
def rules_loader_with_dose_limits():
    """创建带有剂量限制规则的加载器"""
    rules_data = {
        "rule_version": "1.0.0",
        "updated_at": "2024-01-01",
        "description": "药品安全规则",
        "contraindicated_drug_pairs": [],
        "dose_limits": {
            "WARFARIN": {
                "max_single_dose_mg": 10.0,
                "max_daily_dose_mg": 15.0,
                "unit": "mg",
                "route": "口服"
            },
            "METHOTREXATE": {
                "max_single_dose_mg": 2.5,
                "max_daily_dose_mg": 5.0,
                "unit": "mg",
                "route": "口服"
            },
            "DIGOXIN": {
                "max_single_dose_mg": 0.25,
                "max_daily_dose_mg": 0.5,
                "unit": "mg",
                "route": "口服"
            }
        },
        "hepatic_contraindications": [],
        "renal_contraindications": [],
        "severity_weights": {"HIGH": 40, "MEDIUM": 20, "LOW": 10}
    }

    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
        json.dump(rules_data, f)
        temp_path = f.name

    loader = RulesLoader(temp_path)
    yield loader

    os.unlink(temp_path)


@pytest.fixture
def dose_rule():
    """创建剂量规则实例"""
    return DoseLimitRule()


class TestDoseLimitRule:
    """剂量超标检测规则测试"""

    def test_normal_dose_no_match(self, dose_rule, rules_loader_with_dose_limits):
        """正常剂量不触发规则"""
        prescription = Prescription(
            prescription_id="RX001",
            patient_id="P001",
            drug_list=[
                DrugItem(drug_code="WARFARIN", drug_name="华法林", dose=5.0, unit="mg", route="口服")
            ],
            renal_function=RenalFunction(eGFR=90.0),
            create_time="2024-01-01T10:00:00"
        )

        matches = dose_rule.check_dose_limits(prescription, rules_loader_with_dose_limits)
        assert len(matches) == 0

    def test_single_dose_exceeded(self, dose_rule, rules_loader_with_dose_limits):
        """单次剂量超标"""
        prescription = Prescription(
            prescription_id="RX002",
            patient_id="P001",
            drug_list=[
                DrugItem(drug_code="WARFARIN", drug_name="华法林", dose=15.0, unit="mg", route="口服")
            ],
            renal_function=RenalFunction(eGFR=90.0),
            create_time="2024-01-01T10:00:00"
        )

        matches = dose_rule.check_dose_limits(prescription, rules_loader_with_dose_limits)
        assert len(matches) == 1
        assert matches[0].rule_type == "dose_exceeded"
        assert matches[0].severity == "HIGH"
        assert matches[0].matched_drugs == ["WARFARIN"]
        assert "超出" in matches[0].description

    def test_multiple_drugs_one_exceeded(self, dose_rule, rules_loader_with_dose_limits):
        """多药联用，只有一个超标"""
        prescription = Prescription(
            prescription_id="RX003",
            patient_id="P001",
            drug_list=[
                DrugItem(drug_code="WARFARIN", drug_name="华法林", dose=5.0, unit="mg", route="口服"),
                DrugItem(drug_code="METHOTREXATE", drug_name="甲氨蝶呤", dose=10.0, unit="mg", route="口服")
            ],
            renal_function=RenalFunction(eGFR=90.0),
            create_time="2024-01-01T10:00:00"
        )

        matches = dose_rule.check_dose_limits(prescription, rules_loader_with_dose_limits)
        # 只应匹配甲氨蝶呤超量（10mg > 2.5mg max）
        assert len(matches) == 1
        assert matches[0].matched_drugs == ["METHOTREXATE"]

    def test_digoxin_dose_exceeded(self, dose_rule, rules_loader_with_dose_limits):
        """地高辛剂量超标"""
        prescription = Prescription(
            prescription_id="RX004",
            patient_id="P001",
            drug_list=[
                DrugItem(drug_code="DIGOXIN", drug_name="地高辛", dose=0.5, unit="mg", route="口服")
            ],
            renal_function=RenalFunction(eGFR=90.0),
            create_time="2024-01-01T10:00:00"
        )

        matches = dose_rule.check_dose_limits(prescription, rules_loader_with_dose_limits)
        assert len(matches) == 1
        assert matches[0].rule_type == "dose_exceeded"
        assert matches[0].matched_drugs == ["DIGOXIN"]

    def test_drug_not_in_limits(self, dose_rule, rules_loader_with_dose_limits):
        """药物不在剂量限制列表中"""
        prescription = Prescription(
            prescription_id="RX005",
            patient_id="P001",
            drug_list=[
                DrugItem(drug_code="ASPIRIN", drug_name="阿司匹林", dose=100.0, unit="mg", route="口服")
            ],
            renal_function=RenalFunction(eGFR=90.0),
            create_time="2024-01-01T10:00:00"
        )

        matches = dose_rule.check_dose_limits(prescription, rules_loader_with_dose_limits)
        assert len(matches) == 0

    def test_empty_prescription(self, dose_rule, rules_loader_with_dose_limits):
        """空处方"""
        prescription = Prescription(
            prescription_id="RX006",
            patient_id="P001",
            drug_list=[],
            renal_function=RenalFunction(eGFR=90.0),
            create_time="2024-01-01T10:00:00"
        )

        matches = dose_rule.check_dose_limits(prescription, rules_loader_with_dose_limits)
        assert len(matches) == 0

    def test_exactly_at_limit(self, dose_rule, rules_loader_with_dose_limits):
        """剂量恰好在上限，不应触发"""
        prescription = Prescription(
            prescription_id="RX007",
            patient_id="P001",
            drug_list=[
                DrugItem(drug_code="WARFARIN", drug_name="华法林", dose=10.0, unit="mg", route="口服")
            ],
            renal_function=RenalFunction(eGFR=90.0),
            create_time="2024-01-01T10:00:00"
        )

        matches = dose_rule.check_dose_limits(prescription, rules_loader_with_dose_limits)
        assert len(matches) == 0

    def test_compare_with_limits_helper(self, dose_rule, rules_loader_with_dose_limits):
        """测试辅助方法 _compare_with_limits"""
        drug = DrugItem(drug_code="WARFARIN", drug_name="华法林", dose=15.0, unit="mg", route="口服")
        limit = rules_loader_with_dose_limits.get_dose_limits()["WARFARIN"]

        match = dose_rule._compare_with_limits(drug, limit)
        assert match is not None
        assert match.rule_type == "dose_exceeded"
        assert "超出" in match.description
        assert "5.00" in match.description  # 15 - 10 = 5

    def test_multiple_drugs_both_exceeded(self, dose_rule, rules_loader_with_dose_limits):
        """多药联用，两个都超标"""
        prescription = Prescription(
            prescription_id="RX008",
            patient_id="P001",
            drug_list=[
                DrugItem(drug_code="WARFARIN", drug_name="华法林", dose=15.0, unit="mg", route="口服"),
                DrugItem(drug_code="DIGOXIN", drug_name="地高辛", dose=0.5, unit="mg", route="口服")
            ],
            renal_function=RenalFunction(eGFR=90.0),
            create_time="2024-01-01T10:00:00"
        )

        matches = dose_rule.check_dose_limits(prescription, rules_loader_with_dose_limits)
        assert len(matches) == 2
        drug_codes = [m.matched_drugs[0] for m in matches]
        assert "WARFARIN" in drug_codes
        assert "DIGOXIN" in drug_codes

    def test_empty_dose_limits(self):
        """空剂量限制表"""
        rules_loader = RulesLoader()
        dose_rule = DoseLimitRule()

        prescription = Prescription(
            prescription_id="RX009",
            patient_id="P001",
            drug_list=[
                DrugItem(drug_code="WARFARIN", drug_name="华法林", dose=15.0, unit="mg", route="口服")
            ],
            renal_function=RenalFunction(eGFR=90.0),
            create_time="2024-01-01T10:00:00"
        )

        matches = dose_rule.check_dose_limits(prescription, rules_loader)
        assert len(matches) == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])