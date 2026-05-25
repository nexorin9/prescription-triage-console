"""
风险评分器
基于规则匹配结果计算风险评分，输出三档分流
"""

from typing import List, Dict
from data_models import RuleMatch, RiskResult, RiskLevel, RiskFactor, TriageResult, PushStatus


class RiskScorer:
    """
    风险评分状态机
    输入：规则匹配列表
    状态转换：base_score → severity_weight → final_score → risk_level
    输出：RiskResult（risk_score, risk_level, triage_result, push_status）
    """

    # 风险因子基础分数
    BASE_SCORES = {
        RiskFactor.CONTRAINDICATED: 40,
        RiskFactor.DOSE_EXCEEDED: 20,
        RiskFactor.HEPATIC: 15,
        RiskFactor.RENAL: 15,
    }

    # 严重度权重
    SEVERITY_WEIGHTS = {
        'HIGH': 1.5,
        'MEDIUM': 1.0,
        'LOW': 0.5,
    }

    # 风险等级阈值
    RISK_LEVEL_THRESHOLDS = {
        RiskLevel.HIGH: 70,
        RiskLevel.MEDIUM: 40,
        RiskLevel.LOW: 0,
    }

    def __init__(self):
        self._last_rule_type_count = {
            'contraindicated': 0,
            'dose_exceeded': 0,
            'hepatic': 0,
            'renal': 0,
        }

    def score(self, rule_matches: List[RuleMatch]) -> RiskResult:
        """
        对规则匹配列表进行评分

        Args:
            rule_matches: 规则匹配结果列表

        Returns:
            RiskResult 风险评分结果
        """
        # 统计各类型规则匹配数
        self._count_rule_types(rule_matches)

        # 计算基础分数
        base_score = self._calculate_base_score(rule_matches)

        # 应用严重度权重
        weighted_score = self._apply_severity_weights(rule_matches, base_score)

        # 确保分数不超过100
        final_score = min(100, weighted_score)

        # 确定风险等级
        risk_level = self._determine_risk_level(final_score)

        # 确定分诊结果（与风险等级一一对应）
        triage_result = self._get_triage_result(risk_level)

        # 确定推送状态
        push_status = self._get_push_status(risk_level)

        # 提取风险因子
        factors = self._extract_risk_factors(rule_matches)

        return RiskResult(
            prescription_id="",  # 调用方填充
            risk_score=final_score,
            risk_level=risk_level,
            factors=factors,
            matched_rules=rule_matches,
            triage_result=triage_result,
            push_status=push_status,
        )

    def _count_rule_types(self, rule_matches: List[RuleMatch]):
        """统计各类型规则匹配数"""
        self._last_rule_type_count = {
            'contraindicated': 0,
            'dose_exceeded': 0,
            'hepatic': 0,
            'renal': 0,
        }
        for match in rule_matches:
            if match.rule_type == 'contraindicated':
                self._last_rule_type_count['contraindicated'] += 1
            elif match.rule_type == 'dose_exceeded':
                self._last_rule_type_count['dose_exceeded'] += 1
            elif match.rule_type == 'hepatic':
                self._last_rule_type_count['hepatic'] += 1
            elif match.rule_type == 'renal':
                self._last_rule_type_count['renal'] += 1

    def _calculate_base_score(self, rule_matches: List[RuleMatch]) -> int:
        """
        计算基础分数（不考虑严重度权重）

        Args:
            rule_matches: 规则匹配结果列表

        Returns:
            基础分数 (0-100)
        """
        total = 0
        for match in rule_matches:
            # 根据 rule_type 映射到 RiskFactor
            factor = self._rule_type_to_factor(match.rule_type)
            if factor:
                total += self.BASE_SCORES.get(factor, 0)
        return min(total, 100)  # 上限100

    def _apply_severity_weights(self, rule_matches: List[RuleMatch], base_score: int) -> int:
        """
        应用严重度权重调整分数

        Args:
            rule_matches: 规则匹配结果列表
            base_score: 基础分数

        Returns:
            权重调整后的分数
        """
        if not rule_matches:
            return 0

        # 计算所有匹配的严重度权重之和
        total_weight = 0.0
        for match in rule_matches:
            severity_upper = match.severity.upper() if match.severity else 'MEDIUM'
            weight = self.SEVERITY_WEIGHTS.get(severity_upper, 1.0)
            total_weight += weight

        # 加权平均后调整基础分数
        avg_weight = total_weight / len(rule_matches)
        return int(base_score * avg_weight)

    def _determine_risk_level(self, score: int) -> RiskLevel:
        """
        根据评分确定风险等级

        Args:
            score: 最终分数 (0-100)

        Returns:
            风险等级
        """
        if score >= self.RISK_LEVEL_THRESHOLDS[RiskLevel.HIGH]:
            return RiskLevel.HIGH
        elif score >= self.RISK_LEVEL_THRESHOLDS[RiskLevel.MEDIUM]:
            return RiskLevel.MEDIUM
        else:
            return RiskLevel.LOW

    def _get_triage_result(self, risk_level: RiskLevel) -> TriageResult:
        """根据风险等级确定分诊结果"""
        mapping = {
            RiskLevel.HIGH: TriageResult.HIGH,
            RiskLevel.MEDIUM: TriageResult.MEDIUM,
            RiskLevel.LOW: TriageResult.LOW,
        }
        return mapping.get(risk_level, TriageResult.LOW)

    def _get_push_status(self, risk_level: RiskLevel) -> PushStatus:
        """根据风险等级确定推送状态"""
        if risk_level == RiskLevel.HIGH:
            return PushStatus.PENDING  # 待推送
        elif risk_level == RiskLevel.MEDIUM:
            return PushStatus.PENDING  # 待推送
        else:
            return PushStatus.SKIPPED  # 跳过（低风险）

    def _rule_type_to_factor(self, rule_type: str) -> RiskFactor:
        """将 rule_type 字符串映射到 RiskFactor 枚举"""
        mapping = {
            'contraindicated': RiskFactor.CONTRAINDICATED,
            'dose_exceeded': RiskFactor.DOSE_EXCEEDED,
            'hepatic': RiskFactor.HEPATIC,
            'renal': RiskFactor.RENAL,
        }
        return mapping.get(rule_type)

    def _extract_risk_factors(self, rule_matches: List[RuleMatch]) -> List[RiskFactor]:
        """从规则匹配中提取风险因子列表（去重）"""
        factors_set = set()
        for match in rule_matches:
            factor = self._rule_type_to_factor(match.rule_type)
            if factor:
                factors_set.add(factor)
        return list(factors_set)

    def get_last_rule_type_count(self) -> Dict[str, int]:
        """获取上次评分的各类型规则匹配数"""
        return self._last_rule_type_count.copy()


def create_risk_scorer() -> RiskScorer:
    """创建风险评分器实例"""
    return RiskScorer()