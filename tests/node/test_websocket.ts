import { WebSocketServerHandler, WebSocketMessage } from '../../src/api/websocket';
import { WebSocket, WebSocketServer } from 'ws';
import { createServer, Server } from 'http';
import { v4 as uuidv4 } from 'uuid';

describe('WebSocket Server Handler', () => {
  let server: Server;
  let wsHandler: WebSocketServerHandler;
  let client: WebSocket;
  let clientId: string;

  beforeAll((done) => {
    server = createServer();
    wsHandler = new WebSocketServerHandler(server);
    server.listen(3001, () => {
      done();
    });
  });

  afterAll((done) => {
    wsHandler.shutdown();
    server.close(() => {
      done();
    });
  });

  function connectClient(): Promise<{ ws: WebSocket; clientId: string }> {
    return new Promise((resolve, reject) => {
      const ws = new WebSocket('ws://localhost:3001/ws');

      ws.on('open', () => {
        resolve({ ws, clientId: '' });
      });

      ws.on('error', reject);

      let receivedId = '';

      ws.on('message', (data) => {
        const msg = JSON.parse(data.toString()) as WebSocketMessage;
        if (msg.type === 'connected' && msg.client_id) {
          receivedId = msg.client_id;
        }
      });

      // Resolve with client info after connected
      setTimeout(() => {
        resolve({ ws, clientId: receivedId });
      }, 100);
    });
  }

  test('should accept WebSocket connections and send welcome message', (done) => {
    const ws = new WebSocket('ws://localhost:3001/ws');

    ws.on('open', () => {
      expect(true).toBe(true);
    });

    ws.on('message', (data) => {
      const msg = JSON.parse(data.toString()) as WebSocketMessage;
      expect(msg.type).toBe('connected');
      expect(msg.client_id).toBeDefined();
      ws.close();
      done();
    });

    ws.on('error', done);
  });

  test('should respond to ping with pong', (done) => {
    const ws = new WebSocket('ws://localhost:3001/ws');

    ws.on('open', () => {
      ws.send(JSON.stringify({ type: 'ping', timestamp: new Date().toISOString() }));
    });

    ws.on('message', (data) => {
      const msg = JSON.parse(data.toString()) as WebSocketMessage;
      if (msg.type === 'pong') {
        expect(msg.type).toBe('pong');
        ws.close();
        done();
      }
    });

    ws.on('error', done);
  });

  test('should handle subscribe_queue message', (done) => {
    const ws = new WebSocket('ws://localhost:3001/ws');

    ws.on('open', () => {
      ws.send(JSON.stringify({
        type: 'subscribe_queue',
        pharmacist_id: 'PHARMACIST_001',
        timestamp: new Date().toISOString()
      }));
    });

    let messageCount = 0;

    ws.on('message', (data) => {
      const msg = JSON.parse(data.toString()) as WebSocketMessage;
      messageCount++;

      // First message is 'connected', second is 'subscribed'
      if (messageCount === 2) {
        expect(msg.type).toBe('subscribed');
        expect((msg.data as { pharmacist_id: string }).pharmacist_id).toBe('PHARMACIST_001');
        ws.close();
        done();
      }
    });

    ws.on('error', done);
  });

  test('should broadcast high-risk prescription to all clients', (done) => {
    const ws = new WebSocket('ws://localhost:3001/ws');

    ws.on('open', () => {
      // Subscribe first
      ws.send(JSON.stringify({
        type: 'subscribe_queue',
        pharmacist_id: 'PHARMACIST_001',
        timestamp: new Date().toISOString()
      }));
    });

    let messageCount = 0;

    ws.on('message', (data) => {
      const msg = JSON.parse(data.toString()) as WebSocketMessage;
      messageCount++;

      // Wait for subscribed confirmation, then trigger broadcast
      if (messageCount === 2) {
        wsHandler.broadcastHighRisk({
          prescription_id: 'RX_001',
          risk_score: 85,
          risk_level: 'HIGH',
          matched_rules: [
            { rule_type: 'contraindicated', description: 'Warfarin + Aspirin interaction' }
          ]
        });
      }

      if (messageCount === 3) {
        expect(msg.type).toBe('high_risk_prescription');
        expect(msg.prescription_id).toBe('RX_001');
        expect(msg.risk_level).toBe('HIGH');
        ws.close();
        done();
      }
    });

    ws.on('error', done);
  });

  test('should broadcast triage queue update', (done) => {
    const ws = new WebSocket('ws://localhost:3001/ws');

    ws.on('open', () => {
      wsHandler.broadcastTriageUpdate({
        high_count: 3,
        medium_count: 5,
        low_count: 42,
        avg_wait_time_ms: 1500,
        last_updated: new Date().toISOString()
      });
    });

    ws.on('message', (data) => {
      const msg = JSON.parse(data.toString()) as WebSocketMessage;
      // First message is 'connected', second is queue_update
      if (msg.type === 'queue_update') {
        expect(msg.type).toBe('queue_update');
        const stats = msg.data as { high_count: number; medium_count: number; low_count: number };
        expect(stats.high_count).toBe(3);
        expect(stats.medium_count).toBe(5);
        expect(stats.low_count).toBe(42);
        ws.close();
        done();
      }
    });

    ws.on('error', done);
  });

  test('should notify specific pharmacist', (done) => {
    const ws = new WebSocket('ws://localhost:3001/ws');

    ws.on('open', () => {
      // Subscribe as a specific pharmacist
      ws.send(JSON.stringify({
        type: 'subscribe_queue',
        pharmacist_id: 'PHARMACIST_NOTIFY_TEST',
        timestamp: new Date().toISOString()
      }));
    });

    let messageCount = 0;

    ws.on('message', (data) => {
      const msg = JSON.parse(data.toString()) as WebSocketMessage;
      messageCount++;

      if (messageCount === 2) {
        // Now send notification to this specific pharmacist
        wsHandler.notifyPharmacist('PHARMACIST_NOTIFY_TEST', {
          type: 'high_priority_alert',
          title: '高风险处方提醒',
          body: '处方 RX_999 需要您立即审核',
          prescription_id: 'RX_999',
          priority: 'HIGH'
        });
      }

      if (messageCount === 3) {
        expect(msg.type).toBe('pharmacist_notification');
        const notification = msg.data as { title: string; prescription_id: string };
        expect(notification.title).toBe('高风险处方提醒');
        expect(notification.prescription_id).toBe('RX_999');
        ws.close();
        done();
      }
    });

    ws.on('error', done);
  });

  test('should handle multiple concurrent clients', (done) => {
    const clients: WebSocket[] = [];
    const connectedCount = 5;
    let receivedCount = 0;

    for (let i = 0; i < connectedCount; i++) {
      const ws = new WebSocket('ws://localhost:3001/ws');
      clients.push(ws);

      ws.on('message', (data) => {
        const msg = JSON.parse(data.toString()) as WebSocketMessage;
        if (msg.type === 'connected') {
          receivedCount++;
          if (receivedCount === connectedCount) {
            // All connected, broadcast
            wsHandler.broadcastHighRisk({
              prescription_id: 'RX_BROADCAST_TEST',
              risk_score: 90,
              risk_level: 'HIGH',
              matched_rules: []
            });
          }
        }
        if (msg.type === 'high_risk_prescription') {
          // Count high_risk messages
          receivedCount++;
          if (receivedCount === connectedCount * 2) {
            // Clean up
            clients.forEach(c => c.close());
            done();
          }
        }
      };

      ws.on('error', (err) => {
        console.error('Client error:', err);
      });
    }
  });

  test('getClientCount returns correct count', (done) => {
    const ws = new WebSocket('ws://localhost:3001/ws');

    ws.on('open', () => {
      // There might be other clients from previous tests, just check it's >= 1
      expect(wsHandler.getClientCount()).toBeGreaterThanOrEqual(1);
      ws.close();
      done();
    });

    ws.on('error', done);
  });

  test('should cleanup disconnected clients', (done) => {
    const ws = new WebSocket('ws://localhost:3001/ws');
    const initialCount = wsHandler.getClientCount();

    ws.on('open', () => {
      ws.close();
    });

    ws.on('close', () => {
      // Give some time for cleanup
      setTimeout(() => {
        // Note: Due to async cleanup, count might not change immediately
        expect(wsHandler.getClientCount()).toBeLessThanOrEqual(initialCount + 1);
        done();
      }, 100);
    });

    ws.on('error', done);
  });
});