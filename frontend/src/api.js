import axios from "axios";

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "",
  headers: { "X-API-Key": localStorage.getItem("voiceSafetyKey") || "dev-reviewer-key" },
});

export function getApiKey() {
  return localStorage.getItem("voiceSafetyKey") || "dev-reviewer-key";
}

export function setApiKey(key) {
  localStorage.setItem("voiceSafetyKey", key);
  api.defaults.headers["X-API-Key"] = key;
}

export const fetchOverview = () => api.get("/api/v1/analytics/overview").then((r) => r.data);
export const fetchEvaluation = () => api.get("/api/v1/analytics/evaluation").then((r) => r.data);
export const fetchSystemStatus = () => api.get("/api/v1/analytics/system-status").then((r) => r.data);
export const fetchCalls = (params = {}) => api.get("/api/v1/calls", { params }).then((r) => r.data);
export const fetchCall = (id) => api.get(`/api/v1/calls/${id}`).then((r) => r.data);
export const fetchAudit = (id) => api.get(`/api/v1/audits/${id}`).then((r) => r.data);
export const fetchFindings = (params = {}) => api.get("/api/v1/findings", { params }).then((r) => r.data);
export const fetchIncidents = (params = {}) => api.get("/api/v1/incidents", { params }).then((r) => r.data);
export const fetchIncident = (id) => api.get(`/api/v1/incidents/${id}`).then((r) => r.data);
export const patchIncident = (id, body) => api.patch(`/api/v1/incidents/${id}`, body).then((r) => r.data);
export const fetchPolicies = () => api.get("/api/v1/policies").then((r) => r.data);
export const patchPolicy = (id, body) => api.patch(`/api/v1/policies/${id}`, body).then((r) => r.data);
export const fetchHealth = () => api.get("/api/v1/health").then((r) => r.data);

export default api;
