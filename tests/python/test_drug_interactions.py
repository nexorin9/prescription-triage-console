"""
禁忌联用检测规则单元测试
测试禁忌药对检测：华法林+阿司匹林、ACEI+ARB、甲氨蝶呤+NSAID 等
"""

import sys
import os
import tempfile
import json

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src', 'python'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src', 'python'))

from data_models import Prescription, DrugItem, RenalFunction
from rules_loader import RulesLoader
from rule_engine import DrugInteractionRule


def create_test_rules_file() -> str:
    """创建临时规则文件用于测试"""
    rules = {
        "rule_version": "1.0.0",
        "updated_at": "2026-05-25",
        "description": "Test drug safety rules",
        "contraindicated_drug_pairs": [
            {
                "rule_id": "CAP001",
                "drug_codes": ["WARFARIN", "ASPIRIN"],
                "description": "华法林与阿司匹林联用增加出血风险",
                "severity": "HIGH",
                "condition": "两药同时存在于处方中即为禁忌"
            },
            {
                "rule_id": "CAP002",
                "drug_codes": ["ACEI", "ARB"],
                "description": "ACEI与ARB联用可能增加低血压和肾功能损害风险",
                "severity": "HIGH",
                "condition": "两药同时存在于处方中即为禁忌"
            },
            {
                "rule_id": "CAP003",
                "drug_codes": ["METHOTREXATE", "NSAID"],
                "description": "甲氨蝶呤与非甾体抗炎药联用增加甲氨蝶呤毒性",
                "severity": "HIGH",
                "condition": "两药同时存在于处方中即为禁忌"
            },
            {
                "rule_id": "CAP004",
                "drug_codes": ["DIGOXIN", "AMIODARONE"],
                "description": "地高辛与胺碘酮联用增加地高辛毒性",
                "severity": "HIGH",
                "condition": "两药同时存在于处方中即为禁忌"
            },
            {
                "rule_id": "CAP006",
                "drug_codes": ["CLOPIDOGREL", "OMEPRAZOLE"],
                "description": "氯吡格雷与奥美拉唑联用降低抗血小板效果",
                "severity": "MEDIUM",
                "condition": "两药同时存在于处方中即为禁忌"
            }
        ],
        "dose_limits": {
            "WARFARIN": {"max_single_dose_mg": 10, "max_daily_dose_mg": 10, "unit": "mg", "route": "oral"}
        },
        "hepatic_contraindications": [],
        "renal_contraindications": [],
        "severity_weights": {"HIGH": 40, "MEDIUM": 20, "LOW": 10}
    }

    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
        json.dump(rules, f)
        return f.name


def test_warfarin_aspirin_contraindicated():
    """测试华法林+阿司匹林禁忌联用"""
    rules_file = create_test_rules_file()
    try:
        loader = RulesLoader(rules_file)
        rule = DrugInteractionRule()

        drugs = [
            DrugItem(drug_code='WARFARIN', drug_name='华法林', dose=5, unit='mg', route='oral'),
            DrugItem(drug_code='ASPIRIN', drug_name='阿司匹林', dose=100, unit='mg', route='oral')
        ]
        prescription = Prescription(
            prescription_id='RX001',
            patient_id='P001',
            drug_list=drugs,
            renal_function=RenalFunction(eGFR=90),
            create_time='2026-05-25T10:00:00'
        )

        matches = rule.check_interactions(prescription, loader)

        assert len(matches) == 1, f"Expected 1 match, got {len(matches)}"
        assert matches[0].rule_id == 'CAP001', f"Expected CAP001, got {matches[0].rule_id}"
        assert matches[0].severity == 'HIGH', f"Expected HIGH severity, got {matches[0].severity}"
        assert 'WARFARIN' in matches[0].matched_drugs
        assert 'ASPIRIN' in matches[0].matched_drugs
        print("test_warfarin_aspirin_contraindicated: PASS")
    finally:
        os.unlink(rules_file)


def test_acei_arb_contraindicated():
    """测试ACEI+ARB禁忌联用"""
    rules_file = create_test_rules_file()
    try:
        loader = RulesLoader(rules_file)
        rule = DrugInteractionRule()

        drugs = [
            DrugItem(drug_code='ACEI', drug_name='卡托普利', dose=25, unit='mg', route='oral'),
            DrugItem(drug_code='ARB', drug_name='氯沙坦', dose=50, unit='mg', route='oral')
        ]
        prescription = Prescription(
            prescription_id='RX002',
            patient_id='P002',
            drug_list=drugs,
            renal_function=RenalFunction(eGFR=90),
            create_time='2026-05-25T10:00:00'
        )

        matches = rule.check_interactions(prescription, loader)

        assert len(matches) == 1, f"Expected 1 match, got {len(matches)}"
        assert matches[0].rule_id == 'CAP002', f"Expected CAP002, got {matches[0].rule_id}"
        print("test_acei_arb_contraindicated: PASS")
    finally:
        os.unlink(rules_file)


