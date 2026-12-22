import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { approveIssuer, fetchAdminIssuers, fetchMetrics, rejectIssuer, suspendIssuer } from "../../api/admin";
import type { AdminIssuer } from "../../api/types";
import { Alert, Button, Card, Loading, PageTitle, StatusBadge } from "../../components/ui";
import { errorMessage, formatDate } from "../../lib/format";

function Metrics() {
  const { data, isLoading, error } = useQuery({ queryKey: ["metrics"], queryFn: fetchMetrics });
  if (isLoading) return <Loading />;
  if (error || !data) return <Alert>{errorMessage(error)}</Alert>;
  const cards: [string, number][] = [
    ["Approved issuers", data.issuers_approved],
    ["Pending issuers", data.issuers_pending],
    ["Credentials issued", data.credentials_issued],
    ["Accepted, last 30 days", data.credentials_accepted_last_30_days],
    ["Verifications, last 30 days", data.verifications_last_30_days],
    ["Revoked credentials", data.credentials_revoked],
  ];
  return (
    <section aria-label="Platform metrics" className="mb-8 grid grid-cols-2 gap-3 md:grid-cols-3">
      {cards.map(([label, value]) => (
        <Card key={label}>
          <p className="text-xs uppercase tracking-wide text-gray-600">{label}</p>
          <p className="mt-1 text-3xl font-bold">{value}</p>
        </Card>
      ))}
    </section>
  );
}

function IssuerRow({ issuer }: { issuer: AdminIssuer }) {
  const queryClient = useQueryClient();
  const [verified, setVerified] = useState(false);
  const done = () => {
    queryClient.invalidateQueries({ queryKey: ["admin-issuers"] });
    queryClient.invalidateQueries({ queryKey: ["metrics"] });
  };
  const approve = useMutation({ mutationFn: () => approveIssuer(issuer.id, verified || issuer.domain_verified), onSuccess: done });
  const reject = useMutation({ mutationFn: (reason: string) => rejectIssuer(issuer.id, reason), onSuccess: done });
  const suspend = useMutation({ mutationFn: (reason: string) => suspendIssuer(issuer.id, reason), onSuccess: done });
  const busy = approve.isPending || reject.isPending || suspend.isPending;
  const error = approve.error ?? reject.error ?? suspend.error;
  const ask = (q: string) => {
    const reason = window.prompt(q);
    return reason && reason.trim().length >= 3 ? reason.trim() : null;
  };

  return (
    <Card>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="font-semibold">{issuer.name}</h3>
          <p className="text-sm text-gray-600">
            {issuer.domain} · {issuer.owner_email} · applied {formatDate(issuer.created_at)}
          </p>
          <p className="text-sm text-gray-600">Domain {issuer.domain_verified ? "verified ✔" : "not verified"}</p>
        </div>
        <StatusBadge status={issuer.status} />
      </div>

      {issuer.status === "pending" && issuer.dns_record_value && (
        <p className="mt-2 break-all text-xs text-gray-600">
          Expected DNS TXT: <span className="font-mono">{issuer.dns_record_name}</span> = <span className="font-mono">{issuer.dns_record_value}</span>
        </p>
      )}
      {error && <div className="mt-3"><Alert>{errorMessage(error)}</Alert></div>}

      <div className="mt-3 flex flex-wrap items-center gap-3">
        {issuer.status === "pending" && (
          <>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={verified} onChange={(e) => setVerified(e.target.checked)} />I have verified this domain
            </label>
            <Button disabled={busy} onClick={() => approve.mutate()}>Approve</Button>
            <Button variant="secondary" disabled={busy} onClick={() => { const r = ask("Reason for rejecting?"); if (r) reject.mutate(r); }}>
              Reject
            </Button>
          </>
        )}
        {issuer.status === "approved" && (
          <Button variant="danger" disabled={busy} onClick={() => { const r = ask("Reason for suspending? Their credentials will show as revoked."); if (r) suspend.mutate(r); }}>
            Suspend
          </Button>
        )}
        {issuer.status === "suspended" && (
          <Button disabled={busy} onClick={() => approve.mutate()}>Reinstate</Button>
        )}
      </div>
    </Card>
  );
}

export default function AdminPage() {
  const { data, isLoading, error } = useQuery({ queryKey: ["admin-issuers"], queryFn: fetchAdminIssuers });
  const pendingFirst = [...(data ?? [])].sort((a, b) => Number(b.status === "pending") - Number(a.status === "pending"));
  return (
    <>
      <PageTitle title="Administration" />
      <Metrics />
      <h2 className="mb-3 text-lg font-semibold">Issuers</h2>
      {isLoading && <Loading />}
      {error && <Alert>{errorMessage(error)}</Alert>}
      <div className="space-y-3">
        {pendingFirst.map((i) => (
          <IssuerRow key={i.id} issuer={i} />
        ))}
      </div>
    </>
  );
}
