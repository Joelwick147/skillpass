import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { Alert, Button, Card, Field, SelectField } from "../../components/ui";
import { errorMessage } from "../../lib/format";
import { homePath, useAuth } from "./AuthContext";
import { safeNext } from "./LoginPage";

export default function RegisterPage() {
  const { signUp } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [form, setForm] = useState({ full_name: "", email: "", password: "", role: "student" as "student" | "issuer" });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const user = await signUp(form);
      navigate(safeNext(params.get("next")) ?? homePath(user.role), { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-md px-4 py-12">
      <h1 className="mb-6 text-center text-3xl font-bold text-blue-800">SkillPass</h1>
      <Card>
        <form onSubmit={submit} className="space-y-4">
          <h2 className="text-lg font-semibold">Create your account</h2>
          {error && <Alert>{error}</Alert>}
          <SelectField id="role" label="I am a" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as "student" | "issuer" })}>
            <option value="student">Student (I receive and share credentials)</option>
            <option value="issuer">Issuer (I issue credentials)</option>
          </SelectField>
          <Field id="name" label="Full name" required minLength={2} autoComplete="name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          <Field
            id="email"
            label="Email"
            type="email"
            required
            autoComplete="email"
            hint={form.role === "student" ? "Use the email address your issuer has on file. Credentials are matched by email." : undefined}
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
          />
          <Field id="password" label="Password" type="password" required minLength={10} autoComplete="new-password" hint="At least 10 characters." value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
          <Button type="submit" disabled={busy} className="w-full">
            {busy ? "Creating…" : "Create account"}
          </Button>
        </form>
      </Card>
      <p className="mt-4 text-center text-sm text-gray-700">
        Already registered?{" "}
        <Link className="font-medium text-blue-700 underline" to="/login">
          Sign in
        </Link>
      </p>
    </div>
  );
}
