"""
LLM 审核建议生成器
仅在边缘路径使用，用于润色解释文案，不参与核心风险判别
"""

import json
import os
from typing import Optional
from data_models import RiskResult, RiskLevel, RiskFactor


class LLMSuggester:
    """
    LLM 审核建议生成器
    基于风险评估结果生成药师友好的审核建议文案
    """

    # 默认建议文案（当 LLM 不可用时返回）
    DEFAULT_SUGGESTIONS = {
        RiskLevel.HIGH: "高风险处方，请优先审核。注意检查患者的肝肾功能及用药史，必要时与开方医师沟通确认。",
        RiskLevel.MEDIUM: "中风险处方，请按常规流程审核。关注剂量范围和药物相互作用。",
        RiskLevel.LOW: "低风险处方，可按正常流程通过审核。",
    }

    def __init__(self, api_base: str = "https://api.openai.com/v1"):
        """
        初始化 LLM 建议生成器

        Args:
            api_base: API 基础URL，默认使用 OpenAI API
        """
        self.api_base = api_base.rstrip('/')

    def generate_suggestion(
        self,
        risk_result: RiskResult,
        api_key: Optional[str] = None,
        model: str = "gpt-4o-mini"
    ) -> str:
        """
        生成审核建议

        Args:
            risk_result: 风险评估结果
            api_key: API 密钥（若为 None 则使用环境变量 OPENAI_API_KEY）
            model: 使用的模型

        Returns:
            审核建议文案
        """
        # 获取 API 密钥
        if not api_key:
            api_key = os.environ.get("OPENAI_API_KEY")

        # 无 API 密钥时返回默认建议
        if not api_key or api_key == "your-api-key-here":
            return self._get_default_suggestion(risk_result)

        # 构建提示词
        prompt = self._build_prompt(risk_result)

        try:
            # 调用 LLM API
            response = self._call_llm(prompt, api_key, model)
            return response
        except Exception as e:
            # API 调用失败时返回默认建议
            return self._get_default_suggestion(risk_result)

    def _build_prompt(self, risk_result: RiskResult) -> str:
        """
        构建 LLM 提示词

        Args:
            risk_result: 风险评估结果

        Returns:
            提示词字符串
        """
        # 构建风险因子描述
        factor_desc = []
        for factor in risk_result.factors:
            factor_desc.append(self._factor_to_description(factor))

        # 构建匹配规则描述
        rules_desc = []
        for rule in risk_result.matched_rules:
            rules_desc.append(f"- {rule.description}")

        prompt = f"""你是一位药房审核药师的助手，请根据以下风险评估结果，生成简洁专业的审核建议。

## 风险评估结果
- 处方ID: {risk_result.prescription_id}
- 风险评分: {risk_result.risk_score}
- 风险等级: {risk_result.risk_level.value}
- 风险因子: {', '.join(factor_desc)}

## 匹配的规则
{chr(10).join(rules_desc)}

## 要求
1. 生成 1-2 句简洁的药师审核建议
2. 建议应包含具体的注意事项
3. 使用专业但易懂的中文表述
4. 不要重复已有的风险信息
5. 可以在必要时建议与医师沟通

请直接输出审核建议，不要使用引号或额外格式：
"""
        return prompt

    def _factor_to_description(self, factor: RiskFactor) -> str:
        """将风险因子转换为描述文本"""
        mapping = {
            RiskFactor.CONTRAINDICATED: "禁忌联用",
            RiskFactor.DOSE_EXCEEDED: "剂量超标",
            RiskFactor.HEPATIC: "肝功能禁忌",
            RiskFactor.RENAL: "肾功能禁忌",
        }
        return mapping.get(factor, str(factor))

    def _call_llm(
        self,
        prompt: str,
        api_key: str,
        model: str
    ) -> str:
        """
        调用 LLM API

        Args:
            prompt: 提示词
            api_key: API 密钥
            model: 模型名称

        Returns:
            LLM 生成的文本
        """
        import urllib.request

        url = f"{self.api_base}/chat/completions"
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}"
        }
        data = {
            "model": model,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "max_tokens": 200,
            "temperature": 0.3
        }

        req = urllib.request.Request(
            url,
            data=json.dumps(data).encode('utf-8'),
            headers=headers,
            method='POST'
        )

        with urllib.request.urlopen(req, timeout=30) as response:
            result = json.loads(response.read().decode('utf-8'))
            return result["choices"][0]["message"]["content"].strip()

    def _get_default_suggestion(self, risk_result: RiskResult) -> str:
        """
        获取默认建议文案

        Args:
            risk_result: 风险评估结果

        Returns:
            默认建议文案
        """
        base = self.DEFAULT_SUGGESTIONS.get(
            risk_result.risk_level,
            self.DEFAULT_SUGGESTIONS[RiskLevel.LOW]
        )

        # 添加具体的规则匹配信息
        if risk_result.matched_rules:
            rule_names = [
                rule.description.split('(')[0].strip()
                for rule in risk_result.matched_rules[:2]
            ]
            if rule_names:
                base = f"{base} 涉及: {', '.join(rule_names)}。"

        return base


def create_llm_suggester() -> LLMSuggester:
    """创建 LLM 建议生成器实例"""
    return LLMSuggester()