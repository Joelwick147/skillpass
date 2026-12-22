import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { fetchShares, revokeShare } from "../../api/wallet";
import { Alert, Button, Card, Empty, Loading, PageTitle, StatusBadge } from "../../components/ui";
import { errorMessage, formatDate } from "../../lib/format";

export default function SharesPage() {
  const queryClient = useQueryClient();
  const { data, isLoading, error } = useQuery({ queryKey: ["shares"], queryFn: fetchShares });
  const revoke = useMutation({
    mutationFn: revokeShare,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["shares"] }),
  });

  if (isLoading) return <Loading />;
  if (error) return <Alert>{errorMessage(error)}</Alert>;
  const shares = data ?? [];

  return (
    <>
      <PageTitle
        title="My share links"
        subtitle="Turn a link off and it stops working straight away."
        action={
          <Link
            to="/wallet/share"
            className="inline-flex min-h-10 items-center rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800"
          >
            New link
          </Link>
        }
      />
      {revoke.error && <Alert>{errorMessage(revoke.error)}</Alert>}
      {shares.length === 0 ? (
        <Empty title="No links yet">Create one from your wallet to send to an employer.</Empty>
      ) : (
        <div className="space-y-4">
          {shares.map((s) => (
            <Card key={s.id}>
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <h2 className="font-semibold text-gray-900">{s.label ?? "Share link"}</h2>
                  <p className="text-sm text-gray-600">
                    Created {formatDate(s.created_at)} · expires {formatDate(s.expires_at)} · opened {s.view_count}{" "}
                    {s.view_count === 1 ? "time" : "times"}
                  </p>
                </div>
                <StatusBadge status={s.status} />
              </div>
              <ul className="mt-3 space-y-1 text-sm text-gray-700">
                {s.credentials.map((c) => (
                  <li key={c.credential_id}>
                    <strong>{c.template_name}</strong>
                    {c.shared_fields.length > 0 ? `: ${c.shared_fields.join(", ")}` : ": no details shown"}
                  </li>
                ))}
              </ul>
              {s.status === "active" && (
                <div className="mt-4">
                  <Button
                    variant="danger"
                    disabled={revoke.isPending}
                    onClick={() => {
                      if (window.confirm("Turn off this link? Anyone who has it will see that it is no longer valid.")) {
                        revoke.mutate(s.id);
                      }
                    }}
                  >
                    Turn off link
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
