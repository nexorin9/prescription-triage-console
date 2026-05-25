import express, { Express, Request, Response, NextFunction } from 'express';
import cors from 'cors';
import { WebSocketServer, WebSocket } from 'ws';
import { createServer } from 'http';
import { v4 as uuidv4 } from 'uuid';

// Types - imported from shared (compiled separately)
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

interface WebSocketMessage {
  type: string;
  prescription_id?: string;
  risk_level?: string;
  timestamp: string;
  data?: unknown;
}

interface TriageQueueStats {
  high_count: number;
  medium_count: number;
  low_count: number;
  avg_wait_time_ms: number;
  last_updated: string;
}

// In-memory state
const prescriptions: Map<string, RiskResult> = new Map();
const triageQueue: RiskResult[] = [];
const auditLog: Array<{ timestamp: string; prescription_id: string; action: string; pharmacist_id?: string; duration_ms?: number }> = [];
const wsClients: Set<WebSocket> = new Set();

// Create Express app
const app: Express = express();
const PORT = process.env.PORT || 3000;

// Middleware
app.use(cors());
app.use(express.json());

// Request logging
app.use((req: Request, _res: Response, next: NextFunction) => {
  console.log(`[${new Date().toISOString()}] ${req.method} ${req.path}`);
  next();
});

// Error handling
app.use((err: Error, _req: Request, res: Response, _next: NextFunction) => {
  console.error(`Error: ${err.message}`);
  res.status(500).json({ error: err.message });
});

// Routes
import { apiRouter } from './api/routes.js';

// Mount routes
app.use('/api', apiRouter);

// Health check endpoint
app.get('/health', (_req: Request, res: Response) => {
  res.json({
    status: 'ok',
    python_bridge: 'connected',
    websocket_clients: wsClients.size
  });
});

// Create HTTP server
const server = createServer(app);

// WebSocket setup
const wss = new WebSocketServer({ server, path: '/ws' });

wss.on('connection', (ws: WebSocket) => {
  const clientId = uuidv4();
  console.log(`WebSocket client connected: ${clientId}`);
  wsClients.add(ws);

  ws.on('message', (data: Buffer) => {
    try {
      const message = JSON.parse(data.toString()) as WebSocketMessage;
      console.log(`[WS] Client ${clientId} sent:`, message.type);

      if (message.type === 'ping') {
        ws.send(JSON.stringify({ type: 'pong', timestamp: new Date().toISOString() }));
      }
    } catch (err) {
      console.error('Failed to parse WebSocket message:', err);
    }
  });

  ws.on('close', () => {
    console.log(`WebSocket client disconnected: ${clientId}`);
    wsClients.delete(ws);
  });

  ws.on('error', (err) => {
    console.error(`WebSocket error for client ${clientId}:`, err);
    wsClients.delete(ws);
  });

  // Send welcome message
  ws.send(JSON.stringify({
    type: 'connected',
    client_id: clientId,
    timestamp: new Date().toISOString()
  }));
});

// Broadcast function for high-risk prescriptions
function broadcastHighRisk(riskResult: RiskResult): void {
  const message: WebSocketMessage = {
    type: 'high_risk_prescription',
    prescription_id: riskResult.prescription_id,
    risk_level: riskResult.risk_level,
    timestamp: new Date().toISOString(),
    data: riskResult
  };

  wsClients.forEach((client) => {
    if (client.readyState === WebSocket.OPEN) {
      client.send(JSON.stringify(message));
    }
  });
}

// Broadcast queue update
function broadcastTriageUpdate(): void {
  const stats: TriageQueueStats = getQueueStats();
  const message: WebSocketMessage = {
    type: 'queue_update',
    timestamp: new Date().toISOString(),
    data: stats
  };

  wsClients.forEach((client) => {
    if (client.readyState === WebSocket.OPEN) {
      client.send(JSON.stringify(message));
    }
  });
}

// Queue management functions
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

// Add prescription to queue
function addToQueue(riskResult: RiskResult): void {
  prescriptions.set(riskResult.prescription_id, riskResult);
  triageQueue.push(riskResult);

  // Sort by risk level (HIGH first, then MEDIUM, then LOW)
  triageQueue.sort((a, b) => {
    const order = { HIGH: 0, MEDIUM: 1, LOW: 2 };
    return order[a.risk_level] - order[b.risk_level];
  });

  auditLog.push({
    timestamp: new Date().toISOString(),
    prescription_id: riskResult.prescription_id,
    action: 'queued'
  });

  if (riskResult.risk_level === 'HIGH') {
    broadcastHighRisk(riskResult);
  }

  broadcastTriageUpdate();
}

// Export for use in routes
export { addToQueue, getQueueStats, broadcastHighRisk, broadcastTriageUpdate, triageQueue, prescriptions, auditLog, wsClients };

// Start server
server.listen(PORT, () => {
  console.log(`Prescription Triage Console API running on port ${PORT}`);
  console.log(`WebSocket server available at ws://localhost:${PORT}/ws`);
  console.log(`Health check: http://localhost:${PORT}/health`);
});

export default app;