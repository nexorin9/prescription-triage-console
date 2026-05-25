import { Router, Request, Response } from 'express';
import { v4 as uuidv4 } from 'uuid';
import {
  prescriptions,
  triageQueue,
  auditLog,
  addToQueue,
  getQueueStats,
  broadcastTriageUpdate
} from '../index.js';

export const apiRouter = Router();

// Types (mirror from shared, avoid import issues in ESM)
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

// POST /api/prescriptions/submit - Submit a prescription for evaluation
apiRouter.post('/prescriptions/submit', (req: Request, res: Response) => {
  try {
    const prescription: Prescription = req.body;

    // Validate required fields
    if (!prescription.prescription_id || !prescription.patient_id || !prescription.drug_list) {
      res.status(400).json({ error: 'Missing required fields: prescription_id, patient_id, drug_list' });
      return;
    }

    // Simulate Python bridge evaluation (for demo without Python running)
    // In real scenario, this would call the Python bridge on port 5000
    const riskResult: RiskResult = simulateRiskEvaluation(prescription);

    // Add to queue
    addToQueue(riskResult);

    console.log(`[API] Prescription ${prescription.prescription_id} evaluated: ${riskResult.risk_level}`);

    res.status(200).json({
      success: true,
      prescription_id: prescription.prescription_id,
      risk_result: riskResult
    });
  } catch (err) {
    console.error('[API] Error submitting prescription:', err);
    res.status(500).json({ error: 'Failed to process prescription' });
  }
});

// GET /api/prescriptions/:id/risk-result - Get risk result for a specific prescription
apiRouter.get('/prescriptions/:id/risk-result', (req: Request, res: Response) => {
  const { id } = req.params;
  const riskResult = prescriptions.get(id);

  if (!riskResult) {
    res.status(404).json({ error: `Prescription ${id} not found` });
    return;
  }

  res.json(riskResult);
});

// GET /api/triage-queue - Get the triage queue sorted by risk level
apiRouter.get('/triage-queue', (_req: Request, res: Response) => {
  res.json({
    queue: triageQueue,
    total: triageQueue.length,
    stats: getQueueStats()
  });
});

// GET /api/triage-queue/stats - Get queue statistics
apiRouter.get('/triage-queue/stats', (_req: Request, res: Response) => {
  res.json(getQueueStats());
});

// GET /api/audit-log - Get audit log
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

// POST /api/rules/reload - Reload rules (hot update)
apiRouter.post('/rules/reload', (_req: Request, res: Response) => {
  // In real scenario, this would trigger Python bridge to reload rules
  console.log('[API] Rules reload requested');

  res.json({
    success: true,
    message: 'Rules reload triggered',
    version: '1.0.0',
    hash: 'abc123def456'
  });
});

// POST /api/prescriptions/:id/process - Record pharmacist action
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

  // Log the action
  auditLog.push({
    timestamp: new Date().toISOString(),
    prescription_id: id,
    action: `processed:${action}`,
    pharmacist_id,
    duration_ms
  });

  // Remove from queue
  const queueIndex = triageQueue.findIndex(r => r.prescription_id === id);
  if (queueIndex >= 0) {
    triageQueue.splice(queueIndex, 1);
  }

  // Update push status
  riskResult.push_status = 'ACKNOWLEDGED';
  prescriptions.set(id, riskResult);

  broadcastTriageUpdate();

  res.json({
    success: true,
    prescription_id: id,
    action,
    stats: getQueueStats()
  });
});

// GET /api/config/rules/version - Get rules version
apiRouter.get('/config/rules/version', (_req: Request, res: Response) => {
  res.json({
    version: '1.0.0',
    last_updated: new Date().toISOString()
  });
});

// GET /api/config/rules/hash - Get rules hash
apiRouter.get('/config/rules/hash', (_req: Request, res: Response) => {
  res.json({
    hash: 'abc123def456',
    algorithm: 'sha256'
  });
});

// GET /api/config/rules/changelog - Get rules changelog
apiRouter.get('/config/rules/changelog', (_req: Request, res: Response) => {
  res.json({
    changelog: [
      { timestamp: '2026-05-25T00:00:00Z', action: 'Initial rules loaded', version: '1.0.0' }
    ]
  });
});

// Simulate risk evaluation (replaces Python bridge in demo)
function simulateRiskEvaluation(prescription: Prescription): RiskResult {
  let riskScore = 0;
  const factors: string[] = [];
  const matchedRules: RuleMatch[] = [];

  // Check for drug interactions (simplified demo logic)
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

  // Cap score at 100
  riskScore = Math.min(riskScore, 100);

  // Determine risk level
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