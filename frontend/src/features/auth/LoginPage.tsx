import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Alert, Button, Card, Field } from "../../components/ui";
import { errorMessage } from "../../lib/format";
import { homePath, useAuth } from "./AuthContext";

/** Only follow same-site paths, so a crafted ?next= cannot send people elsewhere. */
export function safeNext(next: string | null): string | null {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : null;
}

export default function LoginPage() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const user = await signIn(email, password);
      navigate(safeNext(params.get("next")) ?? homePath(user.role), { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  const next = params.get("next");
  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <h1 className="mb-1 text-center text-3xl font-bold text-blue-800">SkillPass</h1>
      <p className="mb-6 text-center text-sm text-gray-600">Credentials employers can verify in seconds.</p>
      <Card>
        <form onSubmit={submit} className="space-y-4">
          <h2 className="text-lg font-semibold">Sign in</h2>
          {error && <Alert>{error}</Alert>}
          <Field id="email" label="Email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          <Field id="password" label="Password" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          <Button type="submit" disabled={busy} className="w-full">
            {busy ? "Signing in…" : "Sign in"}
          </Button>
        </form>
      </Card>
      <p className="mt-4 text-center text-sm text-gray-700">
        New here?{" "}
        <Link className="font-medium text-blue-700 underline" to={next ? `/register?next=${encodeURIComponent(next)}` : "/register"}>
          Create an account
        </Link>
      </p>
    </div>
  );
}
