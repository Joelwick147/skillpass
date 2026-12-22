import { api } from "./client";
import type { TokenResponse, User } from "./types";

export const login = (email: string, password: string) =>
  api<TokenResponse>("/auth/login", { method: "POST", body: { email, password } });

export const register = (body: {
  email: string;
  password: string;
  full_name: string;
  role: "student" | "issuer";
}) => api<TokenResponse>("/auth/register", { method: "POST", body });

export const me = () => api<User>("/auth/me");
