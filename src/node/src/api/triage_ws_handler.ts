/**
 * 优先队列 WebSocket 实时更新处理器
 * 实现队列变更的实时推送，药师刷新页面时自动更新
 */

import { WebSocket, WebSocketServer } from 'ws';
import { IncomingMessage } from 'http';

interface QueueSubscription {
    pharmacist_id: string;
    ws: WebSocket;
    subscribed_at: string;
}

interface QueueUpdateMessage {
    type: 'queue_update' | 'high_risk_alert';
    timestamp: string;
    data: {
        high_count: number;
        medium_count: number;
        low_count: number;
        total: number;
        last_updated: string;
    };
}

interface HighRiskAlertMessage {
    type: 'high_risk_alert';
    prescription_id: string;
    risk_level: string;
    risk_score: number;
    timestamp: string;
    data?: unknown;
}

type WebSocketMessage = QueueUpdateMessage | HighRiskAlertMessage;

export class TriageWsHandler {
    private subscriptions: Map<string, QueueSubscription> = new Map();
    private wsServer: WebSocketServer | null = null;

    constructor() {
        this.subscriptions = new Map();
    }

    /**
     * 初始化 WebSocket 服务器
     */
    initialize(server: import('http').Server): void {
        this.wsServer = new WebSocketServer({
            server,
            path: '/ws/triage'
        });

        this.wsServer.on('connection', (ws: WebSocket, req: IncomingMessage) => {
            this.handleConnection(ws, req);
        });

        console.log('Triage WebSocket handler initialized at /ws/triage');
    }

    /**
     * 处理新的 WebSocket 连接
     */
    private handleConnection(ws: WebSocket, req: IncomingMessage): void {
        const clientId = this.generateClientId();
        const url = new URL(req.url || '', `http://${req.headers.host}`);
        const pharmacistId = url.searchParams.get('pharmacist_id') || 'anonymous';

        console.log(`Triage WS: Client ${clientId} connected (pharmacist: ${pharmacistId})`);

        // 发送欢迎消息
        ws.send(JSON.stringify({
            type: 'connected',
            client_id: clientId,
            subscribed: false,
            timestamp: new Date().toISOString()
        }));

        // 处理消息
        ws.on('message', (data: Buffer) => {
            try {
                const message = JSON.parse(data.toString());
                this.handleMessage(clientId, pharmacistId, ws, message);
            } catch (err) {
                console.error(`Triage WS: Failed to parse message from ${clientId}:`, err);
            }
        });

        // 处理断开
        ws.on('close', () => {
            this.handleDisconnect(clientId);
        });

        // 处理错误
        ws.on('error', (err) => {
            console.error(`Triage WS: Error for client ${clientId}:`, err);
            this.handleDisconnect(clientId);
        });
    }

    /**
     * 处理 WebSocket 消息
     */
    private handleMessage(
        clientId: string,
        pharmacistId: string,
        ws: WebSocket,
        message: { type: string; [key: string]: unknown }
    ): void {
        switch (message.type) {
            case 'subscribe':
                this.subscribeToQueue(clientId, pharmacistId, ws);
                break;

            case 'unsubscribe':
                this.unsubscribeFromQueue(clientId);
                break;

            case 'ping':
                ws.send(JSON.stringify({
                    type: 'pong',
                    timestamp: new Date().toISOString()
                }));
                break;

            default:
                console.log(`Triage WS: Unknown message type from ${clientId}: ${message.type}`);
        }
    }

    /**
     * 订阅队列更新
     */
    private subscribeToQueue(clientId: string, pharmacistId: string, ws: WebSocket): void {
        const subscription: QueueSubscription = {
            pharmacist_id: pharmacistId,
            ws,
            subscribed_at: new Date().toISOString()
        };

        this.subscriptions.set(clientId, subscription);

        console.log(`Triage WS: Client ${clientId} (${pharmacistId}) subscribed to queue updates`);

        ws.send(JSON.stringify({
            type: 'subscribed',
            pharmacist_id: pharmacistId,
            timestamp: new Date().toISOString()
        }));
    }

