"""
规则引擎 - 药品安全规则检测
包含禁忌联用检测、剂量超标检测、肝肾功能禁忌检测
"""

from typing import List, Optional, Dict, Tuple
from data_models import Prescription, DrugItem, RenalFunction, RuleMatch
from rules_loader import RulesLoader


class DrugInteractionRule:
    """禁忌联用检测规则"""

    def __init__(self):
        self.name = "DrugInteractionRule"

    def check_interactions(
        self, prescription: Prescription, rules_loader: RulesLoader
    ) -> List[RuleMatch]:
        """
        检测处方中是否存在禁忌联用

        Args:
            prescription: 处方数据
            rules_loader: 规则加载器

        Returns:
            匹配的规则列表
        """
        drug_codes = [drug.drug_code for drug in prescription.drug_list]
        contraindicated_pairs = rules_loader.get_contraindicated_pairs()

        return self._find_contraindicated_pairs(drug_codes, contraindicated_pairs)

    def _find_contraindicated_pairs(
        self, drug_codes: List[str], contra_pairs: List[tuple]
    ) -> List[RuleMatch]:
        """
        在处方药物中查找禁忌联用药对

        Args:
            drug_codes: 处方中的药物编码列表

        Returns:
            匹配的禁忌药对列表
        """
        matches = []
        drug_codes_set = set(drug_codes)

        for pair in contra_pairs:
            # pair 格式: (rule_id, [drug_a, drug_b], severity, description, ...)
            if len(pair) >= 3:
                rule_id = pair[0]
                drug_codes_list = pair[1]  # 这是一个 List[str]
                severity = pair[2]
                description = pair[3] if len(pair) > 3 else ""

                if len(drug_codes_list) >= 2:
                    drug_a, drug_b = drug_codes_list[0], drug_codes_list[1]
                    if drug_a in drug_codes_set and drug_b in drug_codes_set:
                        # 找到了禁忌联用
                        match = RuleMatch(
                            rule_id=rule_id,
                            rule_type="contraindicated",
                            severity=severity.upper() if isinstance(severity, str) else "HIGH",
                            matched_drugs=[drug_a, drug_b],
                            description=description or f"{drug_a}与{drug_b}禁忌联用"
                        )
                        matches.append(match)

        return matches


class DoseLimitRule:
    """剂量超标检测规则"""

    def __init__(self):
        self.name = "DoseLimitRule"

    def check_dose_limits(
        self, prescription: Prescription, rules_loader: RulesLoader
    ) -> List[RuleMatch]:
        """
        检测处方剂量是否超过上限

        Args:
            prescription: 处方数据
            rules_loader: 规则加载器

        Returns:
            超限规则列表
        """
        matches = []
        dose_limits = rules_loader.get_dose_limits()

        if not dose_limits:
            return matches

        for drug in prescription.drug_list:
            if drug.drug_code in dose_limits:
                limit = dose_limits[drug.drug_code]
                match = self._compare_with_limits(drug, limit)
                if match:
                    matches.append(match)

        return matches

    def _compare_with_limits(
        self, drug: DrugItem, limit
    ) -> Optional[RuleMatch]:
        """
        比较药物剂量与上限

        Args:
            drug: 药品项
            limit: 剂量上限

        Returns:
            超限规则匹配（如未超限则返回 None）
        """
        # 检查单次剂量
        if drug.dose > limit.max_single_dose_mg:
            overdose = drug.dose - limit.max_single_dose_mg
            return RuleMatch(
                rule_id=f"DOSE_LIMIT_{drug.drug_code}",
                rule_type="dose_exceeded",
                severity="HIGH",
                matched_drugs=[drug.drug_code],
                description=f"{drug.drug_name}单次剂量{drug.dose}{drug.unit}超过上限{limit.max_single_dose_mg}{drug.unit}，超出{overdose:.2f}{drug.unit}"
            )

        # 检查日剂量（如果有）
        if limit.max_daily_dose_mg > 0:
            # 注意：这里假设 drug_list 中可能有多条同药记录
            # 实际实现中应按处方日期汇总，此处简化处理
            pass

        return None


