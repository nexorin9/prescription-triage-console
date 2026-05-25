"""
优先队列排序模块单元测试
"""

import json
from datetime import datetime
from pathlib import Path
from typing import List

import pytest
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src" / "python"))

from triage_queue import TriageQueue, create_triage_queue, merge_queues
from data_models import (
    RiskResult, RiskLevel, RiskFactor,
    TriageResult as TR, PushStatus as PS,
    RuleMatch
)


@pytest.fixture
def sample_risk_result():
    """创建样本风险结果"""
    def make_result(rx_id: str, score: int, level: RiskLevel) -> RiskResult:
        return RiskResult(
            prescription_id=rx_id,
            risk_score=score,
            risk_level=level,
            factors=[RiskFactor.CONTRAINDICATED],
            matched_rules=[
                RuleMatch(
                    rule_id="CAP001",
                    rule_type="contraindicated",
                    severity="HIGH",
                    matched_drugs=["WARFARIN", "ASPIRIN"],
                    description="华法林与阿司匹林联用"
                )
            ],
            triage_result=TR.HIGH if level == RiskLevel.HIGH else (TR.MEDIUM if level == RiskLevel.MEDIUM else TR.LOW),
            push_status=PS.PUSHED if level != RiskLevel.LOW else PS.SKIPPED
        )
    return make_result


@pytest.fixture
def triage_queue():
    """创建空的分诊队列"""
    return create_triage_queue()


@pytest.fixture
def populated_queue(triage_queue, sample_risk_result):
    """创建带有数据的队列"""
    # HIGH risk
    triage_queue.add_prescription(sample_risk_result("RX001", 75, RiskLevel.HIGH))
    triage_queue.add_prescription(sample_risk_result("RX002", 85, RiskLevel.HIGH))

    # MEDIUM risk
    triage_queue.add_prescription(sample_risk_result("RX003", 55, RiskLevel.MEDIUM))
    triage_queue.add_prescription(sample_risk_result("RX004", 45, RiskLevel.MEDIUM))

    # LOW risk
    triage_queue.add_prescription(sample_risk_result("RX005", 25, RiskLevel.LOW))
    triage_queue.add_prescription(sample_risk_result("RX006", 15, RiskLevel.LOW))
    triage_queue.add_prescription(sample_risk_result("RX007", 35, RiskLevel.LOW))

    return triage_queue


class TestTriageQueueInit:
    """测试分诊队列初始化"""

    def test_create_empty_queue(self, triage_queue):
        """测试创建空队列"""
        assert triage_queue.size() == 0
        assert triage_queue.is_empty() is True

    def test_factory_function(self):
        """测试工厂函数"""
        queue = create_triage_queue()
        assert isinstance(queue, TriageQueue)


class TestAddPrescription:
    """测试添加处方"""

    def test_add_single_prescription(self, triage_queue, sample_risk_result):
        """测试添加单条处方"""
        result = sample_risk_result("RX001", 75, RiskLevel.HIGH)
        triage_queue.add_prescription(result)

        assert triage_queue.size() == 1
        assert triage_queue.is_empty() is False

    def test_add_multiple_prescriptions(self, triage_queue, sample_risk_result):
        """测试添加多条处方"""
        for i in range(5):
            result = sample_risk_result(f"RX{i:03d}", 50 + i * 10, RiskLevel.MEDIUM)
            triage_queue.add_prescription(result)

        assert triage_queue.size() == 5


