import { Router, Request, Response } from 'express';
import { v4 as uuidv4 } from 'uuid';

// Types (mirror from routes.ts for test isolation)
interface DrugItem {
  drug_code: string;
  drug_name: string;
  dose: number;
  unit: string;
  route: string;
}

interface RenalFunction {
  eGFR: number;
  creatinine: number;
  alt?: number;
  ast?: number;
}

interface Prescription {
  prescription_id: string;
  patient_id: string;
  drug_list: DrugItem[];
  renal_function: RenalFunction;
  create_time: string;
}

interface RuleMatch {
  rule_id: string;
  rule_type: string;
  severity: string;
  matched_drugs?: string[];
  description: string;
}

interface RiskResult {
  prescription_id: string;
  risk_score: number;
  risk_level: 'HIGH' | 'MEDIUM' | 'LOW';
  factors: string[];
  matched_rules: RuleMatch[];
  triage_result: 'HIGH' | 'MEDIUM' | 'LOW';
  push_status: 'PENDING' | 'PUSHED' | 'ACKNOWLEDGED';
}

interface TriageQueueStats {
  high_count: number;
  medium_count: number;
  low_count: number;
  avg_wait_time_ms: number;
  last_updated: string;
}

// Simulate risk evaluation (same logic as in routes.ts)
function simulateRiskEvaluation(prescription: Prescription): RiskResult {
  let riskScore = 0;
  const factors: string[] = [];
  const matchedRules: RuleMatch[] = [];

  const drugCodes = prescription.drug_list.map(d => d.drug_code);

  // Warfarin + Aspirin interaction
  if (drugCodes.includes('WARFARIN') && drugCodes.includes('ASPIRIN')) {
    riskScore += 40;
    factors.push('CONTRAINDICATED_DRUG_PAIR');
    matchedRules.push({
      rule_id: 'CI001',
      rule_type: 'contraindicated',
      severity: 'HIGH',
      matched_drugs: ['WARFARIN', 'ASPIRIN'],
      description: '华法林与阿司匹林联用增加出血风险'
    });
  }

  // ACEI + ARB interaction
  if (drugCodes.includes('ACEI') && drugCodes.includes('ARB')) {
    riskScore += 30;
    factors.push('CONTRAINDICATED_DRUG_PAIR');
    matchedRules.push({
      rule_id: 'CI002',
      rule_type: 'contraindicated',
      severity: 'HIGH',
      matched_drugs: ['ACEI', 'ARB'],
      description: 'ACEI与ARB联用可能加重低血压和肾功能损害'
    });
  }

  // Check hepatic contraindications
  if (prescription.renal_function.alt && prescription.renal_function.alt > 80) {
    const hepatotoxicDrugs = drugCodes.filter(code =>
      ['METRONIDAZOLE', 'ACETAMINOPHEN', 'STATIN'].includes(code)
    );
    if (hepatotoxicDrugs.length > 0) {
      riskScore += 25;
      factors.push('HEPATIC_CONTRAINDICATION');
      matchedRules.push({
        rule_id: 'HC001',
        rule_type: 'hepatic',
        severity: 'HIGH',
        matched_drugs: hepatotoxicDrugs,
        description: '肝功能异常患者使用肝毒性药物'
      });
    }
  }

  // Check renal contraindications
  if (prescription.renal_function.eGFR < 30) {
    const nephrotoxicDrugs = drugCodes.filter(code =>
      ['METFORMIN', 'NSAID', 'CONTRAST'].includes(code)
    );
    if (nephrotoxicDrugs.length > 0) {
      riskScore += 30;
      factors.push('RENAL_CONTRAINDICATION');
      matchedRules.push({
        rule_id: 'RC001',
        rule_type: 'renal',
        severity: 'HIGH',
        matched_drugs: nephrotoxicDrugs,
        description: '肾功能不全患者使用肾毒性药物'
      });
    }
  }

  riskScore = Math.min(riskScore, 100);

  let riskLevel: 'HIGH' | 'MEDIUM' | 'LOW';
  if (riskScore >= 70) {
    riskLevel = 'HIGH';
  } else if (riskScore >= 40) {
    riskLevel = 'MEDIUM';
  } else {
    riskLevel = 'LOW';
  }

  return {
    prescription_id: prescription.prescription_id,
    risk_score: riskScore,
    risk_level: riskLevel,
    factors,
    matched_rules: matchedRules,
    triage_result: riskLevel,
    push_status: riskLevel === 'HIGH' ? 'PUSHED' : 'PENDING'
  };
}

// In-memory state for testing
const prescriptions: Map<string, RiskResult> = new Map();
const triageQueue: RiskResult[] = [];
const auditLog: Array<{ timestamp: string; prescription_id: string; action: string; pharmacist_id?: string; duration_ms?: number }> = [];