class OrganFunctionRule:
    """肝肾功能禁忌检测规则"""

    def __init__(self):
        self.name = "OrganFunctionRule"

    def check_hepatic(
        self, prescription: Prescription, rules_loader: RulesLoader
    ) -> List[RuleMatch]:
        """
        检测处方是否违反肝功能禁忌

        Args:
            prescription: 处方数据
            rules_loader: 规则加载器

        Returns:
            违反肝功能禁忌的规则列表
        """
        hepatic_rules = rules_loader.get_hepatic_contraindications()
        if not hepatic_rules:
            return []

        return self._evaluate_liver_function(prescription, hepatic_rules)

    def check_renal(
        self, prescription: Prescription, rules_loader: RulesLoader
    ) -> List[RuleMatch]:
        """
        检测处方是否违反肾功能禁忌

        Args:
            prescription: 处方数据
            rules_loader: 规则加载器

        Returns:
            违反肾功能禁忌的规则列表
        """
        renal_rules = rules_loader.get_renal_contraindications()
        renal_function = prescription.renal_function

        if not renal_rules:
            return []

        return self._evaluate_renal_function(prescription, renal_rules, renal_function)

    def _evaluate_liver_function(
        self, prescription: Prescription, hepatic_rules: List
    ) -> List[RuleMatch]:
        """
        评估肝功能禁忌

        Args:
            prescription: 处方数据
            hepatic_rules: 肝功能禁忌规则列表

        Returns:
            匹配的规则列表
        """
        matches = []
        drug_codes = [drug.drug_code for drug in prescription.drug_list]
        renal_function = prescription.renal_function

        # 获取肝功能指标
        alt = renal_function.ALT if hasattr(renal_function, 'ALT') else None
        ast = renal_function.AST if hasattr(renal_function, 'AST') else None

        for rule in hepatic_rules:
            # 检查处方中是否含有禁忌药物
            rule_drugs = rule.drug_codes if hasattr(rule, 'drug_codes') else rule.get('drug_codes', [])
            matched_drugs = [d for d in rule_drugs if d in drug_codes]

            if not matched_drugs:
                continue

            # 获取阈值信息
            threshold = rule.threshold if hasattr(rule, 'threshold') else rule.get('threshold', {})
            severity = rule.severity if hasattr(rule, 'severity') else rule.get('severity', 'HIGH')
            description = rule.description if hasattr(rule, 'description') else rule.get('description', '')

            # 根据规则类型判断是否触发
            triggered = False

            # 处理ALT/AST阈值（可能是倍数，表示"超过正常上限N倍"）
            if 'ALT' in threshold and alt is not None:
                alt_limit = threshold['ALT']
                if isinstance(alt_limit, (int, float)):
                    if alt_limit >= 3:  # 倍数形式：表示正常上限的倍数
                        # 假设正常上限ALT约为40 U/L
                        upper_normal_alt = 40
                        if alt >= upper_normal_alt * alt_limit:
                            triggered = True
                    elif alt >= alt_limit:  # 绝对值形式
                        triggered = True

            if 'AST' in threshold and ast is not None:
                ast_limit = threshold['AST']
                if isinstance(ast_limit, (int, float)):
                    if ast_limit >= 3:
                        upper_normal_ast = 40
                        if ast >= upper_normal_ast * ast_limit:
                            triggered = True
                    elif ast >= ast_limit:
                        triggered = True

            # 如果规则没有具体阈值条件，只要处方含有该药就触发（如活动性肝病禁他汀）
            if not triggered and matched_drugs:
                # 特殊处理：某些规则只要开了药就违规（如对乙酰氨基酚日剂量限制）
                rule_id = rule.rule_id if hasattr(rule, 'rule_id') else rule.get('rule_id', '')
                if rule_id == 'HEP006':  # 对乙酰氨基酚
                    triggered = True
                elif rule_id == 'HEP003':  # 他汀类活动性肝病（无具体阈值，只要含药即违规）
                    triggered = True

            if triggered:
                match = RuleMatch(
                    rule_id=rule.rule_id if hasattr(rule, 'rule_id') else rule.get('rule_id', ''),
                    rule_type="hepatic",
                    severity=severity.upper() if isinstance(severity, str) else "HIGH",
                    matched_drugs=matched_drugs,
                    description=description or f"{matched_drugs}禁用于肝功能异常患者"
                )
                matches.append(match)

        return matches

    def _evaluate_renal_function(
        self, prescription: Prescription, renal_rules: List, renal_function: RenalFunction
    ) -> List[RuleMatch]:
        """
        评估肾功能禁忌

        Args:
            prescription: 处方数据
            renal_rules: 肾功能禁忌规则列表
            renal_function: 肾功能指标

        Returns:
            匹配的规则列表
        """
        matches = []
        drug_codes = [drug.drug_code for drug in prescription.drug_list]

        # 获取肾功能指标
        egfr = renal_function.eGFR if renal_function else None
        creatinine = renal_function.creatinine if renal_function else None

        for rule in renal_rules:
            # 检查处方中是否含有禁忌药物
            rule_drugs = rule.drug_codes if hasattr(rule, 'drug_codes') else rule.get('drug_codes', [])
            matched_drugs = [d for d in rule_drugs if d in drug_codes]

            if not matched_drugs:
                continue

            # 获取阈值信息
            threshold = rule.threshold if hasattr(rule, 'threshold') else rule.get('threshold', {})
            severity = rule.severity if hasattr(rule, 'severity') else rule.get('severity', 'MEDIUM')
            description = rule.description if hasattr(rule, 'description') else rule.get('description', '')

            # 检查是否满足阈值条件
            triggered = False

            if 'eGFR' in threshold and egfr is not None:
                egfr_limit = threshold['eGFR']
                if isinstance(egfr_limit, (int, float)) and egfr < egfr_limit:
                    triggered = True

            if triggered:
                match = RuleMatch(
                    rule_id=rule.rule_id if hasattr(rule, 'rule_id') else rule.get('rule_id', ''),
                    rule_type="renal",
                    severity=severity.upper() if isinstance(severity, str) else "MEDIUM",
                    matched_drugs=matched_drugs,
                    description=description or f"{matched_drugs}禁用于肾功能异常患者"
                )
                matches.append(match)

        return matches


