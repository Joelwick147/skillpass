import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { fetchIssued, newClaimLink, revokeCredential } from "../../api/issuer";
import type { IssuedCredential } from "../../api/types";
import { Alert, Button, Card, CopyButton, Empty, Loading, PageTitle, StatusBadge } from "../../components/ui";
import { errorMessage, formatDate } from "../../lib/format";

export default function IssuedPage() {
  const queryClient = useQueryClient();
  const { data, isLoading, error } = useQuery({ queryKey: ["issued"], queryFn: fetchIssued });
  const [fresh, setFresh] = useState<IssuedCredential | null>(null);
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["issued"] });

  const revoke = useMutation({ mutationFn: (v: { id: string; reason: string }) => revokeCredential(v.id, v.reason), onSuccess: refresh });
  const relink = useMutation({
    mutationFn: newClaimLink,
    onSuccess: (r) => {
      setFresh(r);
      refresh();
    },
  });

  if (isLoading) return <Loading />;
  if (error) return <Alert>{errorMessage(error)}</Alert>;
  const rows = data ?? [];

  return (
    <>
      <PageTitle
        title="Issued credentials"
        action={
          <Link to="/issuer/issue" className="inline-flex min-h-10 items-center rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800">
            Issue a credential
          </Link>
        }
      />
      {(revoke.error || relink.error) && <Alert>{errorMessage(revoke.error ?? relink.error)}</Alert>}
      {fresh?.claim_link && (
        <div className="mb-4 space-y-2">
          <Alert kind="success">
            New link for {fresh.student_email}. The old link no longer works. It is shown only now.
          </Alert>
          <p className="break-all rounded-lg bg-white p-3 text-sm shadow-sm">{fresh.claim_link}</p>
          <CopyButton text={fresh.claim_link} />
        </div>
      )}
      {rows.length === 0 ? (
        <Empty title="Nothing issued yet" />
      ) : (
        <div className="space-y-3">
          {rows.map((c) => (
            <Card key={c.id}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="font-semibold">{c.template_name}</h2>
                  <p className="text-sm text-gray-600">
                    {c.student_email} · issued {formatDate(c.issued_at)}
                  </p>
                  {c.status === "declined" && <p className="text-sm text-gray-600">Declined {formatDate(c.declined_at)}</p>}
                  {c.status === "revoked" && (
                    <p className="text-sm text-gray-600">
                      Revoked {formatDate(c.revoked_at)}: {c.revocation_reason}
                    </p>
                  )}
                </div>
                <StatusBadge status={c.status} />
              </div>
              {(c.status === "pending" || c.status === "accepted") && (
                <div className="mt-3 flex flex-wrap gap-2">
                  {c.status === "pending" && (
                    <Button variant="secondary" disabled={relink.isPending} onClick={() => relink.mutate(c.id)}>
                      New claim link
                    </Button>
                  )}
                  <Button
                    variant="danger"
                    disabled={revoke.isPending}
                    onClick={() => {
                      const reason = window.prompt("Why is this credential being revoked? (shown to the holder)");
                      if (reason && reason.trim().length >= 3) revoke.mutate({ id: c.id, reason: reason.trim() });
                    }}
                  >
                    Revoke
                  </Button>
                </div>
              )}
            </Card>
          ))}
        </div>
      )}
    </>
  );
}