function getQueueStats(): TriageQueueStats {
  const high = triageQueue.filter(r => r.risk_level === 'HIGH').length;
  const medium = triageQueue.filter(r => r.risk_level === 'MEDIUM').length;
  const low = triageQueue.filter(r => r.risk_level === 'LOW').length;

  return {
    high_count: high,
    medium_count: medium,
    low_count: low,
    avg_wait_time_ms: 0,
    last_updated: new Date().toISOString()
  };
}

function addToQueue(riskResult: RiskResult): void {
  prescriptions.set(riskResult.prescription_id, riskResult);
  triageQueue.push(riskResult);

  triageQueue.sort((a, b) => {
    const order = { HIGH: 0, MEDIUM: 1, LOW: 2 };
    return order[a.risk_level] - order[b.risk_level];
  });

  auditLog.push({
    timestamp: new Date().toISOString(),
    prescription_id: riskResult.prescription_id,
    action: 'queued'
  });
}

// Mock API router for testing
const apiRouter = Router();

// POST /api/prescriptions/submit
apiRouter.post('/prescriptions/submit', (req: Request, res: Response) => {
  try {
    const prescription: Prescription = req.body;

    if (!prescription.prescription_id || !prescription.patient_id || !prescription.drug_list) {
      res.status(400).json({ error: 'Missing required fields: prescription_id, patient_id, drug_list' });
      return;
    }

    const riskResult: RiskResult = simulateRiskEvaluation(prescription);
    addToQueue(riskResult);

    res.status(200).json({
      success: true,
      prescription_id: prescription.prescription_id,
      risk_result: riskResult
    });
  } catch (err) {
    res.status(500).json({ error: 'Failed to process prescription' });
  }
});

// GET /api/prescriptions/:id/risk-result
apiRouter.get('/prescriptions/:id/risk-result', (req: Request, res: Response) => {
  const { id } = req.params;
  const riskResult = prescriptions.get(id);

  if (!riskResult) {
    res.status(404).json({ error: `Prescription ${id} not found` });
    return;
  }

  res.json(riskResult);
});

// GET /api/triage-queue
apiRouter.get('/triage-queue', (_req: Request, res: Response) => {
  res.json({
    queue: triageQueue,
    total: triageQueue.length,
    stats: getQueueStats()
  });
});

// GET /api/triage-queue/stats
apiRouter.get('/triage-queue/stats', (_req: Request, res: Response) => {
  res.json(getQueueStats());
});

// GET /api/audit-log
apiRouter.get('/audit-log', (req: Request, res: Response) => {
  const { start_date, end_date } = req.query;

  let filtered = auditLog;
  if (start_date) {
    filtered = filtered.filter(entry => entry.timestamp >= start_date);
  }
  if (end_date) {
    filtered = filtered.filter(entry => entry.timestamp <= end_date);
  }

  res.json({ audit_log: filtered, total: filtered.length });
});

// POST /api/rules/reload
apiRouter.post('/rules/reload', (_req: Request, res: Response) => {
  res.json({
    success: true,
    message: 'Rules reload triggered',
    version: '1.0.0',
    hash: 'abc123def456'
  });
});

// POST /api/prescriptions/:id/process
apiRouter.post('/prescriptions/:id/process', (req: Request, res: Response) => {
  const { id } = req.params;
  const { pharmacist_id, action, note, duration_ms } = req.body;

  if (!action || !['approved', 'deferred', 'rejected'].includes(action)) {
    res.status(400).json({ error: 'Invalid action. Must be one of: approved, deferred, rejected' });
    return;
  }

  const riskResult = prescriptions.get(id);
  if (!riskResult) {
    res.status(404).json({ error: `Prescription ${id} not found` });
    return;
  }

  auditLog.push({
    timestamp: new Date().toISOString(),
    prescription_id: id,
    action: `processed:${action}`,
    pharmacist_id,
    duration_ms
  });

  const queueIndex = triageQueue.findIndex(r => r.prescription_id === id);
  if (queueIndex >= 0) {
    triageQueue.splice(queueIndex, 1);
  }

  riskResult.push_status = 'ACKNOWLEDGED';
  prescriptions.set(id, riskResult);

  res.json({
    success: true,
    prescription_id: id,
    action,
    stats: getQueueStats()
  });
});

// GET /api/config/rules/version
apiRouter.get('/config/rules/version', (_req: Request, res: Response) => {
  res.json({
    version: '1.0.0',
    last_updated: new Date().toISOString()
  });
});

// GET /api/config/rules/hash
apiRouter.get('/config/rules/hash', (_req: Request, res: Response) => {
  res.json({
    hash: 'abc123def456',
    algorithm: 'sha256'
  });
});

// GET /api/config/rules/changelog
apiRouter.get('/config/rules/changelog', (_req: Request, res: Response) => {
  res.json({
    changelog: [
      { timestamp: '2026-05-25T00:00:00Z', action: 'Initial rules loaded', version: '1.0.0' }
    ]
  });
});

export { apiRouter, addToQueue, prescriptions, triageQueue, auditLog, getQueueStats };