import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { QRCodeSVG } from "qrcode.react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useSearchParams } from "react-router-dom";
import type { ShareCreated } from "../../api/types";
import { createShare, fetchWallet } from "../../api/wallet";
import { Alert, Button, Card, CopyButton, Empty, Field, Loading, PageTitle, StatusBadge } from "../../components/ui";
import { errorMessage, formatDate, toIsoEndOfDay } from "../../lib/format";

const dayOffset = (days: number) => new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10);

function ShareResult({ share, onAgain }: { share: ShareCreated; onAgain: () => void }) {
  return (
    <>
      <PageTitle title="Your share link is ready" />
      <Card className="max-w-xl">
        <div className="flex justify-center rounded-lg bg-white p-4">
          <QRCodeSVG value={share.url} size={220} marginSize={2} title="QR code for your share link" />
        </div>
        <p className="mt-4 break-all rounded-lg bg-gray-50 p-3 text-sm">{share.url}</p>
        <div className="mt-3 flex flex-wrap gap-2">
          <CopyButton text={share.url} />
          <Button variant="secondary" onClick={onAgain}>
            Create another
          </Button>
        </div>
        <div className="mt-4 space-y-2">
          <Alert kind="warning">
            This is the only time the full link is shown. Copy it or save the QR code now. If you lose it, turn it off
            in <Link className="underline" to="/wallet/shares">My links</Link> and create a new one.
          </Alert>
          <p className="text-sm text-gray-700">Expires {formatDate(share.expires_at)}. You can turn it off at any time.</p>
        </div>
      </Card>
    </>
  );
}

export default function SharePage() {
  const queryClient = useQueryClient();
  const [params] = useSearchParams();
  const wallet = useQuery({ queryKey: ["wallet"], queryFn: fetchWallet });
  const [selected, setSelected] = useState<Record<string, string[]>>({});
  const [label, setLabel] = useState("");
  const [expiry, setExpiry] = useState("");
  const [result, setResult] = useState<ShareCreated | null>(null);
  const preselected = useRef(false);

  const mutation = useMutation({
    mutationFn: () =>
      createShare({
        credential_ids: Object.keys(selected),
        disclosed_fields: selected,
        ...(expiry ? { expires_at: toIsoEndOfDay(expiry) } : {}),
        ...(label.trim() ? { label: label.trim() } : {}),
      }),
    onSuccess: (share) => {
      setResult(share);
      queryClient.invalidateQueries({ queryKey: ["shares"] });
    },
  });

  const shareable = (wallet.data ?? []).filter((c) => c.status !== "revoked" && c.status !== "invalid");

  useEffect(() => {
    const wanted = params.get("credential");
    if (!preselected.current && wanted && shareable.some((c) => c.id === wanted)) {
      preselected.current = true;
      setSelected({ [wanted]: [] });
    }
  }, [params, shareable]);

  if (wallet.isLoading) return <Loading />;
  if (wallet.isError) return <Alert>{errorMessage(wallet.error)}</Alert>;
  if (result) {
    return (
      <ShareResult
        share={result}
        onAgain={() => {
          setResult(null);
          setSelected({});
          setLabel("");
          setExpiry("");
        }}
      />
    );
  }
  if (shareable.length === 0) {
    return (
      <>
        <PageTitle title="Share credentials" />
        <Empty title="Nothing to share yet">Accept a credential in your wallet first.</Empty>
      </>
    );
  }

  const toggleCredential = (id: string) =>
    setSelected((prev) => {
      const next = { ...prev };
      if (id in next) delete next[id];
      else next[id] = [];
      return next;
    });

  const toggleField = (id: string, key: string) =>
    setSelected((prev) => {
      const cur = prev[id] ?? [];
      return { ...prev, [id]: cur.includes(key) ? cur.filter((k) => k !== key) : [...cur, key] };
    });

  function submit(e: FormEvent) {
    e.preventDefault();
    mutation.mutate();
  }

  const count = Object.keys(selected).length;
  return (
    <>
      <PageTitle
        title="Share credentials"
        subtitle="Choose what an employer can see. Anything you leave unticked stays off the page."
      />
      <form onSubmit={submit} className="space-y-4">
        {shareable.map((c) => {
          const on = c.id in selected;
          const chosen = selected[c.id] ?? [];
          const allowed = c.claim_fields.filter((f) => f.shareable);
          return (
            <Card key={c.id} className={on ? "border-blue-500 ring-1 ring-blue-500" : ""}>
              <div className="flex items-start justify-between gap-3">
                <label className="flex cursor-pointer items-start gap-3">
                  <input
                    type="checkbox"
                    className="mt-1 h-5 w-5"
                    checked={on}
                    onChange={() => toggleCredential(c.id)}
                  />
                  <span>
                    <span className="block font-semibold text-gray-900">{c.template_name}</span>
                    <span className="block text-sm text-gray-600">
                      {c.issuer.name} · {formatDate(c.issued_at)}
                    </span>
                  </span>
                </label>
                <StatusBadge status={c.status} />
              </div>
              {on && (
                <fieldset className="mt-4 border-t border-gray-100 pt-3">
                  <legend className="text-sm font-medium text-gray-800">Details to show</legend>
                  <div className="mt-2 grid gap-2 sm:grid-cols-2">
                    {allowed.map((f) => (
                      <label key={f.key} className="flex items-start gap-2 text-sm">
                        <input
                          type="checkbox"
                          className="mt-0.5 h-4 w-4"
                          checked={chosen.includes(f.key)}
                          onChange={() => toggleField(c.id, f.key)}
                        />
                        <span>
                          <span className="font-medium">{f.label}:</span> {String(c.claims[f.key] ?? "")}
                        </span>
                      </label>
                    ))}
                  </div>
                  {c.claim_fields.some((f) => !f.shareable) && (
                    <p className="mt-2 text-xs text-gray-600">Some details are never shareable and are not listed.</p>
                  )}
                  <button
                    type="button"
                    className="mt-2 text-xs font-medium text-blue-700 underline"
                    onClick={() => setSelected((p) => ({ ...p, [c.id]: allowed.map((f) => f.key) }))}
                  >
                    Select all shareable details
                  </button>
                  {c.status === "expired" && (
                    <div className="mt-3">
                      <Alert kind="warning">This credential has expired. Employers will see it marked as expired.</Alert>
                    </div>
                  )}
                </fieldset>
              )}
            </Card>
          );
        })}

        <Card>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field id="label" label="Note for yourself (optional)" maxLength={120} placeholder="e.g. Application to Acme" value={label} onChange={(e) => setLabel(e.target.value)} />
            <Field
              id="expiry"
              label="Link expires on (optional)"
              type="date"
              min={dayOffset(1)}
              max={dayOffset(365)}
              value={expiry}
              onChange={(e) => setExpiry(e.target.value)}
              hint="Leave blank for 30 days. Maximum one year."
            />
          </div>
        </Card>

        {mutation.error && <Alert>{errorMessage(mutation.error)}</Alert>}
        <Button type="submit" disabled={count === 0 || mutation.isPending}>
          {mutation.isPending ? "Creating…" : `Create link for ${count} credential${count === 1 ? "" : "s"}`}
        </Button>
      </form>
    </>
  );
}
