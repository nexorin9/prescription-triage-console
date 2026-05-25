"""
测试规则配置加载器
"""

import pytest
import json
import os
import tempfile
from rules_loader import RulesLoader, DrugSafetyRules


@pytest.fixture
def sample_rules_data():
    """示例规则数据"""
    return {
        "rule_version": "1.0.0",
        "updated_at": "2026-05-25",
        "description": "测试规则库",
        "contraindicated_drug_pairs": [
            {
                "rule_id": "CAP001",
                "drug_codes": ["WARFARIN", "ASPIRIN"],
                "description": "华法林与阿司匹林联用增加出血风险",
                "severity": "HIGH",
                "condition": "两药同时存在于处方中即为禁忌",
                "clinical_evidence": "测试证据"
            }
        ],
        "dose_limits": {
            "WARFARIN": {
                "max_single_dose_mg": 10,
                "max_daily_dose_mg": 10,
                "unit": "mg",
                "route": "oral",
                "monitoring": "INR须定期监测"
            }
        },
        "hepatic_contraindications": [
            {
                "rule_id": "HEP001",
                "drug_codes": ["METHOTREXATE"],
                "condition": "肝功能异常",
                "threshold": {"ALT": 3, "AST": 3},
                "severity": "HIGH",
                "description": "甲氨蝶呤禁用于肝功能损害"
            }
        ],
        "renal_contraindications": [
            {
                "rule_id": "REN001",
                "drug_codes": ["METFORMIN"],
                "condition": "肾功能损害",
                "threshold": {"eGFR": 30},
                "severity": "HIGH",
                "description": "二甲双胍禁用于重度肾功能损害"
            }
        ],
        "severity_weights": {
            "HIGH": 40,
            "MEDIUM": 20,
            "LOW": 10
        }
    }


@pytest.fixture
def temp_rules_file(sample_rules_data):
    """创建临时规则文件"""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
        json.dump(sample_rules_data, f, ensure_ascii=False, indent=2)
        temp_path = f.name
    yield temp_path
    os.unlink(temp_path)


class TestRulesLoader:
    """测试规则加载器"""

    def test_load_rules(self, temp_rules_file):
        """测试加载规则"""
        loader = RulesLoader(temp_rules_file)
        rules = loader.rules

        assert rules is not None
        assert rules.rule_version == "1.0.0"
        assert rules.description == "测试规则库"

    def test_get_contraindicated_pairs(self, temp_rules_file):
        """测试获取禁忌联用药对"""
        loader = RulesLoader(temp_rules_file)
        pairs = loader.get_contraindicated_pairs()

        assert len(pairs) == 1
        rule_id, drug_codes, severity = pairs[0]
        assert rule_id == "CAP001"
        assert drug_codes == ["WARFARIN", "ASPIRIN"]
        assert severity == "HIGH"

    def test_get_dose_limits(self, temp_rules_file):
        """测试获取剂量上限"""
        loader = RulesLoader(temp_rules_file)
        limits = loader.get_dose_limits()

        assert "WARFARIN" in limits
        assert limits["WARFARIN"].max_single_dose_mg == 10
        assert limits["WARFARIN"].max_daily_dose_mg == 10

    def test_get_hepatic_contraindications(self, temp_rules_file):
        """测试获取肝功能禁忌规则"""
        loader = RulesLoader(temp_rules_file)
        hepatic_rules = loader.get_hepatic_contraindications()

        assert len(hepatic_rules) == 1
        rule = hepatic_rules[0]
        assert rule.rule_id == "HEP001"
        assert "METHOTREXATE" in rule.drug_codes
        assert rule.severity == "HIGH"

    def test_get_renal_contraindications(self, temp_rules_file):
        """测试获取肾功能禁忌规则"""
        loader = RulesLoader(temp_rules_file)
        renal_rules = loader.get_renal_contraindications()

        assert len(renal_rules) == 1
        rule = renal_rules[0]
        assert rule.rule_id == "REN001"
        assert "METFORMIN" in rule.drug_codes
        assert rule.severity == "HIGH"

    def test_get_severity_weights(self, temp_rules_file):
        """测试获取严重度权重"""
        loader = RulesLoader(temp_rules_file)
        weights = loader.get_severity_weights()

        assert weights["HIGH"] == 40
        assert weights["MEDIUM"] == 20
        assert weights["LOW"] == 10

    def test_get_rules_version(self, temp_rules_file):
        """测试获取规则版本"""
        loader = RulesLoader(temp_rules_file)
        assert loader.get_rules_version() == "1.0.0"

    def test_get_rules_hash(self, temp_rules_file):
        """测试获取规则哈希"""
        loader = RulesLoader(temp_rules_file)
        hash1 = loader.get_rules_hash()
        assert hash1 != ""

        # 再次获取应该返回相同哈希
        hash2 = loader.get_rules_hash()
        assert hash1 == hash2

    def test_file_not_found(self):
        """测试文件不存在时的错误处理"""
        with pytest.raises(FileNotFoundError):
            RulesLoader("/nonexistent/path/rules.json")

    def test_reload_rules(self, temp_rules_file, sample_rules_data):
        """测试热更新"""
        loader = RulesLoader(temp_rules_file)
        original_hash = loader.get_rules_hash()

        # 修改文件
        sample_rules_data["rule_version"] = "1.0.1"
        with open(temp_rules_file, 'w', encoding='utf-8') as f:
            json.dump(sample_rules_data, f, ensure_ascii=False, indent=2)

        # 重新加载
        reloaded = loader.reload_rules()
        assert reloaded.rule_version == "1.0.1"
        new_hash = loader.get_rules_hash()
        assert new_hash != original_hash

    def test_drug_safety_rules_from_dict(self, sample_rules_data):
        """测试从字典创建 DrugSafetyRules"""
        rules = DrugSafetyRules.from_dict(sample_rules_data)

        assert rules.rule_version == "1.0.0"
        assert len(rules.contraindicated_pairs) == 1
        assert len(rules.dose_limits) == 1
        assert len(rules.hepatic_contraindications) == 1
        assert len(rules.renal_contraindications) == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])