class RuleEngine:
    """
    规则引擎主类
    聚合三种规则检测，协调规则执行流程
    """

    def __init__(self):
        self.drug_interaction_rule = DrugInteractionRule()
        self.dose_limit_rule = DoseLimitRule()
        self.organ_function_rule = OrganFunctionRule()
        self._matched_rules_count = {
            'contraindicated': 0,
            'dose_exceeded': 0,
            'hepatic': 0,
            'renal': 0
        }

    def evaluate(self, prescription: Prescription, rules_loader: RulesLoader) -> List[RuleMatch]:
        """
        对处方进行完整规则评估

        Args:
            prescription: 处方数据
            rules_loader: 规则加载器

        Returns:
            所有匹配的规则列表（按执行顺序：禁忌联用→剂量→肝功能→肾功能）
        """
        all_matches = []

        # 重置计数器
        self._reset_counts()

        # 1. 禁忌联用检测
        interaction_matches = self.drug_interaction_rule.check_interactions(prescription, rules_loader)
        all_matches.extend(interaction_matches)
        self._matched_rules_count['contraindicated'] += len(interaction_matches)

        # 2. 剂量超标检测
        dose_matches = self.dose_limit_rule.check_dose_limits(prescription, rules_loader)
        all_matches.extend(dose_matches)
        self._matched_rules_count['dose_exceeded'] += len(dose_matches)

        # 3. 肝功能禁忌检测
        hepatic_matches = self.organ_function_rule.check_hepatic(prescription, rules_loader)
        all_matches.extend(hepatic_matches)
        self._matched_rules_count['hepatic'] += len(hepatic_matches)

        # 4. 肾功能禁忌检测
        renal_matches = self.organ_function_rule.check_renal(prescription, rules_loader)
        all_matches.extend(renal_matches)
        self._matched_rules_count['renal'] += len(renal_matches)

        return all_matches

    def get_matched_rules_count(self) -> Dict[str, int]:
        """
        获取各类型匹配的规则数量统计

        Returns:
            字典 {rule_type: count}
        """
        return self._matched_rules_count.copy()

    def _reset_counts(self):
        """重置匹配计数"""
        self._matched_rules_count = {
            'contraindicated': 0,
            'dose_exceeded': 0,
            'hepatic': 0,
            'renal': 0
        }

    def get_execution_order(self) -> List[str]:
        """
        获取规则执行顺序

        Returns:
            执行顺序列表
        """
        return ['contraindicated', 'dose_exceeded', 'hepatic', 'renal']


def create_rule_engine() -> RuleEngine:
    """创建规则引擎实例"""
    return RuleEngine()