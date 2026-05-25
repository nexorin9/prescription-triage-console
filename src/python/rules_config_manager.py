"""
规则配置管理和热更新模块
支持规则 JSON 热更新，无需重启服务
"""

import os
import time
import threading
from typing import Optional, Callable, Dict, Any
from pathlib import Path

from rules_loader import RulesLoader, DrugSafetyRules


class RulesConfigManager:
    """
    规则配置管理器
    支持文件监控、自动热更新、版本管理
    """

    def __init__(self, json_path: Optional[str] = None):
        """
        初始化规则配置管理器

        Args:
            json_path: 规则 JSON 文件路径
        """
        self._loader: Optional[RulesLoader] = None
        self._watch_thread: Optional[threading.Thread] = None
        self._stop_watching: bool = False
        self._last_triggered: Optional[float] = None
        self._callbacks: list = []
        self._changelog: list = []
        self._json_path: Optional[str] = json_path

        if json_path:
            self._loader = RulesLoader(json_path)
            self._load_changelog()

    def _load_changelog(self) -> None:
        """加载变更日志"""
        changelog_path = self._get_changelog_path()
        if changelog_path.exists():
            import json
            try:
                with open(changelog_path, 'r', encoding='utf-8') as f:
                    self._changelog = json.load(f)
            except (json.JSONDecodeError, IOError):
                self._changelog = []

    def _get_changelog_path(self) -> Path:
        """获取变更日志文件路径"""
        if not self._json_path:
            return Path("rules_changelog.json")
        return Path(self._json_path).parent / "rules_changelog.json"

    def _save_changelog(self) -> None:
        """保存变更日志"""
        import json
        changelog_path = self._get_changelog_path()
        with open(changelog_path, 'w', encoding='utf-8') as f:
            json.dump(self._changelog[-100:], f, ensure_ascii=False, indent=2)  # 保留最近100条

    def load_rules(self, json_path: str) -> DrugSafetyRules:
        """
        加载规则

        Args:
            json_path: 规则 JSON 文件路径

        Returns:
            加载的规则对象
        """
        self._json_path = json_path
        self._loader = RulesLoader(json_path)
        self._load_changelog()
        return self._loader.rules

    def reload_rules(self) -> DrugSafetyRules:
        """
        手动触发热更新

        Returns:
            更新后的规则对象
        """
        if not self._loader:
            raise ValueError("未初始化规则加载器")

        old_hash = self._loader.get_rules_hash()
        old_version = self._loader.get_rules_version()

        updated_rules = self._loader.reload_rules()

        new_hash = self._loader.get_rules_hash()
        new_version = self._loader.get_rules_version()

        # 记录变更
        if old_hash != new_hash:
            self._record_change(old_version, new_version, old_hash, new_hash)

        # 触发回调
        self._trigger_callbacks()

        return updated_rules

    def _record_change(
        self,
        old_version: str,
        new_version: str,
        old_hash: str,
        new_hash: str
    ) -> None:
        """记录规则变更"""
        from datetime import datetime

        change_entry = {
            'timestamp': datetime.now().isoformat(),
            'old_version': old_version,
            'new_version': new_version,
            'old_hash': old_hash,
            'new_hash': new_hash
        }
        self._changelog.append(change_entry)
        self._save_changelog()

    def watch_config(
        self,
        json_path: Optional[str] = None,
        poll_interval: float = 2.0
    ) -> None:
        """
        启动配置文件监控线程

        Args:
            json_path: 规则 JSON 文件路径（可选）
            poll_interval: 轮询间隔（秒）
        """
        if json_path:
            self._json_path = json_path

        if not self._json_path:
            raise ValueError("未设置规则 JSON 文件路径")

        self._stop_watching = False

        if self._watch_thread and self._watch_thread.is_alive():
            return  # 已经在监控

        self._watch_thread = threading.Thread(
            target=self._watch_loop,
            args=(poll_interval,),
            daemon=True
        )
        self._watch_thread.start()

    def _watch_loop(self, poll_interval: float) -> None:
        """监控循环"""
        last_mtime = os.path.getmtime(self._json_path) if os.path.exists(self._json_path) else 0

        while not self._stop_watching:
            try:
                if os.path.exists(self._json_path):
                    current_mtime = os.path.getmtime(self._json_path)
                    if current_mtime != last_mtime:
                        last_mtime = current_mtime
                        self._last_triggered = time.time()
                        self.reload_rules()
            except OSError:
                pass

            time.sleep(poll_interval)

    def stop_watching(self) -> None:
        """停止监控"""
        self._stop_watching = True
        if self._watch_thread:
            self._watch_thread.join(timeout=5)

    def auto_reload(self) -> DrugSafetyRules:
        """
        自动重新加载（如有变化）

        Returns:
            更新后的规则对象（如有变化），否则返回当前规则
        """
        return self.reload_rules()

    def get_rules_version(self) -> str:
        """
        获取规则版本号

        Returns:
            规则版本号字符串
        """
        if not self._loader:
            return ""
        return self._loader.get_rules_version()

    def get_rules_hash(self) -> str:
        """
        获取规则内容哈希（用于判断是否变化）

        Returns:
            MD5 哈希字符串
        """
        if not self._loader:
            return ""
        return self._loader.get_rules_hash()

    def get_rules(self) -> Optional[DrugSafetyRules]:
        """获取当前规则对象"""
        if not self._loader:
            return None
        return self._loader.rules

    def get_changelog(self, limit: int = 50) -> list:
        """
        获取规则变更历史

        Args:
            limit: 返回条数限制

        Returns:
            变更历史列表
        """
        return self._changelog[-limit:]

    def register_callback(self, callback: Callable[[DrugSafetyRules], None]) -> None:
        """
        注册规则变更回调

        Args:
            callback: 回调函数，参数为更新后的规则对象
        """
        self._callbacks.append(callback)

    def _trigger_callbacks(self) -> None:
        """触发所有回调"""
        for callback in self._callbacks:
            try:
                if self._loader and self._loader.rules:
                    callback(self._loader.rules)
            except Exception:
                pass

    def get_backup_dir(self) -> Path:
        """
        获取备份目录路径

        Returns:
            备份目录 Path 对象
        """
        if not self._json_path:
            return Path("rules_backup")
        return Path(self._json_path).parent / "rules_backup"

    def list_backups(self) -> list:
        """
        列出所有备份文件

        Returns:
            备份文件列表（含时间戳）
        """
        backup_dir = self.get_backup_dir()
        if not backup_dir.exists():
            return []

        backups = []
        for f in backup_dir.glob("rules_backup_*.json"):
            backups.append({
                'filename': f.name,
                'path': str(f),
                'mtime': os.path.getmtime(f)
            })
        return sorted(backups, key=lambda x: x['mtime'], reverse=True)

    def restore_backup(self, backup_filename: str) -> DrugSafetyRules:
        """
        从备份恢复规则

        Args:
            backup_filename: 备份文件名（如 rules_backup_20250525_143000.json）

        Returns:
            恢复后的规则对象
        """
        backup_dir = self.get_backup_dir()
        backup_path = backup_dir / backup_filename

        if not backup_path.exists():
            raise FileNotFoundError(f"备份文件不存在: {backup_path}")

        import json
        with open(backup_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        # 写入当前规则文件
        with open(self._json_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        # 重新加载
        return self.reload_rules()

    def get_config_info(self) -> Dict[str, Any]:
        """
        获取配置信息

        Returns:
            配置信息字典
        """
        info = {
            'config_path': self._json_path,
            'version': self.get_rules_version(),
            'hash': self.get_rules_hash(),
            'backups': [b['filename'] for b in self.list_backups()[:5]],
            'last_triggered': self._last_triggered,
            'watching': self._watch_thread.is_alive() if self._watch_thread else False
        }
        return info


def create_rules_config_manager(json_path: str = None) -> RulesConfigManager:
    """
    工厂函数：创建规则配置管理器

    Args:
        json_path: 规则 JSON 文件路径

    Returns:
        RulesConfigManager 实例
    """
    return RulesConfigManager(json_path=json_path)


if __name__ == "__main__":
    # 演示用法
    import tempfile
    import shutil

    # 创建临时规则文件
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
        test_rules = {
            "rule_version": "1.0.0",
            "updated_at": "2025-01-01",
            "description": "测试规则",
            "contraindicated_drug_pairs": [],
            "dose_limits": {},
            "hepatic_contraindications": [],
            "renal_contraindications": [],
            "severity_weights": {"HIGH": 40, "MEDIUM": 20, "LOW": 10}
        }
        json.dump(test_rules, f)
        temp_path = f.name

    try:
        # 创建配置管理器
        manager = create_rules_config_manager(temp_path)
        print(f"版本: {manager.get_rules_version()}")
        print(f"哈希: {manager.get_rules_hash()}")

        # 修改文件触发热更新
        with open(temp_path, 'w', encoding='utf-8') as f:
            test_rules['rule_version'] = "1.0.1"
            json.dump(test_rules, f)

        # 手动触发重载
        manager.reload_rules()
        print(f"更新后版本: {manager.get_rules_version()}")

        info = manager.get_config_info()
        print(f"配置信息: {info}")
    finally:
        os.unlink(temp_path)
        shutil.rmtree("rules_backup", ignore_errors=True)