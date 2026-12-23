/**
 * API Client
 * FastAPI 백엔드와 통신하는 클라이언트
 */

import axios from 'axios';

const API_BASE_URL = import.meta.env.VITE_API_URL || (import.meta.env.DEV ? 'http://localhost:8000' : window.location.origin);

export const apiClient = axios.create({
  baseURL: API_BASE_URL,
  timeout: 10000,
});

apiClient.interceptors.request.use(config => {
  const token = localStorage.getItem('token');
  if (token && !config.url?.startsWith('/api/auth/login')) config.headers.Authorization = 'Bearer ' + token;
  return config;
});

apiClient.interceptors.response.use(response => response, error => {
  const status = error.response?.status;
  const data = error.response?.data;
  if (status === 401 && error.config?.headers?.Authorization === 'Bearer ' + localStorage.getItem('token')) {
    window.dispatchEvent(new Event('session-expired'));
  }
  const detail = data?.detail ?? data?.error;
  error.message = Array.isArray(detail) ? detail.map(item => item.msg).join(', ') : detail || error.message;
  if ([403,409,422].includes(status)) window.dispatchEvent(new CustomEvent('api-error',{detail:error.message}));
  return Promise.reject(error);
});

function socket(url: string) {
  const ws = new WebSocket(url);
  ws.addEventListener('open', () => ws.send(JSON.stringify({type:'auth',token:localStorage.getItem('token')})));
  return ws;
}

// API Methods
export const api = {
  // Bot Control
  bot: {
    getStatus: () => apiClient.get('/api/bot/status'),
    start: (tickers?: string[]) => apiClient.post('/api/bot/start', { tickers }),
    stop: () => apiClient.post('/api/bot/stop'),
    retrain: () => apiClient.post('/api/bot/retrain'),
    updateRecommendations: () => apiClient.post('/api/bot/update-recommendations'),
    updateConfig: (config: any) => apiClient.post('/api/bot/config', config),
    toggleTicker: (ticker: string) => apiClient.post('/api/bot/ticker/toggle', { ticker }),
  },

  // Data
  data: {
    equity: () => apiClient.get('/api/data/equity'),
    getBalance: () => apiClient.get('/api/data/balance'),
    getHistory: (page = 1, pageSize = 20, status?: string) =>
      apiClient.get('/api/data/history', { params: { page, page_size: pageSize, status } }),
    getRecommendations: () => apiClient.get('/api/data/recommendations'),
    getOHLCV: (ticker: string, interval = 'day') =>
      apiClient.get(`/api/data/ohlcv/${ticker}`, { params: { interval } }),
    getStatistics: () => apiClient.get('/api/data/statistics'),
    getPositions: () => apiClient.get('/api/data/positions'),
  },

  // WebSocket
  ws: {
    connectLive: () => {
      const wsUrl = API_BASE_URL.replace('http', 'ws') + '/ws/live';
      return socket(wsUrl);
    },
    connectLogs: () => {
      const wsUrl = API_BASE_URL.replace('http', 'ws') + '/ws/logs';
      return socket(wsUrl);
    },
  },
};

export default api;
