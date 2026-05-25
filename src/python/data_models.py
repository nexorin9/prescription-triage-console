"""
数据模型
对应 TypeScript Prescription/DrugItem/RiskResult 等接口
"""

from dataclasses import dataclass, field
from typing import List, Optional
from enum import Enum


class RiskFactor(str, Enum):
    """风险因子枚举"""
    CONTRAINDICATED = 'CONTRAINDICATED'  # 禁忌联用
    DOSE_EXCEEDED = 'DOSE_EXCEEDED'       # 剂量超标
    HEPATIC = 'HEPATIC'                   # 肝功能禁忌
    RENAL = 'RENAL'                       # 肾功能禁忌


class RiskLevel(str, Enum):
    """风险等级"""
    HIGH = 'HIGH'     # ≥70
    MEDIUM = 'MEDIUM' # 40-69
    LOW = 'LOW'        # <40


class TriageResult(str, Enum):
    """分诊结果"""
    HIGH = 'HIGH'      # 高风险，优先审核
    MEDIUM = 'MEDIUM'  # 中风险，按序审核
    LOW = 'LOW'        # 低风险，自动通过


class PushStatus(str, Enum):
    """推送状态"""
    PENDING = 'PENDING'   # 待推送
    PUSHED = 'PUSHED'     # 已推送
    FAILED = 'FAILED'     # 推送失败
    SKIPPED = 'SKIPPED'   # 跳过（低风险）


@dataclass
class DrugItem:
    """药品项"""
    drug_code: str
    drug_name: str
    dose: float
    unit: str
    route: str


@dataclass
class RenalFunction:
    """肾功能指标（同时包含肝功能指标，用于综合评估）"""
    eGFR: Optional[float] = None       # 估算肾小球滤过率 (mL/min/1.73m²)
    creatinine: Optional[float] = None  # 肌酐 (μmol/L)
    urea: Optional[float] = None       # 尿素 (mmol/L)
    # 肝功能指标
    ALT: Optional[float] = None        # 丙氨酸氨基转移酶 (U/L)
    AST: Optional[float] = None        # 天门冬氨酸氨基转移酶 (U/L)


@dataclass
class Prescription:
    """处方数据"""
    prescription_id: str
    patient_id: str
    drug_list: List[DrugItem]
    renal_function: RenalFunction
    create_time: str


@dataclass
class RuleMatch:
    """规则匹配结果"""
    rule_id: str
    rule_type: str  # 'contraindicated' | 'dose_exceeded' | 'hepatic' | 'renal'
    severity: str  # 'high' | 'medium' | 'low'
    matched_drugs: List[str]
    description: str


@dataclass
class RiskResult:
    """风险评分结果"""
    prescription_id: str
    risk_score: int  # 0-100
    risk_level: RiskLevel
    factors: List[RiskFactor]
    matched_rules: List[RuleMatch]
    triage_result: TriageResult
    push_status: PushStatus


@dataclass
class WebSocketMessage:
    """WebSocket 消息"""
    type: str  # 'high_risk' | 'queue_update' | 'pharmacist_notification'
    prescription_id: Optional[str] = None
    risk_level: Optional[str] = None
    payload: Optional[dict] = None
    timestamp: str = ''


@dataclass
class TriageQueueStats:
    """分诊队列统计"""
    high_count: int = 0
    medium_count: int = 0
    low_count: int = 0
    avg_wait_time_ms: float = 0.0
    last_updated: str = ''


@dataclass
class PharmacistAction:
    """药师处理操作"""
    prescription_id: str
    pharmacist_id: str
    action: str  # 'approved' | 'deferred' | 'rejected'
    note: Optional[str] = None
    duration_ms: int = 0
    timestamp: str = ''


@dataclass
class AuditEntry:
    """审计日志条目"""
    timestamp: str
    prescription_id: str
    risk_score: int
    risk_level: RiskLevel
    matched_rules: List[RuleMatch]
    pharmacist_action: Optional[PharmacistAction] = None
    duration_ms: int = 0