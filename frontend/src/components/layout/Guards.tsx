import { Navigate, Outlet, useLocation } from "react-router-dom";
import type { Role } from "../../api/types";
import { homePath, useAuth } from "../../features/auth/AuthContext";
import { Loading } from "../ui";

export function RequireRole({ roles }: { roles: Role[] }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Loading />;
  if (!user) {
    const next = encodeURIComponent(location.pathname + location.search);
    return <Navigate to={`/login?next=${next}`} replace />;
  }
  if (!roles.includes(user.role)) return <Navigate to={homePath(user.role)} replace />;
  return <Outlet />;
}

export function Home() {
  const { user, loading } = useAuth();
  if (loading) return <Loading />;
  return <Navigate to={user ? homePath(user.role) : "/login"} replace />;
}
