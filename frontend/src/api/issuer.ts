import { api } from "./client";
import type { IssuedCredential, IssuerProfile, Template, TemplateField } from "./types";

export const myIssuer = () => api<IssuerProfile>("/issuers/me");
export const applyAsIssuer = (body: { name: string; domain: string }) =>
  api<IssuerProfile>("/issuers/apply", { method: "POST", body });

export const fetchTemplates = () => api<Template[]>("/templates");
export const createTemplate = (body: {
  name: string;
  description?: string;
  claim_fields: TemplateField[];
  evidence_required: boolean;
}) => api<Template>("/templates", { method: "POST", body });

export const issueCredential = (body: {
  student_email: string;
  template_id: string;
  claims: Record<string, string | number>;
  evidence_url?: string;
  valid_until?: string;
}) => api<IssuedCredential>("/credentials/issue", { method: "POST", body });

export const fetchIssued = () => api<IssuedCredential[]>("/credentials/issued");
export const revokeCredential = (id: string, reason: string) =>
  api<IssuedCredential>(`/credentials/${id}/revoke`, { method: "POST", body: { reason } });
export const newClaimLink = (id: string) =>
  api<IssuedCredential>(`/credentials/${id}/claim-link`, { method: "POST" });
