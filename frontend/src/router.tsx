import { Route, Routes } from "react-router-dom";
import { AppShell } from "./components/layout/AppShell";
import { Home, RequireRole } from "./components/layout/Guards";
import AdminPage from "./features/admin/AdminPage";
import LoginPage from "./features/auth/LoginPage";
import RegisterPage from "./features/auth/RegisterPage";
import IssuedPage from "./features/issuer/IssuedPage";
import IssuePage from "./features/issuer/IssuePage";
import IssuerHome from "./features/issuer/IssuerHome";
import TemplatesPage from "./features/issuer/TemplatesPage";
import ClaimPage from "./features/wallet/ClaimPage";
import CredentialDetailPage from "./features/wallet/CredentialDetailPage";
import SharePage from "./features/wallet/SharePage";
import SharesPage from "./features/wallet/SharesPage";
import WalletPage from "./features/wallet/WalletPage";

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<Home />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />

      <Route element={<RequireRole roles={["student"]} />}>
        <Route element={<AppShell />}>
          <Route path="/wallet" element={<WalletPage />} />
          <Route path="/wallet/credentials/:id" element={<CredentialDetailPage />} />
          <Route path="/wallet/share" element={<SharePage />} />
          <Route path="/wallet/shares" element={<SharesPage />} />
          <Route path="/claim/:token" element={<ClaimPage />} />
        </Route>
      </Route>

      <Route element={<RequireRole roles={["issuer"]} />}>
        <Route element={<AppShell />}>
          <Route path="/issuer" element={<IssuerHome />} />
          <Route path="/issuer/templates" element={<TemplatesPage />} />
          <Route path="/issuer/issue" element={<IssuePage />} />
          <Route path="/issuer/credentials" element={<IssuedPage />} />
        </Route>
      </Route>

      <Route element={<RequireRole roles={["admin"]} />}>
        <Route element={<AppShell />}>
          <Route path="/admin" element={<AdminPage />} />
        </Route>
      </Route>

      <Route path="*" element={<p className="p-8 text-center text-gray-700">Page not found.</p>} />
    </Routes>
  );
}
