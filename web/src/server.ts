import express from 'express';
import cors from 'cors';
import { createServer } from 'http';
import { WebSocketServer, WebSocket } from 'ws';
import path from 'path';
import dotenv from 'dotenv';

dotenv.config();

// 请求日志中间件
const requestLogger = (req: express.Request, res: express.Response, next: express.NextFunction) => {
  const start = Date.now();
  const { method, url } = req;
  res.on('finish', () => {
    const duration = Date.now() - start;
    const { statusCode } = res;
    console.log(`[${new Date().toISOString()}] ${method} ${url} ${statusCode} - ${duration}ms`);
  });
  next();
};

const app = express();
const PORT = process.env.PORT || 3000;

app.use(requestLogger);
app.use(cors());
app.use(express.json());
app.use(express.static(path.join(__dirname)));

const server = createServer(app);
const wss = new WebSocketServer({ server, path: '/ws/alerts' });

wss.on('connection', (ws: WebSocket) => {
  console.log('[WS] Client connected to alerts websocket');

  ws.on('close', () => {
    console.log('[WS] Client disconnected from alerts websocket');
  });
});

app.get('/api/health', (req, res) => {
  res.json({ status: 'ok', timestamp: new Date().toISOString() });
});

import tatRoutes from './routes/tat';
app.use('/api/tat', tatRoutes);

import alertsRoutes from './routes/alerts';
app.use('/api/alerts', alertsRoutes);

import deptReportRoutes from './routes/deptReport';
app.use('/api/dept-report', deptReportRoutes);

import exportRoutes from './routes/export';
app.use('/api/export', exportRoutes);

app.get('/dashboard.html', (req, res) => {
  res.sendFile(path.join(__dirname, 'dashboard.html'));
});

app.get('/', (req, res) => {
  res.sendFile(path.join(__dirname, 'index.html'));
});

wss.on('connection', (ws: WebSocket) => {
  setInterval(() => {
    if (ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ type: 'heartbeat', timestamp: new Date().toISOString() }));
    }
  }, 30000);
});

server.listen(PORT, () => {
  console.log(`[Server] Pathology TAT Monitor Web running on http://localhost:${PORT}`);
  console.log(`[Server] Dashboard: http://localhost:${PORT}/dashboard.html`);
  console.log(`[WS] WebSocket alerts endpoint: ws://localhost:${PORT}/ws/alerts`);
});

export { app, server, wss };