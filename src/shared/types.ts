/**
 * 共享类型定义
 * 供 Node.js API 层和 Python 模块共用
 */

// 药品项
export interface DrugItem {
  drug_code: string;
  drug_name: string;
  dose: number;
  unit: string;
  route: string;
}

// 处方数据
export interface Prescription {
  prescription_id: string;
  patient_id: string;
  drug_list: DrugItem[];
  renal_function: RenalFunction;
  create_time: string;
}

// 肾功能指标
export interface RenalFunction {
  eGFR?: number;        // 估算肾小球滤过率 (mL/min/1.73m²)
  creatinine?: number;  // 肌酐 (μmol/L)
  urea?: number;        // 尿素 (mmol/L)
}

// 规则匹配结果
export interface RuleMatch {
  rule_id: string;
  rule_type: 'contraindicated' | 'dose_exceeded' | 'hepatic' | 'renal';
  severity: 'high' | 'medium' | 'low';
  matched_drugs: string[];
  description: string;
}

// 风险评分结果
export interface RiskResult {
  prescription_id: string;
  risk_score: number;        // 0-100
  risk_level: RiskLevel;
  factors: RiskFactor[];
  matched_rules: RuleMatch[];
  triage_result: TriageResult;
  push_status: PushStatus;
}

// 风险因子枚举
export enum RiskFactor {
  CONTRAINDICATED = 'CONTRAINDICATED',  // 禁忌联用
  DOSE_EXCEEDED = 'DOSE_EXCEEDED',      // 剂量超标
  HEPATIC = 'HEPATIC',                  // 肝功能禁忌
  RENAL = 'RENAL'                       // 肾功能禁忌
}

// 风险等级
export enum RiskLevel {
  HIGH = 'HIGH',      // ≥70
  MEDIUM = 'MEDIUM',  // 40-69
  LOW = 'LOW'         // <40
}

// 分诊结果
export enum TriageResult {
  HIGH = 'HIGH',    // 高风险，优先审核
  MEDIUM = 'MEDIUM', // 中风险，按序审核
  LOW = 'LOW'       // 低风险，自动通过
}

// 推送状态
export enum PushStatus {
  PENDING = 'PENDING',    // 待推送
  PUSHED = 'PUSHED',      // 已推送
  FAILED = 'FAILED',      // 推送失败
  SKIPPED = 'SKIPPED'     // 跳过（低风险）
}

// WebSocket 消息
export interface WebSocketMessage {
  type: 'high_risk' | 'queue_update' | 'pharmacist_notification';
  prescription_id?: string;
  risk_level?: RiskLevel;
  payload?: unknown;
  timestamp: string;
}

// 分诊队列统计
export interface TriageQueueStats {
  high_count: number;
  medium_count: number;
  low_count: number;
  avg_wait_time_ms: number;
  last_updated: string;
}

// 药师处理操作
export interface PharmacistAction {
  prescription_id: string;
  pharmacist_id: string;
  action: 'approved' | 'deferred' | 'rejected';
  note?: string;
  duration_ms: number;
  timestamp: string;
}

// 审计日志条目
export interface AuditEntry {
  timestamp: string;
  prescription_id: string;
  risk_score: number;
  risk_level: RiskLevel;
  matched_rules: RuleMatch[];
  pharmacist_action?: PharmacistAction;
  duration_ms: number;
}