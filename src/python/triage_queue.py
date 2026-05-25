"""
优先队列排序模块
对处方按风险等级和评分时间排序，生成优先队列
"""

from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field
from datetime import datetime

from data_models import RiskResult, RiskLevel, TriageResult, PushStatus


class TriageQueue:
    """
    分诊优先队列
    按风险等级（HIGH > MEDIUM > LOW）和评分时间排序
    """

    def __init__(self):
        """初始化分诊队列"""
        self._high_risk: List[RiskResult] = []
        self._medium_risk: List[RiskResult] = []
        self._low_risk: List[RiskResult] = []
        self._all_items: List[RiskResult] = []
        self._stats_cache: Optional[Dict[str, Any]] = None
        self._stats_cache_time: Optional[datetime] = None

    def _get_risk_level_order(self, risk_level: RiskLevel) -> int:
        """获取风险等级排序优先级"""
        if risk_level == RiskLevel.HIGH:
            return 0
        elif risk_level == RiskLevel.MEDIUM:
            return 1
        else:
            return 2

    def _sort_key(self, risk_result: RiskResult) -> tuple:
        """
        生成排序键

        Returns:
            (风险等级顺序, 风险评分[降序], 时间戳)
        """
        level_order = self._get_risk_level_order(risk_result.risk_level)
        # 同一风险等级内，分数高的优先
        score = risk_result.risk_score
        # 时间戳取 prescription_id 中的数字部分或使用创建时间
        timestamp = risk_result.prescription_id
        return (level_order, -score, timestamp)

    def add_prescription(self, risk_result: RiskResult) -> None:
        """
        添加处方到队列

        Args:
            risk_result: 风险评估结果
        """
        self._all_items.append(risk_result)
        self._invalidate_cache()

        if risk_result.risk_level == RiskLevel.HIGH:
            self._high_risk.append(risk_result)
            self._high_risk.sort(key=self._sort_key)
        elif risk_result.risk_level == RiskLevel.MEDIUM:
            self._medium_risk.append(risk_result)
            self._medium_risk.sort(key=self._sort_key)
        else:
            self._low_risk.append(risk_result)
            self._low_risk.sort(key=self._sort_key)

    def _invalidate_cache(self) -> None:
        """使缓存失效"""
        self._stats_cache = None
        self._stats_cache_time = None

    def get_high_risk_queue(self) -> List[RiskResult]:
        """
        获取 HIGH 风险队列

        Returns:
            HIGH 风险处方列表（已排序）
        """
        return list(self._high_risk)

    def get_medium_risk_queue(self) -> List[RiskResult]:
        """
        获取 MEDIUM 风险队列

        Returns:
            MEDIUM 风险处方列表（已排序）
        """
        return list(self._medium_risk)

    def get_low_risk_queue(self) -> List[RiskResult]:
        """
        获取 LOW 风险队列

        Returns:
            LOW 风险处方列表（已排序）
        """
        return list(self._low_risk)

    def get_all_sorted(self) -> List[RiskResult]:
        """
        获取全部按风险等级排序的队列

        Returns:
            全部处方列表（HIGH → MEDIUM → LOW，同级别内分数高的在前）
        """
        return self.get_high_risk_queue() + self.get_medium_risk_queue() + self.get_low_risk_queue()

    def remove_prescription(self, prescription_id: str) -> bool:
        """
        从队列中移除处方（审核后移除）

        Args:
            prescription_id: 处方ID

        Returns:
            是否成功移除
        """
        # 从各风险等级队列中查找并移除
        for queue, name in [
            (self._high_risk, "HIGH"),
            (self._medium_risk, "MEDIUM"),
            (self._low_risk, "LOW")
        ]:
            for i, item in enumerate(queue):
                if item.prescription_id == prescription_id:
                    queue.pop(i)
                    # 从全部列表中移除
                    for j, all_item in enumerate(self._all_items):
                        if all_item.prescription_id == prescription_id:
                            self._all_items.pop(j)
                            break
                    self._invalidate_cache()
                    return True

        return False

    def get_by_id(self, prescription_id: str) -> Optional[RiskResult]:
        """
        根据处方ID获取风险结果

        Args:
            prescription_id: 处方ID

        Returns:
            风险结果或 None
        """
        for item in self._all_items:
            if item.prescription_id == prescription_id:
                return item
        return None

    def update_prescription(self, risk_result: RiskResult) -> bool:
        """
        更新队列中已有的处方

        Args:
            risk_result: 新的风险评估结果

        Returns:
            是否更新成功
        """
        # 先移除旧版本
        removed = self.remove_prescription(risk_result.prescription_id)
        if removed:
            # 添加新版本
            self.add_prescription(risk_result)
            return True
        return False

    def get_queue_stats(self) -> Dict[str, Any]:
        """
        获取队列统计信息

        Returns:
            统计信息字典
        """
        # 缓存1秒内的结果
        now = datetime.now()
        if self._stats_cache and self._stats_cache_time:
            time_diff = (now - self._stats_cache_time).total_seconds()
            if time_diff < 1.0:
                return self._stats_cache

        # 计算统计数据
        total = len(self._all_items)
        high_count = len(self._high_risk)
        medium_count = len(self._medium_risk)
        low_count = len(self._low_risk)

        # 计算平均等待时间（模拟）
        avg_wait_time_ms = 0.0
        if total > 0:
            # 简单模拟：HIGH 等待时间短，LOW 等待时间长
            avg_wait_time_ms = (high_count * 1000 + medium_count * 3000 + low_count * 5000) / total

        self._stats_cache = {
            'total': total,
            'high_count': high_count,
            'medium_count': medium_count,
            'low_count': low_count,
            'avg_wait_time_ms': round(avg_wait_time_ms, 2),
            'last_updated': now.isoformat()
        }
        self._stats_cache_time = now

        return self._stats_cache

    def clear(self) -> None:
        """清空队列"""
        self._high_risk.clear()
        self._medium_risk.clear()
        self._low_risk.clear()
        self._all_items.clear()
        self._invalidate_cache()

    def size(self) -> int:
        """获取队列总大小"""
        return len(self._all_items)

    def is_empty(self) -> bool:
        """判断队列是否为空"""
        return len(self._all_items) == 0

    def to_dict(self) -> Dict[str, Any]:
        """
        将队列转换为字典（用于序列化）

        Returns:
            队列字典
        """
        return {
            'queue': [
                {
                    'prescription_id': r.prescription_id,
                    'risk_score': r.risk_score,
                    'risk_level': r.risk_level.value if hasattr(r.risk_level, 'value') else str(r.risk_level),
                    'triage_result': r.triage_result.value if hasattr(r.triage_result, 'value') else str(r.triage_result),
                    'push_status': r.push_status.value if hasattr(r.push_status, 'value') else str(r.push_status),
                    'matched_rules_count': len(r.matched_rules)
                }
                for r in self.get_all_sorted()
            ],
            'total': self.size(),
            'stats': self.get_queue_stats()
        }


