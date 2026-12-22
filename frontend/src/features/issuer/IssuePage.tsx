import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { fetchTemplates, issueCredential } from "../../api/issuer";
import type { IssuedCredential } from "../../api/types";
import { Alert, Button, Card, CopyButton, Field, Loading, PageTitle, SelectField } from "../../components/ui";
import { errorMessage, toIsoEndOfDay } from "../../lib/format";

function Issued({ issued, onAgain }: { issued: IssuedCredential; onAgain: () => void }) {
  return (
    <>
      <PageTitle title="Credential issued and signed" />
      <Card className="max-w-xl">
        <p className="text-sm text-gray-700">
          Send this link to <strong>{issued.student_email}</strong>. They sign in with that email address to accept the
          credential.
        </p>
        <p className="mt-3 break-all rounded-lg bg-gray-50 p-3 text-sm">{issued.claim_link}</p>
        <div className="mt-3 flex flex-wrap gap-2">
          {issued.claim_link && <CopyButton text={issued.claim_link} />}
          <Button variant="secondary" onClick={onAgain}>
            Issue another
          </Button>
        </div>
        <div className="mt-4">
          <Alert kind="warning">
            This is the only time the link is shown, because it lets the holder claim the credential. If it is lost,
            create a new one from <Link className="underline" to="/issuer/credentials">Issued credentials</Link>.
          </Alert>
        </div>
      </Card>
    </>
  );
}

export default function IssuePage() {
  const queryClient = useQueryClient();
  const templates = useQuery({ queryKey: ["templates"], queryFn: fetchTemplates });
  const [email, setEmail] = useState("");
  const [templateId, setTemplateId] = useState("");
  const [values, setValues] = useState<Record<string, string>>({});
  const [evidence, setEvidence] = useState("");
  const [until, setUntil] = useState("");
  const [result, setResult] = useState<IssuedCredential | null>(null);

  const template = templates.data?.find((t) => t.id === templateId);

  const issue = useMutation({
    mutationFn: () => {
      if (!template) throw new Error("Choose a template");
      const claims: Record<string, string | number> = {};
      for (const f of template.claim_fields) {
        const raw = (values[f.key] ?? "").trim();
        if (raw === "") continue;
        claims[f.key] = f.type === "integer" ? Number(raw) : raw;
      }
      return issueCredential({
        student_email: email.trim(),
        template_id: template.id,
        claims,
        ...(evidence.trim() ? { evidence_url: evidence.trim() } : {}),
        ...(until ? { valid_until: toIsoEndOfDay(until) } : {}),
      });
    },
    onSuccess: (r) => {
      setResult(r);
      queryClient.invalidateQueries({ queryKey: ["issued"] });
    },
  });

  if (templates.isLoading) return <Loading />;
  if (templates.error) return <Alert>{errorMessage(templates.error)}</Alert>;
  if (result) {
    return (
      <Issued
        issued={result}
        onAgain={() => {
          setResult(null);
          setValues({});
          setEvidence("");
          setUntil("");
          setEmail("");
        }}
      />
    );
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    issue.mutate();
  }

  return (
    <>
      <PageTitle title="Issue a credential" subtitle="The credential is signed on the server with your issuer key." />
      <Card className="max-w-2xl">
        <form onSubmit={submit} className="space-y-4">
          {issue.error && <Alert>{errorMessage(issue.error)}</Alert>}
          <Field id="student" label="Student's email" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          <SelectField id="template" label="Template" required value={templateId} onChange={(e) => { setTemplateId(e.target.value); setValues({}); }}>
            <option value="">Choose…</option>
            {(templates.data ?? []).map((t) => (
              <option key={t.id} value={t.id}>
                {t.name}
              </option>
            ))}
          </SelectField>

          {template && (
            <>
              {template.claim_fields.map((f) => (
                <Field
                  key={f.key}
                  id={`f-${f.key}`}
                  label={`${f.label}${f.required ? "" : " (optional)"}`}
                  type={f.type === "date" ? "date" : f.type === "integer" ? "number" : "text"}
                  required={f.required}
                  hint={f.shareable ? undefined : "Never shown on share links."}
                  value={values[f.key] ?? ""}
                  onChange={(e) => setValues({ ...values, [f.key]: e.target.value })}
                />
              ))}
              <Field
                id="evidence"
                label={`Evidence link${template.evidence_required ? "" : " (optional)"}`}
                type="url"
                placeholder="https://"
                required={template.evidence_required}
                hint="Must start with https://"
                value={evidence}
                onChange={(e) => setEvidence(e.target.value)}
              />
              <Field id="until" label="Valid until (optional)" type="date" value={until} onChange={(e) => setUntil(e.target.value)} />
            </>
          )}
          <Button type="submit" disabled={!template || issue.isPending}>
            {issue.isPending ? "Signing…" : "Issue credential"}
          </Button>
        </form>
      </Card>
    </>
  );
}
