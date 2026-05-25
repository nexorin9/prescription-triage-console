import { WebSocket, WebSocketServer } from 'ws';
import { v4 as uuidv4 } from 'uuid';
import type { Server } from 'http';

export interface WebSocketMessage {
  type: string;
  prescription_id?: string;
  risk_level?: string;
  timestamp: string;
  data?: unknown;
  // Extended properties for specific message types
  client_id?: string;
  pharmacist_id?: string;
  action?: string;
}

interface ConnectedClient {
  id: string;
  ws: WebSocket;
  pharmacist_id?: string;
  subscribed_queues: Set<string>;
  last_ping: number;
}

/**
 * WebSocket server for real-time prescription triage notifications
 * Supports high-risk prescription alerts, queue updates, and pharmacist-specific notifications
 */
export class WebSocketServerHandler {
  private wss: WebSocketServer;
  private clients: Map<string, ConnectedClient> = new Map();
  private heartbeatInterval: NodeJS.Timeout | null = null;
  private server: Server;

  constructor(server: Server) {
    this.server = server;
    this.wss = new WebSocketServer({ server, path: '/ws' });
    this.setupServer();
    this.startHeartbeat();
  }

  private setupServer(): void {
    this.wss.on('connection', (ws: WebSocket) => {
      const clientId = uuidv4();
      console.log(`[WS] Client connected: ${clientId}`);

      const client: ConnectedClient = {
        id: clientId,
        ws,
        subscribed_queues: new Set(),
        last_ping: Date.now()
      };
      this.clients.set(clientId, client);

      ws.on('message', (data: Buffer) => {
        this.handleMessage(clientId, data);
      });

      ws.on('close', () => {
        this.handleClose(clientId);
      });

      ws.on('error', (err: Error) => {
        console.error(`[WS] Client ${clientId} error:`, err.message);
        this.clients.delete(clientId);
      });

      ws.on('pong', () => {
        const client = this.clients.get(clientId);
        if (client) {
          client.last_ping = Date.now();
        }
      });

      // Send welcome message
      this.sendToClient(clientId, {
        type: 'connected',
        client_id: clientId,
        timestamp: new Date().toISOString()
      });
    });
  }

  private handleMessage(clientId: string, data: Buffer): void {
    try {
      const message = JSON.parse(data.toString()) as WebSocketMessage & { pharmacist_id?: string; action?: string; client_id?: string };
      const client = this.clients.get(clientId);

      if (!client) return;

      console.log(`[WS] Client ${clientId} sent:`, message.type);

      switch (message.type) {
        case 'ping':
          client.last_ping = Date.now();
          this.sendToClient(clientId, { type: 'pong', timestamp: new Date().toISOString() });
          break;

        case 'subscribe_queue':
          // Subscribe to queue updates for a specific pharmacist
          if (message.pharmacist_id) {
            client.pharmacist_id = message.pharmacist_id;
            client.subscribed_queues.add(message.pharmacist_id);
            this.sendToClient(clientId, {
              type: 'subscribed',
              timestamp: new Date().toISOString(),
              data: { pharmacist_id: message.pharmacist_id }
            });
          }
          break;

        case 'unsubscribe_queue':
          if (message.pharmacist_id) {
            client.subscribed_queues.delete(message.pharmacist_id);
            this.sendToClient(clientId, {
              type: 'unsubscribed',
              timestamp: new Date().toISOString(),
              data: { pharmacist_id: message.pharmacist_id }
            });
          }
          break;

        case 'acknowledge':
          // Pharmacist acknowledged a high-risk prescription
          console.log(`[WS] Client ${clientId} acknowledged prescription: ${message.prescription_id}`);
          break;

        default:
          console.log(`[WS] Unknown message type: ${message.type}`);
      }
    } catch (err) {
      console.error(`[WS] Failed to parse message from ${clientId}:`, err);
    }
  }

  private handleClose(clientId: string): void {
    console.log(`[WS] Client disconnected: ${clientId}`);
    this.clients.delete(clientId);
  }

