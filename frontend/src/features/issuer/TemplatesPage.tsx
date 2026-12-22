import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { createTemplate, fetchTemplates } from "../../api/issuer";
import type { TemplateField } from "../../api/types";
import { Alert, Button, Card, Field, Loading, PageTitle, SelectField } from "../../components/ui";
import { errorMessage } from "../../lib/format";

const blank = (): TemplateField => ({ key: "", label: "", type: "string", required: true, shareable: true });

function slug(label: string) {
  return label.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "").slice(0, 40);
}

function NewTemplate({ onDone }: { onDone: () => void }) {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [evidence, setEvidence] = useState(false);
  const [fields, setFields] = useState<TemplateField[]>([
    { ...blank(), key: "student_name", label: "Student name" },
  ]);

  const create = useMutation({
    mutationFn: () =>
      createTemplate({
        name,
        description: description || undefined,
        claim_fields: fields.map((f) => ({ ...f, key: f.key || slug(f.label) })),
        evidence_required: evidence,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["templates"] });
      onDone();
    },
  });

  const update = (i: number, patch: Partial<TemplateField>) =>
    setFields((prev) => prev.map((f, idx) => (idx === i ? { ...f, ...patch } : f)));

  function submit(e: FormEvent) {
    e.preventDefault();
    create.mutate();
  }

  return (
    <Card className="mb-6">
      <form onSubmit={submit} className="space-y-4">
        <h2 className="text-lg font-semibold">New template</h2>
        {create.error && <Alert>{errorMessage(create.error)}</Alert>}
        <Field id="tname" label="Template name" required minLength={2} value={name} onChange={(e) => setName(e.target.value)} />
        <Field id="tdesc" label="Description (optional)" value={description} onChange={(e) => setDescription(e.target.value)} />
        <fieldset className="space-y-3">
          <legend className="text-sm font-medium">Details on the credential</legend>
          {fields.map((f, i) => (
            <div key={i} className="grid gap-2 rounded-lg border border-gray-200 p-3 sm:grid-cols-6">
              <div className="sm:col-span-2">
                <Field id={`label-${i}`} label="Label" required value={f.label} onChange={(e) => update(i, { label: e.target.value, key: slug(e.target.value) })} />
              </div>
              <SelectField id={`type-${i}`} label="Type" value={f.type} onChange={(e) => update(i, { type: e.target.value as TemplateField["type"] })}>
                <option value="string">Text</option>
                <option value="integer">Whole number</option>
                <option value="date">Date</option>
              </SelectField>
              <label className="flex items-center gap-2 self-end pb-2 text-sm">
                <input type="checkbox" checked={f.required} onChange={(e) => update(i, { required: e.target.checked })} /> Required
              </label>
              <label className="flex items-center gap-2 self-end pb-2 text-sm">
                <input type="checkbox" checked={f.shareable} onChange={(e) => update(i, { shareable: e.target.checked })} /> Shareable
              </label>
              <div className="self-end">
                <Button type="button" variant="secondary" disabled={fields.length === 1} onClick={() => setFields(fields.filter((_, idx) => idx !== i))}>
                  Remove
                </Button>
              </div>
            </div>
          ))}
          <Button type="button" variant="secondary" onClick={() => setFields([...fields, blank()])}>
            Add detail
          </Button>
          <p className="text-xs text-gray-600">Details that are not shareable can never appear on a share link, for example a student number.</p>
        </fieldset>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={evidence} onChange={(e) => setEvidence(e.target.checked)} /> Require an evidence link when issuing
        </label>
        <div className="flex gap-2">
          <Button type="submit" disabled={create.isPending}>
            Save template
          </Button>
          <Button type="button" variant="secondary" onClick={onDone}>
            Cancel
          </Button>
        </div>
      </form>
    </Card>
  );
}

export default function TemplatesPage() {
  const [creating, setCreating] = useState(false);
  const { data, isLoading, error } = useQuery({ queryKey: ["templates"], queryFn: fetchTemplates });
  if (isLoading) return <Loading />;
  if (error) return <Alert>{errorMessage(error)}</Alert>;

  return (
    <>
      <PageTitle
        title="Templates"
        subtitle="Four standard templates are ready to use. Approved issuers can add their own."
        action={!creating && <Button onClick={() => setCreating(true)}>New template</Button>}
      />
      {creating && <NewTemplate onDone={() => setCreating(false)} />}
      <div className="grid gap-4 md:grid-cols-2">
        {(data ?? []).map((t) => (
          <Card key={t.id}>
            <div className="flex items-start justify-between gap-2">
              <h2 className="font-semibold">{t.name}</h2>
              <span className="rounded bg-gray-100 px-2 py-0.5 text-xs text-gray-700">{t.is_system ? "Standard" : "Yours"}</span>
            </div>
            {t.description && <p className="mt-1 text-sm text-gray-600">{t.description}</p>}
            <ul className="mt-3 space-y-1 text-sm">
              {t.claim_fields.map((f) => (
                <li key={f.key}>
                  {f.label}
                  <span className="text-gray-600">
                    {" "}
                    · {f.type}
                    {f.required ? "" : ", optional"}
                    {f.shareable ? "" : ", never shared"}
                  </span>
                </li>
              ))}
            </ul>
            {t.evidence_required && <p className="mt-2 text-xs text-gray-600">Evidence link required</p>}
          </Card>
        ))}
      </div>
    </>
  );
}