class TestGetQueues:
    """测试获取各风险等级队列"""

    def test_get_high_risk_queue(self, populated_queue):
        """测试获取 HIGH 风险队列"""
        high_queue = populated_queue.get_high_risk_queue()
        assert len(high_queue) == 2

    def test_get_medium_risk_queue(self, populated_queue):
        """测试获取 MEDIUM 风险队列"""
        medium_queue = populated_queue.get_medium_risk_queue()
        assert len(medium_queue) == 2

    def test_get_low_risk_queue(self, populated_queue):
        """测试获取 LOW 风险队列"""
        low_queue = populated_queue.get_low_risk_queue()
        assert len(low_queue) == 3

    def test_get_all_sorted(self, populated_queue):
        """测试获取全部排序队列"""
        all_sorted = populated_queue.get_all_sorted()

        # 验证排序：HIGH > MEDIUM > LOW
        assert len(all_sorted) == 7

        # 前两个应该是 HIGH
        assert all_sorted[0].risk_level == RiskLevel.HIGH
        assert all_sorted[1].risk_level == RiskLevel.HIGH

        # 中间两个应该是 MEDIUM
        assert all_sorted[2].risk_level == RiskLevel.MEDIUM
        assert all_sorted[3].risk_level == RiskLevel.MEDIUM

        # 后三个应该是 LOW
        assert all_sorted[4].risk_level == RiskLevel.LOW
        assert all_sorted[5].risk_level == RiskLevel.LOW
        assert all_sorted[6].risk_level == RiskLevel.LOW


class TestSorting:
    """测试排序逻辑"""

    def test_high_risk_sorted_by_score(self, triage_queue, sample_risk_result):
        """测试 HIGH 风险队列内按分数降序"""
        triage_queue.add_prescription(sample_risk_result("RX001", 75, RiskLevel.HIGH))
        triage_queue.add_prescription(sample_risk_result("RX002", 85, RiskLevel.HIGH))
        triage_queue.add_prescription(sample_risk_result("RX003", 80, RiskLevel.HIGH))

        high_queue = triage_queue.get_high_risk_queue()
        # 85 分的应该在最前面
        assert high_queue[0].prescription_id == "RX002"
        assert high_queue[1].prescription_id == "RX003"
        assert high_queue[2].prescription_id == "RX001"

    def test_same_level_different_scores(self, triage_queue, sample_risk_result):
        """测试同一风险等级不同分数的排序"""
        triage_queue.add_prescription(sample_risk_result("RX001", 30, RiskLevel.LOW))
        triage_queue.add_prescription(sample_risk_result("RX002", 15, RiskLevel.LOW))
        triage_queue.add_prescription(sample_risk_result("RX003", 25, RiskLevel.LOW))

        low_queue = triage_queue.get_low_risk_queue()
        # 30 分的应该在最前面
        assert low_queue[0].prescription_id == "RX001"
        assert low_queue[1].prescription_id == "RX003"
        assert low_queue[2].prescription_id == "RX002"


class TestRemovePrescription:
    """测试移除处方"""

    def test_remove_existing_prescription(self, populated_queue):
        """测试移除存在的处方"""
        result = populated_queue.remove_prescription("RX003")
        assert result is True
        assert populated_queue.size() == 6

    def test_remove_nonexistent_prescription(self, populated_queue):
        """测试移除不存在的处方"""
        result = populated_queue.remove_prescription("RX999")
        assert result is False
        assert populated_queue.size() == 7

    def test_remove_from_high_risk_queue(self, populated_queue):
        """测试从 HIGH 队列移除"""
        result = populated_queue.remove_prescription("RX001")
        assert result is True

        high_queue = populated_queue.get_high_risk_queue()
        assert len(high_queue) == 1
        assert high_queue[0].prescription_id == "RX002"

    def test_remove_from_low_risk_queue(self, populated_queue):
        """测试从 LOW 队列移除"""
        result = populated_queue.remove_prescription("RX005")
        assert result is True

        low_queue = populated_queue.get_low_risk_queue()
        assert len(low_queue) == 2


class TestGetById:
    """测试根据 ID 获取处方"""

    def test_get_existing_prescription(self, populated_queue):
        """测试获取存在的处方"""
        result = populated_queue.get_by_id("RX003")
        assert result is not None
        assert result.prescription_id == "RX003"

    def test_get_nonexistent_prescription(self, populated_queue):
        """测试获取不存在的处方"""
        result = populated_queue.get_by_id("RX999")
        assert result is None


