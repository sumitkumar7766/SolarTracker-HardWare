// WebSocket & REST API service connecting the existing frontend to FastAPI backend
const BACKEND_WS_URL = import.meta.env.VITE_WS_URL || 'ws://127.0.0.1:8000/ws';
const BACKEND_API_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000';

class TrackerWebSocketService {
  constructor() {
    this.ws = null;
    this.listeners = new Set();
    this.statusListeners = new Set();
    this.reconnectTimer = null;
    this.isConnected = false;
    this.status = 'DISCONNECTED'; // 'CONNECTING' | 'CONNECTED' | 'DISCONNECTED' | 'RECONNECTING'
  }

  connect() {
    if (this.ws && (this.ws.readyState === WebSocket.OPEN || this.ws.readyState === WebSocket.CONNECTING)) {
      return;
    }

    this.setStatus('CONNECTING');
    try {
      this.ws = new WebSocket(BACKEND_WS_URL);

      this.ws.onopen = () => {
        this.isConnected = true;
        this.setStatus('CONNECTED');
        if (this.reconnectTimer) {
          clearTimeout(this.reconnectTimer);
          this.reconnectTimer = null;
        }
      };

      this.ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          this.notifyListeners(data);
        } catch {
          // ignore malformed packets
        }
      };

      this.ws.onerror = () => {
        this.setStatus('DISCONNECTED');
      };

      this.ws.onclose = () => {
        this.isConnected = false;
        this.setStatus('RECONNECTING');
        this.scheduleReconnect();
      };
    } catch {
      this.setStatus('DISCONNECTED');
      this.scheduleReconnect();
    }
  }

  scheduleReconnect() {
    if (this.reconnectTimer) return;
    this.reconnectTimer = setTimeout(() => {
      this.reconnectTimer = null;
      this.connect();
    }, 2000);
  }

  setStatus(status) {
    this.status = status;
    this.statusListeners.forEach((cb) => {
      try {
        cb(status);
      } catch {}
    });
  }

  subscribe(callback) {
    this.listeners.add(callback);
    return () => this.listeners.delete(callback);
  }

  subscribeStatus(callback) {
    this.statusListeners.add(callback);
    callback(this.status);
    return () => this.statusListeners.delete(callback);
  }

  notifyListeners(data) {
    this.listeners.forEach((cb) => {
      try {
        cb(data);
      } catch {}
    });
  }

  disconnect() {
    if (this.reconnectTimer) {
      clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.ws) {
      this.ws.close();
      this.ws = null;
    }
    this.isConnected = false;
    this.setStatus('DISCONNECTED');
  }

  // REST Query Helpers
  async getTrackerState() {
    const res = await fetch(`${BACKEND_API_URL}/api/tracker`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  }

  async getConfig() {
    const res = await fetch(`${BACKEND_API_URL}/api/config`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  }

  async updateConfig(payload) {
    const res = await fetch(`${BACKEND_API_URL}/api/config`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  }

  async getSerialPorts() {
    const res = await fetch(`${BACKEND_API_URL}/api/serial/ports`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  }

  async reconnectSerial(port) {
    const res = await fetch(`${BACKEND_API_URL}/api/serial/reconnect`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ port }),
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return res.json();
  }

  // REST Command Helpers
  async startTracking() {
    const res = await fetch(`${BACKEND_API_URL}/api/tracker/start`, { method: 'POST' });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.detail || `HTTP ${res.status}`);
    return body;
  }

  async stopTracking() {
    const res = await fetch(`${BACKEND_API_URL}/api/tracker/stop`, { method: 'POST' });
    return res.json().catch(() => ({}));
  }

  async setMode(mode) {
    const res = await fetch(`${BACKEND_API_URL}/api/tracker/mode`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ mode }),
    });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.detail || `HTTP ${res.status}`);
    return body;
  }

  async emergencyStop() {
    const res = await fetch(`${BACKEND_API_URL}/api/motors/stop`, { method: 'POST' });
    return res.json().catch(() => ({}));
  }

  async resetEmergencyStop() {
    const res = await fetch(`${BACKEND_API_URL}/api/motors/emergency-reset`, { method: 'POST' });
    return res.json().catch(() => ({}));
  }

  async resetRotation() {
    const res = await fetch(`${BACKEND_API_URL}/api/motors/reset-rotation`, { method: 'POST' });
    return res.json().catch(() => ({}));
  }

  async jogAzimuth(direction, durationMs = null) {
    const endpoint = direction > 0 ? 'right' : direction < 0 ? 'left' : 'stop';
    const qs = direction !== 0 && durationMs !== null ? `?duration_ms=${encodeURIComponent(durationMs)}` : '';
    const res = await fetch(`${BACKEND_API_URL}/api/motors/azimuth/${endpoint}${qs}`, { method: 'POST' });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.detail || `HTTP ${res.status}`);
    return body;
  }

  async jogElevation(direction, step = 5) {
    const endpoint = direction > 0 ? 'up' : direction < 0 ? 'down' : 'stop';
    const qs = direction !== 0 ? `?step=${encodeURIComponent(step)}` : '';
    const res = await fetch(`${BACKEND_API_URL}/api/motors/elevation/${endpoint}${qs}`, { method: 'POST' });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.detail || `HTTP ${res.status}`);
    return body;
  }
}

export const trackerWS = new TrackerWebSocketService();
