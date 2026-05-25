"""
规则配置加载器
从 drug_safety_rules.json 加载规则，支持热更新
"""

import json
import os
from typing import List, Dict, Optional
from dataclasses import dataclass, field


@dataclass
class ContraindicatedPair:
    """禁忌联用药对"""
    rule_id: str
    drug_codes: List[str]
    description: str
    severity: str
    condition: str
    clinical_evidence: str = ""


@dataclass
class DoseLimit:
    """剂量上限"""
    max_single_dose_mg: float
    max_daily_dose_mg: float
    unit: str
    route: str
    monitoring: str = ""


@dataclass
class HepaticContraindication:
    """肝功能禁忌规则"""
    rule_id: str
    drug_codes: List[str]
    condition: str
    threshold: dict
    severity: str
    description: str


@dataclass
class RenalContraindication:
    """肾功能禁忌规则"""
    rule_id: str
    drug_codes: List[str]
    condition: str
    threshold: dict
    severity: str
    description: str


@dataclass
class DrugSafetyRules:
    """药品安全规则库"""
    rule_version: str
    updated_at: str
    description: str
    contraindicated_pairs: List[ContraindicatedPair] = field(default_factory=list)
    dose_limits: Dict[str, DoseLimit] = field(default_factory=dict)
    hepatic_contraindications: List[HepaticContraindication] = field(default_factory=list)
    renal_contraindications: List[RenalContraindication] = field(default_factory=list)
    severity_weights: Dict[str, int] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict) -> 'DrugSafetyRules':
        """从字典创建规则对象"""
        # 转换禁忌联用药对
        contraindicated_pairs = []
        for pair in data.get('contraindicated_drug_pairs', []):
            contraindicated_pairs.append(ContraindicatedPair(
                rule_id=pair['rule_id'],
                drug_codes=pair['drug_codes'],
                description=pair['description'],
                severity=pair['severity'],
                condition=pair['condition'],
                clinical_evidence=pair.get('clinical_evidence', '')
            ))

        # 转换剂量上限
        dose_limits = {}
        for drug_code, limit_data in data.get('dose_limits', {}).items():
            # 甲氨蝶呤等药品可能使用 max_weekly_dose_mg 而不是 max_daily_dose_mg
            max_daily = limit_data.get('max_daily_dose_mg') or limit_data.get('max_weekly_dose_mg', 0)
            dose_limits[drug_code] = DoseLimit(
                max_single_dose_mg=limit_data['max_single_dose_mg'],
                max_daily_dose_mg=max_daily,
                unit=limit_data['unit'],
                route=limit_data['route'],
                monitoring=limit_data.get('monitoring', '')
            )

        # 转换肝功能禁忌规则
        hepatic_contraindications = []
        for rule in data.get('hepatic_contraindications', []):
            hepatic_contraindications.append(HepaticContraindication(
                rule_id=rule['rule_id'],
                drug_codes=rule['drug_codes'],
                condition=rule['condition'],
                threshold=rule['threshold'],
                severity=rule['severity'],
                description=rule['description']
            ))

        # 转换肾功能禁忌规则
        renal_contraindications = []
        for rule in data.get('renal_contraindications', []):
            renal_contraindications.append(RenalContraindication(
                rule_id=rule['rule_id'],
                drug_codes=rule['drug_codes'],
                condition=rule['condition'],
                threshold=rule['threshold'],
                severity=rule['severity'],
                description=rule['description']
            ))

        return cls(
            rule_version=data.get('rule_version', ''),
            updated_at=data.get('updated_at', ''),
            description=data.get('description', ''),
            contraindicated_pairs=contraindicated_pairs,
            dose_limits=dose_limits,
            hepatic_contraindications=hepatic_contraindications,
            renal_contraindications=renal_contraindications,
            severity_weights=data.get('severity_weights', {})
        )


class RulesLoader:
    """规则加载器，支持热更新"""

    def __init__(self, json_path: Optional[str] = None):
        self.json_path: Optional[str] = json_path
        self._rules: Optional[DrugSafetyRules] = None
        self._rules_hash: Optional[str] = None
        self._file_mtime: Optional[float] = None

        if json_path:
            self.load_rules(json_path)

    def load_rules(self, json_path: str) -> DrugSafetyRules:
        """从 JSON 文件加载规则"""
        if not os.path.exists(json_path):
            raise FileNotFoundError(f"规则文件不存在: {json_path}")

        with open(json_path, 'r', encoding='utf-8') as f:
            data = json.load(f)

        self._rules = DrugSafetyRules.from_dict(data)
        self.json_path = json_path
        self._file_mtime = os.path.getmtime(json_path)
        self._rules_hash = self._compute_hash(data)

        return self._rules

    def reload_rules(self) -> DrugSafetyRules:
        """热更新：重新加载规则文件"""
        if not self.json_path:
            raise ValueError("未设置规则文件路径")

        # 检查文件是否真的变化了
        current_mtime = os.path.getmtime(self.json_path)
        if current_mtime == self._file_mtime:
            return self._rules

        # 备份旧规则
        self._backup_rules()

        # 重新加载
        return self.load_rules(self.json_path)

    def _compute_hash(self, data: dict) -> str:
        """计算规则内容的哈希值"""
        import hashlib
        content = json.dumps(data, sort_keys=True, ensure_ascii=False)
        return hashlib.md5(content.encode('utf-8')).hexdigest()

    def _backup_rules(self) -> None:
        """备份旧规则到 rules_backup/ 目录"""
        if not self.json_path or not self._rules:
            return

        backup_dir = os.path.join(os.path.dirname(self.json_path), 'rules_backup')
        os.makedirs(backup_dir, exist_ok=True)

        from datetime import datetime
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        backup_file = os.path.join(backup_dir, f'rules_backup_{timestamp}.json')

        with open(self.json_path, 'r', encoding='utf-8') as f:
            old_data = json.load(f)

        with open(backup_file, 'w', encoding='utf-8') as f:
            json.dump(old_data, f, ensure_ascii=False, indent=2)

    def get_contraindicated_pairs(self) -> List[tuple]:
        """返回禁忌联用药对列表 (rule_id, drug_codes, severity)"""
        if not self._rules:
            return []

        return [
            (pair.rule_id, pair.drug_codes, pair.severity)
            for pair in self._rules.contraindicated_pairs
        ]

    def get_dose_limits(self) -> Dict[str, DoseLimit]:
        """返回剂量上限映射 {drug_code: DoseLimit}"""
        if not self._rules:
            return {}

        return self._rules.dose_limits

    def get_hepatic_contraindications(self) -> List[HepaticContraindication]:
        """返回肝功能禁忌规则列表"""
        if not self._rules:
            return []

        return self._rules.hepatic_contraindications

    def get_renal_contraindications(self) -> List[RenalContraindication]:
        """返回肾功能禁忌规则列表"""
        if not self._rules:
            return []

        return self._rules.renal_contraindications

    def get_severity_weights(self) -> Dict[str, int]:
        """返回严重度权重"""
        if not self._rules:
            return {}

        return self._rules.severity_weights

    def get_rules_version(self) -> str:
        """返回规则版本号"""
        if not self._rules:
            return ""
        return self._rules.rule_version

    def get_rules_hash(self) -> str:
        """返回规则内容哈希"""
        return self._rules_hash or ""

    @property
    def rules(self) -> Optional[DrugSafetyRules]:
        """获取当前加载的规则"""
        return self._rules