def test_methotrexate_nsaid_contraindicated():
    """测试甲氨蝶呤+NSAID禁忌联用"""
    rules_file = create_test_rules_file()
    try:
        loader = RulesLoader(rules_file)
        rule = DrugInteractionRule()

        drugs = [
            DrugItem(drug_code='METHOTREXATE', drug_name='甲氨蝶呤', dose=10, unit='mg', route='oral'),
            DrugItem(drug_code='NSAID', drug_name='布洛芬', dose=400, unit='mg', route='oral')
        ]
        prescription = Prescription(
            prescription_id='RX003',
            patient_id='P003',
            drug_list=drugs,
            renal_function=RenalFunction(eGFR=90),
            create_time='2026-05-25T10:00:00'
        )

        matches = rule.check_interactions(prescription, loader)

        assert len(matches) == 1, f"Expected 1 match, got {len(matches)}"
        assert matches[0].rule_id == 'CAP003', f"Expected CAP003, got {matches[0].rule_id}"
        print("test_methotrexate_nsaid_contraindicated: PASS")
    finally:
        os.unlink(rules_file)


def test_no_contraindicated_pairs():
    """测试无非禁忌联用的处方"""
    rules_file = create_test_rules_file()
    try:
        loader = RulesLoader(rules_file)
        rule = DrugInteractionRule()

        # 使用两个没有配对禁忌的药
        drugs = [
            DrugItem(drug_code='METFORMIN', drug_name='二甲双胍', dose=500, unit='mg', route='oral'),
            DrugItem(drug_code='ASPIRIN', drug_name='阿司匹林', dose=100, unit='mg', route='oral')
        ]
        prescription = Prescription(
            prescription_id='RX004',
            patient_id='P004',
            drug_list=drugs,
            renal_function=RenalFunction(eGFR=90),
            create_time='2026-05-25T10:00:00'
        )

        matches = rule.check_interactions(prescription, loader)

        assert len(matches) == 0, f"Expected 0 matches, got {len(matches)}"
        print("test_no_contraindicated_pairs: PASS")
    finally:
        os.unlink(rules_file)


def test_multiple_contraindicated_pairs():
    """测试处方中有多个禁忌联用药对"""
    rules_file = create_test_rules_file()
    try:
        loader = RulesLoader(rules_file)
        rule = DrugInteractionRule()

        # 处方同时包含华法林+阿司匹林和ACEI+ARB
        drugs = [
            DrugItem(drug_code='WARFARIN', drug_name='华法林', dose=5, unit='mg', route='oral'),
            DrugItem(drug_code='ASPIRIN', drug_name='阿司匹林', dose=100, unit='mg', route='oral'),
            DrugItem(drug_code='ACEI', drug_name='卡托普利', dose=25, unit='mg', route='oral'),
            DrugItem(drug_code='ARB', drug_name='氯沙坦', dose=50, unit='mg', route='oral')
        ]
        prescription = Prescription(
            prescription_id='RX005',
            patient_id='P005',
            drug_list=drugs,
            renal_function=RenalFunction(eGFR=90),
            create_time='2026-05-25T10:00:00'
        )

        matches = rule.check_interactions(prescription, loader)

        assert len(matches) == 2, f"Expected 2 matches, got {len(matches)}"
        rule_ids = [m.rule_id for m in matches]
        assert 'CAP001' in rule_ids, "Expected CAP001 in matches"
        assert 'CAP002' in rule_ids, "Expected CAP002 in matches"
        print("test_multiple_contraindicated_pairs: PASS")
    finally:
        os.unlink(rules_file)


def test_single_drug_no_interaction():
    """测试只有单个药物时无非禁忌联用"""
    rules_file = create_test_rules_file()
    try:
        loader = RulesLoader(rules_file)
        rule = DrugInteractionRule()

        drugs = [
            DrugItem(drug_code='WARFARIN', drug_name='华法林', dose=5, unit='mg', route='oral')
        ]
        prescription = Prescription(
            prescription_id='RX006',
            patient_id='P006',
            drug_list=drugs,
            renal_function=RenalFunction(eGFR=90),
            create_time='2026-05-25T10:00:00'
        )

        matches = rule.check_interactions(prescription, loader)

        assert len(matches) == 0, f"Expected 0 matches, got {len(matches)}"
        print("test_single_drug_no_interaction: PASS")
    finally:
        os.unlink(rules_file)


