"""
规则配置管理器和热更新模块单元测试
"""

import os
import json
import tempfile
import time
import threading
from pathlib import Path

import pytest
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src" / "python"))

from rules_config_manager import RulesConfigManager, create_rules_config_manager
from rules_loader import DrugSafetyRules


@pytest.fixture
def temp_rules_file():
    """创建临时规则文件"""
    with tempfile.NamedTemporaryFile(
        mode='w',
        suffix='.json',
        delete=False,
        encoding='utf-8'
    ) as f:
        test_rules = {
            "rule_version": "1.0.0",
            "updated_at": "2025-01-15",
            "description": "测试规则库",
            "contraindicated_drug_pairs": [
                {
                    "rule_id": "CAP001",
                    "drug_codes": ["WARFARIN", "ASPIRIN"],
                    "description": "华法林与阿司匹林联用",
                    "severity": "HIGH",
                    "condition": "两药同时存在即为禁忌",
                    "clinical_evidence": "增加出血风险"
                }
            ],
            "dose_limits": {
                "METHOTREXATE": {
                    "max_single_dose_mg": 2.5,
                    "max_daily_dose_mg": 10,
                    "unit": "mg",
                    "route": "oral",
                    "monitoring": "每周血常规"
                }
            },
            "hepatic_contraindications": [],
            "renal_contraindications": [],
            "severity_weights": {"HIGH": 40, "MEDIUM": 20, "LOW": 10}
        }
        json.dump(test_rules, f)
        temp_path = f.name
    yield temp_path
    # 清理
    os.unlink(temp_path)
    backup_dir = os.path.join(os.path.dirname(temp_path), "rules_backup")
    if os.path.exists(backup_dir):
        import shutil
        shutil.rmtree(backup_dir)
    changelog = os.path.join(os.path.dirname(temp_path), "rules_changelog.json")
    if os.path.exists(changelog):
        os.unlink(changelog)


@pytest.fixture
def rules_config_manager(temp_rules_file):
    """创建规则配置管理器"""
    return create_rules_config_manager(temp_rules_file)


class TestRulesConfigManagerInit:
    """测试规则配置管理器初始化"""

    def test_create_manager(self, temp_rules_file):
        """测试创建配置管理器"""
        manager = create_rules_config_manager(temp_rules_file)
        assert manager is not None
        assert manager._json_path == temp_rules_file

    def test_load_rules_on_init(self, temp_rules_file):
        """测试初始化时加载规则"""
        manager = RulesConfigManager(temp_rules_file)
        assert manager.get_rules_version() == "1.0.0"

    def test_no_rules_initially(self):
        """测试未提供路径时初始为空"""
        manager = RulesConfigManager()
        assert manager.get_rules() is None


class TestRulesVersionAndHash:
    """测试规则版本和哈希"""

    def test_get_rules_version(self, rules_config_manager):
        """测试获取规则版本"""
        assert rules_config_manager.get_rules_version() == "1.0.0"

    def test_get_rules_hash(self, rules_config_manager):
        """测试获取规则哈希"""
        hash1 = rules_config_manager.get_rules_hash()
        assert hash1 is not None
        assert len(hash1) == 32  # MD5 hash length

    def test_hash_changes_on_update(self, temp_rules_file):
        """测试规则更新后哈希变化"""
        manager = create_rules_config_manager(temp_rules_file)
        hash1 = manager.get_rules_hash()

        # 修改规则文件
        with open(temp_rules_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        data['rule_version'] = "1.0.1"
        with open(temp_rules_file, 'w', encoding='utf-8') as f:
            json.dump(data, f)

        manager.reload_rules()
        hash2 = manager.get_rules_hash()

        assert hash1 != hash2


class TestReloadRules:
    """测试规则热更新"""

    def test_manual_reload(self, rules_config_manager):
        """测试手动触发热更新"""
        old_version = rules_config_manager.get_rules_version()

        # 修改文件
        with open(rules_config_manager._json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        data['rule_version'] = "2.0.0"
        with open(rules_config_manager._json_path, 'w', encoding='utf-8') as f:
            json.dump(data, f)

        # 触发热更新
        rules_config_manager.reload_rules()

        assert rules_config_manager.get_rules_version() == "2.0.0"

    def test_reload_triggers_callback(self, rules_config_manager):
        """测试热更新触发回调"""
        callback_triggered = []

        def callback(rules):
            callback_triggered.append(rules.rule_version)

        rules_config_manager.register_callback(callback)

        # 修改文件并触发更新
        with open(rules_config_manager._json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        data['rule_version'] = "2.0.0"
        with open(rules_config_manager._json_path, 'w', encoding='utf-8') as f:
            json.dump(data, f)

        rules_config_manager.reload_rules()

        assert len(callback_triggered) == 1
        assert callback_triggered[0] == "2.0.0"


class TestWatchConfig:
    """测试配置文件监控"""

    def test_watch_returns_immediately(self, rules_config_manager):
        """测试 watch 立即返回不阻塞"""
        rules_config_manager.watch_config(poll_interval=0.5)
        # 等待一小段时间确认线程已启动
        time.sleep(0.3)
        assert rules_config_manager._watch_thread is not None
        assert rules_config_manager._watch_thread.is_alive()

        rules_config_manager.stop_watching()

    def test_auto_reload_when_file_changes(self, temp_rules_file):
        """测试文件变化时自动重载"""
        manager = create_rules_config_manager(temp_rules_file)
        manager.watch_config(poll_interval=0.2)

        # 等待监控启动
        time.sleep(0.3)

        # 修改文件
        with open(temp_rules_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        data['rule_version'] = "3.0.0"
        with open(temp_rules_file, 'w', encoding='utf-8') as f:
            json.dump(data, f)

        # 等待自动重载触发
        time.sleep(1.0)

        assert manager.get_rules_version() == "3.0.0"

        manager.stop_watching()


class TestChangelog:
    """测试变更日志"""

    def test_get_changelog_empty(self, rules_config_manager):
        """测试空变更日志"""
        changelog = rules_config_manager.get_changelog()
        assert isinstance(changelog, list)

    def test_reload_records_change(self, temp_rules_file):
        """测试热更新记录变更"""
        manager = create_rules_config_manager(temp_rules_file)

        # 修改文件
        with open(temp_rules_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        data['rule_version'] = "1.1.0"
        with open(temp_rules_file, 'w', encoding='utf-8') as f:
            json.dump(data, f)

        manager.reload_rules()

        changelog = manager.get_changelog()
        assert len(changelog) >= 1


class TestBackup:
    """测试备份功能"""

    def test_get_backup_dir(self, rules_config_manager):
        """测试获取备份目录"""
        backup_dir = rules_config_manager.get_backup_dir()
        assert backup_dir.name == "rules_backup"

    def test_list_backups_empty(self, rules_config_manager):
        """测试列出备份（空）"""
        backups = rules_config_manager.list_backups()
        assert isinstance(backups, list)


class TestConfigInfo:
    """测试配置信息"""

    def test_get_config_info(self, rules_config_manager):
        """测试获取配置信息"""
        info = rules_config_manager.get_config_info()

        assert 'config_path' in info
        assert 'version' in info
        assert 'hash' in info
        assert info['version'] == "1.0.0"
        assert len(info['hash']) == 32


if __name__ == "__main__":
    pytest.main([__file__, "-v"])