"""
风险评分器单元测试
"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src', 'python'))

import pytest
from risk_scorer import RiskScorer, create_risk_scorer
from data_models import RuleMatch, RiskLevel, RiskFactor


class TestRiskScorer:
    """RiskScorer 单元测试"""

    def setup_method(self):
        """每个测试前创建新的 RiskScorer 实例"""
        self.scorer = create_risk_scorer()

    def test_empty_rule_matches_returns_low_risk(self):
        """无规则匹配时返回低风险"""
        result = self.scorer.score([])
        assert result.risk_level == RiskLevel.LOW
        assert result.risk_score == 0
        assert result.triage_result.value == 'LOW'
        assert result.push_status.value == 'SKIPPED'

    def test_contraindicated_single_high_severity(self):
        """单条禁忌联用规则（HIGH severity）"""
        matches = [
            RuleMatch(
                rule_id='CAP001',
                rule_type='contraindicated',
                severity='HIGH',
                matched_drugs=['WARFARIN', 'ASPIRIN'],
                description='华法林与阿司匹林禁忌联用'
            )
        ]
        result = self.scorer.score(matches)

        # 基础分40（HIGH权重1.5）= 60，但禁忌联用单条封顶后还是60
        # 实际计算：base_score=40, weighted_score=40*1.5=60
        assert result.risk_level == RiskLevel.MEDIUM  # 60 >= 40 且 < 70
        assert result.risk_score == 60
        assert RiskFactor.CONTRAINDICATED in result.factors

    def test_contraindicated_single_medium_severity(self):
        """单条禁忌联用规则（MEDIUM severity）"""
        matches = [
            RuleMatch(
                rule_id='CAP006',
                rule_type='contraindicated',
                severity='MEDIUM',
                matched_drugs=['CLOPIDOGREL', 'OMEPRAZOLE'],
                description='氯吡格雷与奥美拉唑相互作用'
            )
        ]
        result = self.scorer.score(matches)

        # 基础分40（MEDIUM权重1.0）= 40
        assert result.risk_score == 40
        assert result.risk_level == RiskLevel.MEDIUM

    def test_dose_exceeded_single_high(self):
        """单条剂量超标规则（HIGH severity）"""
        matches = [
            RuleMatch(
                rule_id='DOSE001',
                rule_type='dose_exceeded',
                severity='HIGH',
                matched_drugs=['METHOTREXATE'],
                description='甲氨蝶呤剂量超过上限'
            )
        ]
        result = self.scorer.score(matches)

        # 基础分20（HIGH权重1.5）= 30
        assert result.risk_score == 30
        assert result.risk_level == RiskLevel.LOW

    def test_multiple_rules_accumulate(self):
        """多条规则累积计分"""
        matches = [
            RuleMatch(
                rule_id='CAP001',
                rule_type='contraindicated',
                severity='HIGH',
                matched_drugs=['WARFARIN', 'ASPIRIN'],
                description='华法林与阿司匹林禁忌联用'
            ),
            RuleMatch(
                rule_id='DOSE001',
                rule_type='dose_exceeded',
                severity='HIGH',
                matched_drugs=['METHOTREXATE'],
                description='甲氨蝶呤剂量超过上限'
            )
        ]
        result = self.scorer.score(matches)

        # 禁忌40 + 剂量20 = 60基础分，两条HIGH权重(1.5+1.5)/2=1.5，60*1.5=90
        assert result.risk_score == 90
        assert result.risk_level == RiskLevel.HIGH
        assert RiskFactor.CONTRAINDICATED in result.factors
        assert RiskFactor.DOSE_EXCEEDED in result.factors

    def test_high_risk_threshold(self):
        """HIGH 风险阈值测试（≥70）"""
        matches = [
            RuleMatch(
                rule_id='CAP001',
                rule_type='contraindicated',
                severity='HIGH',
                matched_drugs=['WARFARIN', 'ASPIRIN'],
                description='华法林与阿司匹林禁忌联用'
            ),
            RuleMatch(
                rule_id='CAP002',
                rule_type='contraindicated',
                severity='HIGH',
                matched_drugs=['ACEI', 'ARB'],
                description='ACEI与ARB禁忌联用'
            ),
            RuleMatch(
                rule_id='DOSE001',
                rule_type='dose_exceeded',
                severity='HIGH',
                matched_drugs=['METHOTREXATE'],
                description='甲氨蝶呤剂量超过上限'
            ),
            RuleMatch(
                rule_id='HEP001',
                rule_type='hepatic',
                severity='HIGH',
                matched_drugs=['METHOTREXATE'],
                description='甲氨蝶呤肝功能禁忌'
            )
        ]
        result = self.scorer.score(matches)

        # 禁忌40 + 禁忌40 + 剂量20 + 肝功能15 = 115基础分，加权后可能超过100封顶
        assert result.risk_score == 100  # 封顶100
        assert result.risk_level == RiskLevel.HIGH

    def test_hepatic_rule(self):
        """肝功能禁忌规则"""
        matches = [
            RuleMatch(
                rule_id='HEP001',
                rule_type='hepatic',
                severity='HIGH',
                matched_drugs=['METHOTREXATE'],
                description='甲氨蝶呤禁用于肝功能异常'
            )
        ]
        result = self.scorer.score(matches)

        # 基础分15（HIGH权重1.5）= 22.5 → 22
        assert result.risk_score == 22
        assert result.risk_level == RiskLevel.LOW
        assert RiskFactor.HEPATIC in result.factors

    def test_renal_rule(self):
        """肾功能禁忌规则"""
        matches = [
            RuleMatch(
                rule_id='REN001',
                rule_type='renal',
                severity='MEDIUM',
                matched_drugs=['METFORMIN'],
                description='二甲双胍禁用于肾功能异常'
            )
        ]
        result = self.scorer.score(matches)

        # 基础分15（MEDIUM权重1.0）= 15
        assert result.risk_score == 15
        assert result.risk_level == RiskLevel.LOW
        assert RiskFactor.RENAL in result.factors

    def test_rule_type_count_tracking(self):
        """规则类型计数追踪"""
        matches = [
            RuleMatch(
                rule_id='CAP001',
                rule_type='contraindicated',
                severity='HIGH',
                matched_drugs=['WARFARIN', 'ASPIRIN'],
                description='华法林与阿司匹林禁忌联用'
            ),
            RuleMatch(
                rule_id='CAP002',
                rule_type='contraindicated',
                severity='HIGH',
                matched_drugs=['ACEI', 'ARB'],
                description='ACEI与ARB禁忌联用'
            ),
            RuleMatch(
                rule_id='DOSE001',
                rule_type='dose_exceeded',
                severity='HIGH',
                matched_drugs=['METHOTREXATE'],
                description='甲氨蝶呤剂量超过上限'
            )
        ]
        self.scorer.score(matches)
        counts = self.scorer.get_last_rule_type_count()

        assert counts['contraindicated'] == 2
        assert counts['dose_exceeded'] == 1
        assert counts['hepatic'] == 0
        assert counts['renal'] == 0

    def test_push_status_high_risk(self):
        """高风险处方推送状态为 PENDING"""
        matches = [
            RuleMatch(
                rule_id='CAP001',
                rule_type='contraindicated',
                severity='HIGH',
                matched_drugs=['WARFARIN', 'ASPIRIN'],
                description='华法林与阿司匹林禁忌联用'
            ),
            RuleMatch(
                rule_id='CAP002',
                rule_type='contraindicated',
                severity='HIGH',
                matched_drugs=['ACEI', 'ARB'],
                description='ACEI与ARB禁忌联用'
            )
        ]
        result = self.scorer.score(matches)

        assert result.push_status.value == 'PENDING'

    def test_push_status_low_risk(self):
        """低风险处方推送状态为 SKIPPED"""
        matches = []
        result = self.scorer.score(matches)

        assert result.push_status.value == 'SKIPPED'


class TestRiskScorerEdgeCases:
    """边界情况测试"""

    def setup_method(self):
        """每个测试前创建新的 RiskScorer 实例"""
        self.scorer = create_risk_scorer()

    def test_severity_case_insensitive(self):
        """严重度不区分大小写"""
        matches_lower = [
            RuleMatch(
                rule_id='TEST',
                rule_type='contraindicated',
                severity='high',  # 小写
                matched_drugs=['A', 'B'],
                description='test'
            )
        ]
        result_lower = self.scorer.score(matches_lower)

        matches_upper = [
            RuleMatch(
                rule_id='TEST',
                rule_type='contraindicated',
                severity='HIGH',  # 大写
                matched_drugs=['A', 'B'],
                description='test'
            )
        ]
        result_upper = self.scorer.score(matches_upper)

        # 两者都应该得到相同的权重
        assert result_lower.risk_score == result_upper.risk_score

    def test_unknown_severity_defaults_to_medium(self):
        """未知严重度默认为 MEDIUM"""
        matches = [
            RuleMatch(
                rule_id='TEST',
                rule_type='contraindicated',
                severity='UNKNOWN',  # 未知
                matched_drugs=['A', 'B'],
                description='test'
            )
        ]
        result = self.scorer.score(matches)

        # UNKNOWN 应视为 MEDIUM（权重1.0）
        assert result.risk_score == 40

    def test_score_capped_at_100(self):
        """分数封顶100"""
        # 创建足够多的高风险规则使分数超过100
        matches = [
            RuleMatch(
                rule_id=f'CAP{i:03d}',
                rule_type='contraindicated',
                severity='HIGH',
                matched_drugs=['A', 'B'],
                description=f'rule {i}'
            )
            for i in range(10)
        ]
        result = self.scorer.score(matches)

        assert result.risk_score <= 100
        assert result.risk_level == RiskLevel.HIGH


if __name__ == '__main__':
    pytest.main([__file__, '-v'])