class TestUpdatePrescription:
    """测试更新处方"""

    def test_update_existing_prescription(self, populated_queue, sample_risk_result):
        """测试更新已存在的处方"""
        new_result = sample_risk_result("RX003", 90, RiskLevel.HIGH)
        result = populated_queue.update_prescription(new_result)

        assert result is True
        # RX003 应该已经从 MEDIUM 移到 HIGH
        high_queue = populated_queue.get_high_risk_queue()
        high_ids = [r.prescription_id for r in high_queue]
        assert "RX003" in high_ids

        medium_queue = populated_queue.get_medium_risk_queue()
        medium_ids = [r.prescription_id for r in medium_queue]
        assert "RX003" not in medium_ids


class TestQueueStats:
    """测试队列统计"""

    def test_empty_queue_stats(self, triage_queue):
        """测试空队列统计"""
        stats = triage_queue.get_queue_stats()

        assert stats['total'] == 0
        assert stats['high_count'] == 0
        assert stats['medium_count'] == 0
        assert stats['low_count'] == 0

    def test_populated_queue_stats(self, populated_queue):
        """测试带数据队列统计"""
        stats = populated_queue.get_queue_stats()

        assert stats['total'] == 7
        assert stats['high_count'] == 2
        assert stats['medium_count'] == 2
        assert stats['low_count'] == 3

    def test_stats_caching(self, triage_queue, sample_risk_result):
        """测试统计缓存"""
        # 添加一条数据
        triage_queue.add_prescription(sample_risk_result("RX001", 75, RiskLevel.HIGH))

        stats1 = triage_queue.get_queue_stats()
        stats2 = triage_queue.get_queue_stats()

        # 应该返回相同的结果（缓存）
        assert stats1['high_count'] == stats2['high_count']


class TestClear:
    """测试清空队列"""

    def test_clear_queue(self, populated_queue):
        """测试清空队列"""
        populated_queue.clear()

        assert populated_queue.size() == 0
        assert populated_queue.is_empty() is True


class TestToDict:
    """测试转换为字典"""

    def test_empty_queue_to_dict(self, triage_queue):
        """测试空队列转字典"""
        d = triage_queue.to_dict()

        assert 'queue' in d
        assert 'total' in d
        assert 'stats' in d
        assert d['total'] == 0

    def test_populated_queue_to_dict(self, populated_queue):
        """测试带数据队列转字典"""
        d = populated_queue.to_dict()

        assert d['total'] == 7
        assert len(d['queue']) == 7

        # 检查第一条是 HIGH risk
        first_item = d['queue'][0]
        assert first_item['risk_level'] == 'HIGH'

    def test_to_dict_json_serializable(self, populated_queue):
        """测试字典可 JSON 序列化"""
        d = populated_queue.to_dict()

        # 不应该抛出异常
        json_str = json.dumps(d, ensure_ascii=False)
        assert len(json_str) > 0


class TestMergeQueues:
    """测试合并队列"""

    def test_merge_empty_queues(self):
        """测试合并空队列"""
        merged = merge_queues(create_triage_queue(), create_triage_queue())
        assert merged.size() == 0

    def test_merge_two_queues(self, sample_risk_result):
        """测试合并两个队列"""
        queue1 = create_triage_queue()
        queue1.add_prescription(sample_risk_result("RX001", 75, RiskLevel.HIGH))

        queue2 = create_triage_queue()
        queue2.add_prescription(sample_risk_result("RX002", 55, RiskLevel.MEDIUM))

        merged = merge_queues(queue1, queue2)

        assert merged.size() == 2
        assert merged.get_high_risk_queue()[0].prescription_id == "RX001"
        assert merged.get_medium_risk_queue()[0].prescription_id == "RX002"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])