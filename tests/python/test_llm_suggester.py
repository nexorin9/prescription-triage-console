"""
LLM 审核建议生成器单元测试
"""

import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src', 'python'))

from llm_suggester import LLMSuggester, create_llm_suggester
from data_models import (
    RiskResult, RiskLevel, RiskFactor, RuleMatch,
    TriageResult, PushStatus, DrugItem, RenalFunction, Prescription
)


def create_test_risk_result(
    prescription_id: str = "RX001",
    risk_level: RiskLevel = RiskLevel.HIGH,
    risk_score: int = 75,
    factors: list = None,
    matched_rules: list = None
) -> RiskResult:
    """创建测试用 RiskResult"""
    if factors is None:
        factors = [RiskFactor.CONTRAINDICATED, RiskFactor.HEPATIC]
    if matched_rules is None:
        matched_rules = [
            RuleMatch(
                rule_id="CAP001",
                rule_type="contraindicated",
                severity="HIGH",
                matched_drugs=["WARFARIN", "ASPIRIN"],
                description="华法林与阿司匹林联用增加出血风险"
            )
        ]

    return RiskResult(
        prescription_id=prescription_id,
        risk_score=risk_score,
        risk_level=risk_level,
        factors=factors,
        matched_rules=matched_rules,
        triage_result=TriageResult.HIGH,
        push_status=PushStatus.PENDING
    )