def create_triage_queue() -> TriageQueue:
    """
    工厂函数：创建分诊队列

    Returns:
        TriageQueue 实例
    """
    return TriageQueue()


def merge_queues(*queues: TriageQueue) -> TriageQueue:
    """
    合并多个分诊队列

    Args:
        *queues: 要合并的分诊队列

    Returns:
        合并后的新队列
    """
    merged = create_triage_queue()
    for queue in queues:
        for item in queue.get_all_sorted():
            merged.add_prescription(item)
    return merged


if __name__ == "__main__":
    # 演示用法
    from data_models import RiskFactor, TriageResult as TR, PushStatus as PS

    queue = create_triage_queue()

    # 添加一些测试数据
    test_data = [
        ("RX001", 75, RiskLevel.HIGH),
        ("RX002", 80, RiskLevel.HIGH),
        ("RX003", 55, RiskLevel.MEDIUM),
        ("RX004", 45, RiskLevel.MEDIUM),
        ("RX005", 25, RiskLevel.LOW),
        ("RX006", 15, RiskLevel.LOW),
        ("RX007", 35, RiskLevel.LOW),
    ]

    for rx_id, score, level in test_data:
        risk_result = RiskResult(
            prescription_id=rx_id,
            risk_score=score,
            risk_level=level,
            factors=[RiskFactor.CONTRAINDICATED],
            matched_rules=[],
            triage_result=TR.HIGH if level == RiskLevel.HIGH else (TR.MEDIUM if level == RiskLevel.MEDIUM else TR.LOW),
            push_status=PS.PUSHED if level != RiskLevel.LOW else PS.SKIPPED
        )
        queue.add_prescription(risk_result)

    print("=== 全部队列（已排序）===")
    for item in queue.get_all_sorted():
        print(f"  {item.prescription_id}: score={item.risk_score}, level={item.risk_level.value}")

    print("\n=== 统计信息 ===")
    stats = queue.get_queue_stats()
    print(f"  总数: {stats['total']}")
    print(f"  HIGH: {stats['high_count']}, MEDIUM: {stats['medium_count']}, LOW: {stats['low_count']}")

    # 测试移除
    queue.remove_prescription("RX003")
    print("\n=== 移除 RX003 后 ===")
    print(f"  总数: {queue.size()}")

    print("\n=== JSON 输出 ===")
    import json
    print(json.dumps(queue.to_dict(), indent=2, ensure_ascii=False))