    /**
     * 取消订阅队列更新
     */
    private unsubscribeFromQueue(clientId: string): void {
        const subscription = this.subscriptions.get(clientId);
        if (subscription) {
            console.log(`Triage WS: Client ${clientId} (${subscription.pharmacist_id}) unsubscribed`);
            this.subscriptions.delete(clientId);
        }
    }

    /**
     * 处理客户端断开
     */
    private handleDisconnect(clientId: string): void {
        const subscription = this.subscriptions.get(clientId);
        if (subscription) {
            console.log(`Triage WS: Client ${clientId} (${subscription.pharmacist_id}) disconnected`);
            this.subscriptions.delete(clientId);
        }
    }

    /**
     * 广播队列更新到所有订阅者
     */
    notifyQueueUpdate(stats: {
        high_count: number;
        medium_count: number;
        low_count: number;
        total: number;
        last_updated: string;
    }): void {
        const message: QueueUpdateMessage = {
            type: 'queue_update',
            timestamp: new Date().toISOString(),
            data: stats
        };

        this.broadcast(message);
    }

    /**
     * 广播高风险处方警报
     */
    notifyHighRiskAlert(prescriptionId: string, riskLevel: string, riskScore: number, data?: unknown): void {
        const message: HighRiskAlertMessage = {
            type: 'high_risk_alert',
            prescription_id: prescriptionId,
            risk_level: riskLevel,
            risk_score: riskScore,
            timestamp: new Date().toISOString(),
            data
        };

        this.broadcast(message);
    }

    /**
     * 向特定药师发送通知
     */
    notifyPharmacist(pharmacistId: string, message: WebSocketMessage): boolean {
        let found = false;

        for (const [clientId, subscription] of this.subscriptions.entries()) {
            if (subscription.pharmacist_id === pharmacistId) {
                if (subscription.ws.readyState === WebSocket.OPEN) {
                    subscription.ws.send(JSON.stringify(message));
                    found = true;
                }
            }
        }

        return found;
    }

    /**
     * 广播消息到所有订阅者
     */
    private broadcast(message: WebSocketMessage): void {
        const messageStr = JSON.stringify(message);

        for (const [clientId, subscription] of this.subscriptions.entries()) {
            try {
                if (subscription.ws.readyState === WebSocket.OPEN) {
                    subscription.ws.send(messageStr);
                } else {
                    // 移除无效连接
                    console.log(`Triage WS: Removing dead client ${clientId}`);
                    this.subscriptions.delete(clientId);
                }
            } catch (err) {
                console.error(`Triage WS: Failed to send to client ${clientId}:`, err);
                this.subscriptions.delete(clientId);
            }
        }
    }

    /**
     * 获取订阅者统计
     */
    getSubscriptionStats(): { total: number; by_pharmacist: Record<string, number> } {
        const byPharmacist: Record<string, number> = {};

        for (const subscription of this.subscriptions.values()) {
            const pid = subscription.pharmacist_id;
            byPharmacist[pid] = (byPharmacist[pid] || 0) + 1;
        }

        return {
            total: this.subscriptions.size,
            by_pharmacist: byPharmacist
        };
    }

    /**
     * 生成客户端 ID
     */
    private generateClientId(): string {
        return `triage_ws_${Date.now()}_${Math.random().toString(36).substr(2, 9)}`;
    }

    /**
     * 关闭所有连接
     */
    close(): void {
        for (const [clientId, subscription] of this.subscriptions.entries()) {
            try {
                subscription.ws.close();
            } catch {
                // Ignore close errors
            }
        }
        this.subscriptions.clear();

        if (this.wsServer) {
            this.wsServer.close();
            this.wsServer = null;
        }
    }
}

// 导出单例
export const triageWsHandler = new TriageWsHandler();