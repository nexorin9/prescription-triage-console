import { getQueueStats, triageQueue } from '../index.js';

// CLI Commands for Prescription Triage Console
// Note: Commands interact with the API server via HTTP requests

const API_BASE = process.env.API_BASE || 'http://localhost:3000';

interface QueueStats {
  high_count: number;
  medium_count: number;
  low_count: number;
  avg_wait_time_ms: number;
  last_updated: string;
}

interface RiskResult {
  prescription_id: string;
  risk_score: number;
  risk_level: 'HIGH' | 'MEDIUM' | 'LOW';
  triage_result: 'HIGH' | 'MEDIUM' | 'LOW';
  push_status: 'PENDING' | 'PUSHED' | 'ACKNOWLEDGED';
  matched_rules?: Array<{
    rule_id: string;
    rule_type: string;
    severity: string;
    description: string;
  }>;
}

async function fetchJSON<T>(url: string): Promise<T> {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}: ${response.statusText}`);
  }
  return response.json() as Promise<T>;
}

async function postJSON<T>(url: string, body: object): Promise<T> {
  const response = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body)
  });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}: ${response.statusText}`);
  }
  return response.json() as Promise<T>;
}

export function showHelp(): void {
  console.log(`
Prescription Triage Console - CLI Commands

Usage: node dist/cli/commands.js <command> [options]

Commands:
  triage queue list                      List all prescriptions in triage queue
  triage queue stats                     Show queue statistics (high/medium/low counts)
  triage prescription approve <id>        Mark prescription as approved
  triage prescription defer <id> --reason <reason>  Defer prescription with reason
  config rules show                      Show current rules configuration
  help                                  Show this help message

Examples:
  node dist/cli/commands.js triage queue list
  node dist/cli/commands.js triage queue stats
  node dist/cli/commands.js triage prescription approve <EXAMPLE_PRESCRIPTION_ID>
  node dist/cli/commands.js config rules show
`);
}

interface TriageQueueResponse {
  queue: RiskResult[];
  total: number;
  stats: QueueStats;
}

export async function listQueue(): Promise<void> {
  console.log('\n=== Triage Queue ===\n');

  try {
    const response = await fetchJSON<TriageQueueResponse>(`${API_BASE}/api/triage-queue`);
    const queue = response.queue;

    if (queue.length === 0) {
      console.log('Queue is empty.');
      return;
    }

    queue.forEach((item, index) => {
      console.log(`${index + 1}. [${item.risk_level}] ${item.prescription_id} - Score: ${item.risk_score}`);
      if (item.matched_rules && item.matched_rules.length > 0) {
        item.matched_rules.forEach(rule => {
          console.log(`   - ${rule.rule_type}: ${rule.description}`);
        });
      }
    });

    console.log(`\nTotal: ${queue.length} prescriptions\n`);
  } catch (err) {
    console.error('Failed to fetch queue:', err instanceof Error ? err.message : err);
    console.log('Make sure the API server is running (npm start)');
  }
}

export async function showQueueStats(): Promise<void> {
  try {
    const stats = await fetchJSON<QueueStats>(`${API_BASE}/api/triage-queue/stats`);

    console.log('\n=== Queue Statistics ===\n');
    console.log(`HIGH risk:   ${stats.high_count} prescriptions`);
    console.log(`MEDIUM risk: ${stats.medium_count} prescriptions`);
    console.log(`LOW risk:    ${stats.low_count} prescriptions`);
    console.log(`\nLast updated: ${stats.last_updated}\n`);
  } catch (err) {
    console.error('Failed to fetch stats:', err instanceof Error ? err.message : err);
    console.log('Make sure the API server is running (npm start)');
  }
}

export async function approvePrescription(prescriptionId: string): Promise<void> {
  try {
    await postJSON(`${API_BASE}/api/prescriptions/${prescriptionId}/process`, {
      pharmacist_id: 'CLI_USER',
      action: 'approved',
      duration_ms: 0
    });
    console.log(`Prescription ${prescriptionId} marked as approved.`);
  } catch (err) {
    console.error('Failed to approve:', err instanceof Error ? err.message : err);
  }
}

export async function deferPrescription(prescriptionId: string, reason: string): Promise<void> {
  try {
    await postJSON(`${API_BASE}/api/prescriptions/${prescriptionId}/process`, {
      pharmacist_id: 'CLI_USER',
      action: 'deferred',
      note: reason,
      duration_ms: 0
    });
    console.log(`Prescription ${prescriptionId} deferred with reason: ${reason}`);
  } catch (err) {
    console.error('Failed to defer:', err instanceof Error ? err.message : err);
  }
}

export function showRulesConfig(): void {
  console.log('\n=== Rules Configuration ===\n');
  console.log('Version: 1.0.0');
  console.log('Hash: abc123def456');
  console.log('\nRule Types:');
  console.log('  - contraindicated: Drug interaction rules');
  console.log('  - dose_exceeded: Dose limit rules');
  console.log('  - hepatic: Hepatic contraindication rules');
  console.log('  - renal: Renal contraindication rules\n');
}

// Parse and execute command
const args = process.argv.slice(2);
const command = args[0];

async function main() {
  switch (command) {
    case 'triage': {
      const subcommand = args[1];
      switch (subcommand) {
        case 'queue': {
          const action = args[2];
          if (action === 'list') {
            await listQueue();
          } else if (action === 'stats') {
            await showQueueStats();
          } else {
            showHelp();
          }
          break;
        }
        case 'prescription': {
          const prescriptionCmd = args[2];
          const prescriptionId = args[3];
          if (prescriptionCmd === 'approve' && prescriptionId) {
            await approvePrescription(prescriptionId);
          } else if (prescriptionCmd === 'defer' && prescriptionId) {
            const reasonIndex = args.indexOf('--reason');
            const reason = reasonIndex !== -1 ? args[reasonIndex + 1] : 'No reason provided';
            await deferPrescription(prescriptionId, reason);
          } else {
            showHelp();
          }
          break;
        }
        default:
          showHelp();
      }
      break;
    }

    case 'config': {
      const configCmd = args[1];
      if (configCmd === 'rules' && args[2] === 'show') {
        showRulesConfig();
      } else {
        showHelp();
      }
      break;
    }

    case 'help':
    default:
      showHelp();
  }
}

main().catch(console.error);