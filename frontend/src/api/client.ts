import axios from 'axios';
import { getUserId, getUserRole } from '@/lib/userId';

const baseURL = import.meta.env.VITE_API_BASE_URL ?? '';

export const api = axios.create({
  baseURL,
  headers: { 'Content-Type': 'application/json' },
  timeout: 120_000,
});

// Attach the stable browser user id and the selected role to every request so
// the backend can isolate per-user chat history and enforce role-based access.
api.interceptors.request.use((config) => {
  try {
    const uid = getUserId();
    config.headers = config.headers ?? {};
    (config.headers as Record<string, string>)['X-User-Id'] = uid;

    const role = getUserRole();
    if (role) {
      (config.headers as Record<string, string>)['X-User-Role'] = role;
    }
  } catch {
    /* ignore */
  }
  return config;
});

api.interceptors.response.use(
  (r) => r,
  (err) => {
    // surface backend error messages to React Query consumers
    const detail = err?.response?.data?.detail ?? err.message;
    return Promise.reject(new Error(detail));
  },
);