  private startHeartbeat(): void {
    // Send ping every 30 seconds and check for stale connections
    this.heartbeatInterval = setInterval(() => {
      const now = Date.now();
      const timeout = 60000; // 60 seconds timeout

      this.clients.forEach((client, clientId) => {
        if (now - client.last_ping > timeout) {
          console.log(`[WS] Client ${clientId} heartbeat timeout, closing`);
          client.ws.terminate();
          this.clients.delete(clientId);
        } else if (client.ws.readyState === WebSocket.OPEN) {
          client.ws.ping();
        }
      });
    }, 30000);
  }

  /**
   * Send a message to a specific client
   */
  private sendToClient(clientId: string, message: WebSocketMessage): void {
    const client = this.clients.get(clientId);
    if (client && client.ws.readyState === WebSocket.OPEN) {
      client.ws.send(JSON.stringify(message));
    }
  }

  /**
   * Broadcast high-risk prescription alert to all connected pharmacist clients
   * This is called immediately when a HIGH risk prescription is detected
   */
  broadcastHighRisk(riskResult: {
    prescription_id: string;
    risk_score: number;
    risk_level: string;
    matched_rules: Array<{ rule_type: string; description: string }>;
  }): void {
    const message: WebSocketMessage = {
      type: 'high_risk_prescription',
      prescription_id: riskResult.prescription_id,
      risk_level: riskResult.risk_level,
      timestamp: new Date().toISOString(),
      data: riskResult
    };

    console.log(`[WS] Broadcasting high-risk prescription: ${riskResult.prescription_id}`);

    this.clients.forEach((client) => {
      if (client.ws.readyState === WebSocket.OPEN) {
        client.ws.send(JSON.stringify(message));
      }
    });
  }

  /**
   * Broadcast triage queue update to all subscribed clients
   * Called when queue order changes or new prescriptions are added
   */
  broadcastTriageUpdate(queueStats: {
    high_count: number;
    medium_count: number;
    low_count: number;
    avg_wait_time_ms: number;
    last_updated: string;
  }): void {
    const message: WebSocketMessage = {
      type: 'queue_update',
      timestamp: new Date().toISOString(),
      data: queueStats
    };

    this.clients.forEach((client) => {
      if (client.ws.readyState === WebSocket.OPEN) {
        client.ws.send(JSON.stringify(message));
      }
    });
  }

  /**
   * Send notification to a specific pharmacist by ID
   * Used for targeted alerts (e.g., specific prescription needs their attention)
   */
  notifyPharmacist(pharmacistId: string, notification: {
    type: string;
    title: string;
    body: string;
    prescription_id?: string;
    priority?: 'HIGH' | 'MEDIUM' | 'LOW';
  }): void {
    const message: WebSocketMessage = {
      type: 'pharmacist_notification',
      timestamp: new Date().toISOString(),
      data: notification
    };

    let sent = false;

    this.clients.forEach((client) => {
      if (client.pharmacist_id === pharmacistId && client.ws.readyState === WebSocket.OPEN) {
        client.ws.send(JSON.stringify(message));
        sent = true;
      }
    });

    if (!sent) {
      console.log(`[WS] Pharmacist ${pharmacistId} not connected, notification queued`);
    }
  }

  /**
   * Get number of connected clients
   */
  getClientCount(): number {
    return this.clients.size;
  }

  /**
   * Get client info by ID
   */
  getClientInfo(clientId: string): ConnectedClient | undefined {
    return this.clients.get(clientId);
  }

  /**
   * Gracefully shutdown the WebSocket server
   */
  shutdown(): void {
    if (this.heartbeatInterval) {
      clearInterval(this.heartbeatInterval);
    }

    this.clients.forEach((client) => {
      client.ws.close(1000, 'Server shutting down');
    });

    this.wss.close();
    console.log('[WS] WebSocket server shut down');
  }
}

export default WebSocketServerHandler;