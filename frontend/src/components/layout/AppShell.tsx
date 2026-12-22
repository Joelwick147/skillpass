import { Link, NavLink, Outlet } from "react-router-dom";
import { homePath, useAuth } from "../../features/auth/AuthContext";
import { Button } from "../ui";

const NAV: Record<string, { to: string; label: string }[]> = {
  student: [
    { to: "/wallet", label: "Wallet" },
    { to: "/wallet/share", label: "Share" },
    { to: "/wallet/shares", label: "My links" },
  ],
  issuer: [
    { to: "/issuer", label: "Overview" },
    { to: "/issuer/templates", label: "Templates" },
    { to: "/issuer/issue", label: "Issue" },
    { to: "/issuer/credentials", label: "Issued" },
  ],
  admin: [{ to: "/admin", label: "Dashboard" }],
};

export function AppShell() {
  const { user, signOut } = useAuth();
  if (!user) return null;
  return (
    <div className="min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:bg-white focus:p-2">
        Skip to content
      </a>
      <header className="border-b border-gray-200 bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-3">
          <Link to={homePath(user.role)} className="text-lg font-bold text-blue-800">
            SkillPass
          </Link>
          <nav aria-label="Main" className="flex flex-wrap gap-1">
            {NAV[user.role].map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end
                className={({ isActive }) =>
                  `rounded-md px-3 py-1.5 text-sm font-medium ${isActive ? "bg-blue-50 text-blue-800" : "text-gray-700 hover:bg-gray-100"}`
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
          <div className="flex items-center gap-3 text-sm text-gray-700">
            <span className="hidden sm:inline">{user.full_name}</span>
            <Button variant="secondary" onClick={signOut}>
              Sign out
            </Button>
          </div>
        </div>
      </header>
      <main id="main" className="mx-auto max-w-5xl px-4 py-6">
        <Outlet />
      </main>
    </div>
  );
}