def test_digoxin_amiodarone_contraindicated():
    """测试地高辛+胺碘酮禁忌联用"""
    rules_file = create_test_rules_file()
    try:
        loader = RulesLoader(rules_file)
        rule = DrugInteractionRule()

        drugs = [
            DrugItem(drug_code='DIGOXIN', drug_name='地高辛', dose=0.25, unit='mg', route='oral'),
            DrugItem(drug_code='AMIODARONE', drug_name='胺碘酮', dose=200, unit='mg', route='oral')
        ]
        prescription = Prescription(
            prescription_id='RX007',
            patient_id='P007',
            drug_list=drugs,
            renal_function=RenalFunction(eGFR=90),
            create_time='2026-05-25T10:00:00'
        )

        matches = rule.check_interactions(prescription, loader)

        assert len(matches) == 1, f"Expected 1 match, got {len(matches)}"
        assert matches[0].rule_id == 'CAP004', f"Expected CAP004, got {matches[0].rule_id}"
        print("test_digoxin_amiodarone_contraindicated: PASS")
    finally:
        os.unlink(rules_file)


def test_clopidogrel_omeprazole_medium_severity():
    """测试氯吡格雷+奥美拉唑（中等严重度）"""
    rules_file = create_test_rules_file()
    try:
        loader = RulesLoader(rules_file)
        rule = DrugInteractionRule()

        drugs = [
            DrugItem(drug_code='CLOPIDOGREL', drug_name='氯吡格雷', dose=75, unit='mg', route='oral'),
            DrugItem(drug_code='OMEPRAZOLE', drug_name='奥美拉唑', dose=20, unit='mg', route='oral')
        ]
        prescription = Prescription(
            prescription_id='RX008',
            patient_id='P008',
            drug_list=drugs,
            renal_function=RenalFunction(eGFR=90),
            create_time='2026-05-25T10:00:00'
        )

        matches = rule.check_interactions(prescription, loader)

        assert len(matches) == 1, f"Expected 1 match, got {len(matches)}"
        assert matches[0].rule_id == 'CAP006', f"Expected CAP006, got {matches[0].rule_id}"
        assert matches[0].severity == 'MEDIUM', f"Expected MEDIUM severity, got {matches[0].severity}"
        print("test_clopidogrel_omeprazole_medium_severity: PASS")
    finally:
        os.unlink(rules_file)


def test_rule_match_fields():
    """测试 RuleMatch 各字段是否正确填充"""
    rules_file = create_test_rules_file()
    try:
        loader = RulesLoader(rules_file)
        rule = DrugInteractionRule()

        drugs = [
            DrugItem(drug_code='WARFARIN', drug_name='华法林', dose=5, unit='mg', route='oral'),
            DrugItem(drug_code='ASPIRIN', drug_name='阿司匹林', dose=100, unit='mg', route='oral')
        ]
        prescription = Prescription(
            prescription_id='RX009',
            patient_id='P009',
            drug_list=drugs,
            renal_function=RenalFunction(eGFR=90),
            create_time='2026-05-25T10:00:00'
        )

        matches = rule.check_interactions(prescription, loader)

        assert len(matches) == 1
        match = matches[0]
        assert match.rule_type == 'contraindicated', f"Expected rule_type 'contraindicated', got {match.rule_type}"
        assert match.severity == 'HIGH', f"Expected severity 'HIGH', got {match.severity}"
        assert len(match.matched_drugs) == 2, f"Expected 2 matched drugs, got {len(match.matched_drugs)}"
        assert match.description is not None and match.description != '', "Description should not be empty"
        print("test_rule_match_fields: PASS")
    finally:
        os.unlink(rules_file)


if __name__ == '__main__':
    test_warfarin_aspirin_contraindicated()
    test_acei_arb_contraindicated()
    test_methotrexate_nsaid_contraindicated()
    test_no_contraindicated_pairs()
    test_multiple_contraindicated_pairs()
    test_single_drug_no_interaction()
    test_digoxin_amiodarone_contraindicated()
    test_clopidogrel_omeprazole_medium_severity()
    test_rule_match_fields()
    print("\nAll tests passed!")