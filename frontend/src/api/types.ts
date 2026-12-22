export type Role = "student" | "issuer" | "admin";
export type VerifyStatus = "valid" | "invalid" | "expired" | "revoked";

export interface User {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  role: Role;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface IssuerBrief {
  name: string;
  slug: string;
  domain: string;
  verified: boolean;
}

export interface FieldInfo {
  key: string;
  label: string;
  shareable: boolean;
}

export interface WalletCredential {
  id: string;
  issuer: IssuerBrief;
  template_name: string;
  vc_type: string;
  claims: Record<string, unknown>;
  claim_fields: FieldInfo[];
  evidence_url: string | null;
  issued_at: string;
  valid_until: string | null;
  accepted_at: string | null;
  status: VerifyStatus;
  revoked_at: string | null;
  revocation_reason: string | null;
}

export interface IncomingCredential {
  id: string;
  issuer: IssuerBrief;
  template_name: string;
  claims: Record<string, unknown>;
  claim_fields: FieldInfo[];
  evidence_url: string | null;
  issued_at: string;
  offer_expires_at: string | null;
}

export interface ShareCreated {
  id: string;
  url: string;
  expires_at: string;
  label: string | null;
}

export interface ShareItem {
  id: string;
  label: string | null;
  status: "active" | "expired" | "revoked";
  created_at: string;
  expires_at: string | null;
  revoked_at: string | null;
  view_count: number;
  credentials: { credential_id: string; template_name: string; shared_fields: string[] }[];
}

// Issuer portal
export interface TemplateField {
  key: string;
  label: string;
  type: "string" | "integer" | "date";
  required: boolean;
  shareable: boolean;
}

export interface Template {
  id: string;
  issuer_id: string | null;
  name: string;
  vc_type: string;
  description: string | null;
  claim_fields: TemplateField[];
  evidence_required: boolean;
  is_system: boolean;
}

export interface IssuerProfile {
  id: string;
  name: string;
  slug: string;
  domain: string;
  did: string;
  logo_url: string | null;
  status: "pending" | "approved" | "rejected" | "suspended";
  domain_verified: boolean;
  dns_record_name: string;
  dns_record_value: string | null;
  approved_at: string | null;
  created_at: string;
}

export interface AdminIssuer extends IssuerProfile {
  owner_email: string;
}

export interface IssuedCredential {
  id: string;
  template_name: string;
  student_email: string;
  status: "pending" | "accepted" | "declined" | "revoked";
  issued_at: string;
  valid_until: string | null;
  accepted_at: string | null;
  declined_at: string | null;
  revoked_at: string | null;
  revocation_reason: string | null;
  claim_link: string | null;
}

export interface Metrics {
  issuers_approved: number;
  issuers_pending: number;
  credentials_issued: number;
  credentials_accepted_last_30_days: number;
  verifications_last_30_days: number;
  credentials_revoked: number;
}
