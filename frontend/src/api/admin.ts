import { api } from "./client";
import type { AdminIssuer, Metrics } from "./types";

export const fetchMetrics = () => api<Metrics>("/admin/metrics");
export const fetchAdminIssuers = () => api<AdminIssuer[]>("/admin/issuers");
export const approveIssuer = (id: string, domain_verified: boolean) =>
  api<AdminIssuer>(`/admin/issuers/${id}/approve`, { method: "POST", body: { domain_verified } });
export const rejectIssuer = (id: string, reason: string) =>
  api<AdminIssuer>(`/admin/issuers/${id}/reject`, { method: "POST", body: { reason } });
export const suspendIssuer = (id: string, reason: string) =>
  api<AdminIssuer>(`/admin/issuers/${id}/suspend`, { method: "POST", body: { reason } });
