"""
命令行接口 - 药师处方风险评估工具
用法: python -m cli --prescriptions <csv_path> --rules <json_path>
"""

import argparse
import json
import sys
import os
from typing import List, Dict

# 添加 src/python 到路径
sys.path.insert(0, os.path.join(os.path.dirname(__file__)))

from prescription_reader import PrescriptionReader
from rules_loader import RulesLoader
from rule_engine import RuleEngine
from risk_scorer import RiskScorer
from data_models import RiskResult, RiskLevel, TriageResult


def load_and_evaluate(csv_path: str, rules_json_path: str) -> List[RiskResult]:
    """
    加载处方数据和规则，评估所有处方

    Args:
        csv_path: 处方 CSV 文件路径
        rules_json_path: 规则 JSON 文件路径

    Returns:
        评估结果列表
    """
    # 加载处方
    reader = PrescriptionReader()
    prescriptions = reader.load_prescriptions_from_csv(csv_path)
    print(f"已加载 {len(prescriptions)} 条处方")

    # 加载规则
    rules_loader = RulesLoader()
    rules_loader.load_rules(rules_json_path)
    print(f"已加载安全规则")

    # 创建引擎和评分器
    rule_engine = RuleEngine()
    risk_scorer = RiskScorer()

    # 评估所有处方
    results: List[RiskResult] = []
    for prescription in prescriptions:
        # 规则评估
        rule_matches = rule_engine.evaluate(prescription, rules_loader)
        # 风险评分
        risk_result = risk_scorer.score(rule_matches)
        # 填充处方ID
        risk_result.prescription_id = prescription.prescription_id
        results.append(risk_result)

    return results


def sort_by_risk(results: List[RiskResult]) -> List[RiskResult]:
    """
    按风险等级排序（高 > 中 > 低），同级别按处方ID排序

    Args:
        results: 评估结果列表

    Returns:
        排序后的结果列表
    """
    def risk_level_value(r: RiskResult) -> tuple:
        """将风险等级转为排序值"""
        if r.risk_level == RiskLevel.HIGH:
            return (0, r.prescription_id)
        elif r.risk_level == RiskLevel.MEDIUM:
            return (1, r.prescription_id)
        else:
            return (2, r.prescription_id)

    return sorted(results, key=risk_level_value)


def format_report(results: List[RiskResult]) -> str:
    """
    格式化输出评估报告

    Args:
        results: 评估结果列表

    Returns:
        格式化的报告字符串
    """
    # 按风险排序
    sorted_results = sort_by_risk(results)

    # 统计
    high_count = sum(1 for r in results if r.risk_level == RiskLevel.HIGH)
    medium_count = sum(1 for r in results if r.risk_level == RiskLevel.MEDIUM)
    low_count = sum(1 for r in results if r.risk_level == RiskLevel.LOW)

    lines = []
    lines.append("=" * 70)
    lines.append("处方风险评估报告")
    lines.append("=" * 70)
    lines.append(f"总计: {len(results)} 条处方 | 高风险: {high_count} | 中风险: {medium_count} | 低风险: {low_count}")
    lines.append("-" * 70)

    # 高风险处方
    if high_count > 0:
        lines.append("\n【高风险处方】（需优先审核）")
        lines.append("-" * 70)
        for r in sorted_results:
            if r.risk_level == RiskLevel.HIGH:
                lines.append(format_single_result(r))

    # 中风险处方
    if medium_count > 0:
        lines.append("\n【中风险处方】（按序审核）")
        lines.append("-" * 70)
        for r in sorted_results:
            if r.risk_level == RiskLevel.MEDIUM:
                lines.append(format_single_result(r))

    # 低风险处方
    if low_count > 0:
        lines.append("\n【低风险处方】（自动通过）")
        lines.append("-" * 70)
        for r in sorted_results[:10]:  # 只显示前10条低风险
            lines.append(format_single_result(r))
        if low_count > 10:
            lines.append(f"...（还有 {low_count - 10} 条低风险处方）")

    lines.append("\n" + "=" * 70)
    return "\n".join(lines)


def format_single_result(r: RiskResult) -> str:
    """
    格式化单条评估结果

    Args:
        r: 风险评估结果

    Returns:
        格式化字符串
    """
    # 风险因子描述
    factors_desc = []
    for factor in r.factors:
        factors_desc.append(factor.value)

    # 匹配规则描述
    rules_desc = []
    for match in r.matched_rules:
        rules_desc.append(f"{match.rule_id}(severity={match.severity})")

    lines = [
        f"处方ID: {r.prescription_id}",
        f"  风险评分: {r.risk_score} | 风险等级: {r.risk_level.value}",
        f"  风险因子: {', '.join(factors_desc) if factors_desc else '无'}",
        f"  匹配规则: {', '.join(rules_desc) if rules_desc else '无'}",
        f"  分诊结果: {r.triage_result.value} | 推送状态: {r.push_status.value}",
    ]
    return "\n".join(lines)


def main():
    """主入口"""
    parser = argparse.ArgumentParser(
        description="处方风险评估工具 - 药师命令行接口",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python -m cli --prescriptions ../data/sample_prescriptions.csv --rules ../data/drug_safety_rules.json
  python -m cli -p ../data/sample_prescriptions.csv -r ../data/drug_safety_rules.json
        """
    )

    parser.add_argument(
        '-p', '--prescriptions',
        required=True,
        help='处方 CSV 文件路径'
    )
    parser.add_argument(
        '-r', '--rules',
        required=True,
        help='药品安全规则 JSON 文件路径'
    )
    parser.add_argument(
        '-o', '--output',
        help='输出报告文件路径（可选，默认输出到控制台）'
    )
    parser.add_argument(
        '-j', '--json',
        action='store_true',
        help='输出 JSON 格式结果'
    )

    args = parser.parse_args()

    # 验证文件存在
    if not os.path.exists(args.prescriptions):
        print(f"错误: 处方文件不存在: {args.prescriptions}")
        sys.exit(1)
    if not os.path.exists(args.rules):
        print(f"错误: 规则文件不存在: {args.rules}")
        sys.exit(1)

    # 评估
    try:
        print("开始评估处方风险...")
        results = load_and_evaluate(args.prescriptions, args.rules)
        print(f"评估完成，共 {len(results)} 条处方")
    except Exception as e:
        print(f"错误: 评估失败 - {e}")
        sys.exit(1)

    # 输出结果
    if args.json:
        # JSON 格式输出
        output_data = []
        for r in results:
            output_data.append({
                'prescription_id': r.prescription_id,
                'risk_score': r.risk_score,
                'risk_level': r.risk_level.value,
                'factors': [f.value for f in r.factors],
                'matched_rules': [
                    {
                        'rule_id': m.rule_id,
                        'rule_type': m.rule_type,
                        'severity': m.severity,
                        'matched_drugs': m.matched_drugs,
                        'description': m.description
                    }
                    for m in r.matched_rules
                ],
                'triage_result': r.triage_result.value,
                'push_status': r.push_status.value
            })

        json_output = json.dumps(output_data, ensure_ascii=False, indent=2)

        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(json_output)
            print(f"JSON 结果已保存到: {args.output}")
        else:
            print(json_output)
    else:
        # 格式化报告输出
        report = format_report(results)

        if args.output:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(report)
            print(f"报告已保存到: {args.output}")
        else:
            print(report)


if __name__ == '__main__':
    main()