class TestLLMSuggester:
    """LLMSuggester 单元测试"""

    def test_init_default(self):
        """测试默认初始化"""
        suggester = LLMSuggester()
        assert suggester.api_base == "https://api.openai.com/v1"

    def test_init_custom_api_base(self):
        """测试自定义 API 基础URL"""
        suggester = LLMSuggester(api_base="https://api.example.com/v1")
        assert suggester.api_base == "https://api.example.com/v1"

    def test_generate_suggestion_no_api_key(self):
        """测试无 API 密钥时返回默认建议"""
        suggester = LLMSuggester()

        # 确保没有 API 密钥
        os.environ.pop("OPENAI_API_KEY", None)

        risk_result = create_test_risk_result(risk_level=RiskLevel.HIGH)
        suggestion = suggester.generate_suggestion(risk_result)

        assert suggestion is not None
        assert isinstance(suggestion, str)
        assert len(suggestion) > 0
        # 应包含默认建议中的关键词
        assert "高风险" in suggestion or "审核" in suggestion

    def test_generate_suggestion_with_invalid_key(self):
        """测试使用无效密钥时返回默认建议"""
        suggester = LLMSuggester()
        risk_result = create_test_risk_result(risk_level=RiskLevel.MEDIUM)

        suggestion = suggester.generate_suggestion(
            risk_result,
            api_key="invalid-key"
        )

        assert suggestion is not None
        assert isinstance(suggestion, str)
        assert len(suggestion) > 0

    def test_generate_suggestion_high_risk(self):
        """测试高风险处方建议"""
        suggester = LLMSuggester()
        risk_result = create_test_risk_result(
            risk_level=RiskLevel.HIGH,
            risk_score=85
        )

        suggestion = suggester.generate_suggestion(risk_result)

        assert suggestion is not None
        assert isinstance(suggestion, str)
        assert "高风险" in suggestion or "优先" in suggestion

    def test_generate_suggestion_medium_risk(self):
        """测试中风险处方建议"""
        suggester = LLMSuggester()
        risk_result = create_test_risk_result(
            risk_level=RiskLevel.MEDIUM,
            risk_score=55,
            factors=[RiskFactor.DOSE_EXCEEDED],
            matched_rules=[
                RuleMatch(
                    rule_id="DL001",
                    rule_type="dose_exceeded",
                    severity="MEDIUM",
                    matched_drugs=["METHOTREXATE"],
                    description="甲氨蝶呤剂量超过最大周剂量"
                )
            ]
        )

        suggestion = suggester.generate_suggestion(risk_result)

        assert suggestion is not None
        assert isinstance(suggestion, str)
        assert "中风险" in suggestion or "审核" in suggestion

    def test_generate_suggestion_low_risk(self):
        """测试低风险处方建议"""
        suggester = LLMSuggester()
        risk_result = create_test_risk_result(
            risk_level=RiskLevel.LOW,
            risk_score=20,
            factors=[],
            matched_rules=[]
        )

        suggestion = suggester.generate_suggestion(risk_result)

        assert suggestion is not None
        assert isinstance(suggestion, str)
        assert "低风险" in suggestion or "通过" in suggestion

    def test_factor_to_description(self):
        """测试风险因子描述转换"""
        suggester = LLMSuggester()

        assert suggester._factor_to_description(RiskFactor.CONTRAINDICATED) == "禁忌联用"
        assert suggester._factor_to_description(RiskFactor.DOSE_EXCEEDED) == "剂量超标"
        assert suggester._factor_to_description(RiskFactor.HEPATIC) == "肝功能禁忌"
        assert suggester._factor_to_description(RiskFactor.RENAL) == "肾功能禁忌"
        assert suggester._factor_to_description("UNKNOWN") == "UNKNOWN"

    def test_get_default_suggestion_with_rules(self):
        """测试带规则信息的默认建议"""
        suggester = LLMSuggester()
        risk_result = create_test_risk_result(
            matched_rules=[
                RuleMatch(
                    rule_id="CAP001",
                    rule_type="contraindicated",
                    severity="HIGH",
                    matched_drugs=["WARFARIN", "ASPIRIN"],
                    description="华法林与阿司匹林联用增加出血风险"
                ),
                RuleMatch(
                    rule_id="DL001",
                    rule_type="dose_exceeded",
                    severity="MEDIUM",
                    matched_drugs=["METHOTREXATE"],
                    description="甲氨蝶呤剂量超过最大周剂量"
                )
            ]
        )

        suggestion = suggester._get_default_suggestion(risk_result)

        assert suggestion is not None
        assert isinstance(suggestion, str)
        # 应包含规则描述中的关键词
        assert "华法林" in suggestion or "出血" in suggestion

    def test_get_default_suggestion_no_rules(self):
        """测试无规则匹配时的默认建议"""
        suggester = LLMSuggester()
        risk_result = create_test_risk_result(
            matched_rules=[]
        )

        suggestion = suggester._get_default_suggestion(risk_result)

        assert suggestion is not None
        assert isinstance(suggestion, str)

    def test_build_prompt(self):
        """测试提示词构建"""
        suggester = LLMSuggester()
        risk_result = create_test_risk_result(
            prescription_id="RX999",
            risk_level=RiskLevel.HIGH,
            risk_score=90,
            factors=[RiskFactor.CONTRAINDICATED, RiskFactor.HEPATIC, RiskFactor.RENAL],
            matched_rules=[
                RuleMatch(
                    rule_id="CAP001",
                    rule_type="contraindicated",
                    severity="HIGH",
                    matched_drugs=["DRUG_A", "DRUG_B"],
                    description="A 与 B 联用存在风险"
                ),
                RuleMatch(
                    rule_id="RC001",
                    rule_type="renal",
                    severity="MEDIUM",
                    matched_drugs=["METFORMIN"],
                    description="二甲双胍用于 eGFR<30 患者"
                )
            ]
        )

        prompt = suggester._build_prompt(risk_result)

        assert prompt is not None
        assert isinstance(prompt, str)
        assert "RX999" in prompt
        assert "HIGH" in prompt
        assert "90" in prompt
        assert "禁忌联用" in prompt
        assert "肝功能禁忌" in prompt
        assert "肾功能禁忌" in prompt
        assert "A 与 B 联用存在风险" in prompt
        assert "二甲双胍用于 eGFR<30" in prompt

    def test_create_llm_suggester(self):
        """测试工厂函数"""
        suggester = create_llm_suggester()
        assert isinstance(suggester, LLMSuggester)


class TestLLMSuggesterIntegration:
    """LLMSuggester 集成测试（需要真实 API 密钥）"""

    @pytest.mark.skipif(
        os.environ.get("OPENAI_API_KEY") in [None, "", "your-api-key-here"],
        reason="需要有效的 OPENAI_API_KEY"
    )
    def test_generate_suggestion_with_real_api(self):
        """测试真实 API 调用（需要有效的 API 密钥）"""
        suggester = LLMSuggester()
        risk_result = create_test_risk_result(risk_level=RiskLevel.HIGH)

        suggestion = suggester.generate_suggestion(
            risk_result,
            api_key=os.environ.get("OPENAI_API_KEY")
        )

        assert suggestion is not None
        assert isinstance(suggestion, str)
        assert len(suggestion) > 0
        # 真实 API 返回的内容不应该包含默认建议的固定格式
        # 但由于我们无法保证 API 行为，只能检查非空


if __name__ == "__main__":
    pytest.main([__file__, "-v"])