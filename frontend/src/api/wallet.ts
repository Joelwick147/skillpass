import { api } from "./client";
import type { IncomingCredential, ShareCreated, ShareItem, WalletCredential } from "./types";

export const fetchWallet = () => api<WalletCredential[]>("/wallet");
export const fetchWalletItem = (id: string) => api<WalletCredential>(`/wallet/${id}`);
export const fetchIncoming = () => api<IncomingCredential[]>("/wallet/incoming");
export const previewClaim = (token: string) => api<IncomingCredential>(`/claims/${token}`);

export const acceptCredential = (id: string) =>
  api<unknown>(`/credentials/${id}/accept`, { method: "POST" });
export const declineCredential = (id: string) =>
  api<unknown>(`/credentials/${id}/reject`, { method: "POST" });

export const fetchShares = () => api<ShareItem[]>("/shares");
export const createShare = (body: {
  credential_ids: string[];
  disclosed_fields: Record<string, string[]>;
  expires_at?: string;
  label?: string;
}) => api<ShareCreated>("/shares", { method: "POST", body });
export const revokeShare = (id: string) =>
  api<ShareItem>(`/shares/${id}`, { method: "DELETE" });
