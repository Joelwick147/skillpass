import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { applyAsIssuer, myIssuer } from "../../api/issuer";
import { ApiError } from "../../api/client";
import { Alert, Button, Card, Field, Loading, PageTitle, StatusBadge } from "../../components/ui";
import { errorMessage } from "../../lib/format";

function ApplyForm() {
  const queryClient = useQueryClient();
  const [name, setName] = useState("");
  const [domain, setDomain] = useState("");
  const apply = useMutation({
    mutationFn: () => applyAsIssuer({ name, domain }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["issuer"] }),
  });
  function submit(e: FormEvent) {
    e.preventDefault();
    apply.mutate();
  }
  return (
    <>
      <PageTitle title="Apply to become an issuer" subtitle="An administrator reviews every application before you can issue credentials." />
      <Card className="max-w-lg">
        <form onSubmit={submit} className="space-y-4">
          {apply.error && <Alert>{errorMessage(apply.error)}</Alert>}
          <Field id="org" label="Organisation name" required minLength={2} value={name} onChange={(e) => setName(e.target.value)} />
          <Field id="domain" label="Organisation domain" required placeholder="unilag.edu.ng" hint="Your official website domain. You will be asked to prove you control it." value={domain} onChange={(e) => setDomain(e.target.value)} />
          <Button type="submit" disabled={apply.isPending}>
            {apply.isPending ? "Sending…" : "Submit application"}
          </Button>
        </form>
      </Card>
    </>
  );
}

export default function IssuerHome() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["issuer"],
    queryFn: myIssuer,
    retry: false,
  });

  if (isLoading) return <Loading />;
  if (error instanceof ApiError && error.status === 404) return <ApplyForm />;
  if (error || !data) return <Alert>{errorMessage(error)}</Alert>;

  return (
    <>
      <PageTitle title={data.name} subtitle={data.domain} action={<StatusBadge status={data.status} />} />

      {data.status === "pending" && (
        <div className="space-y-4">
          <Alert kind="info">Your application is waiting for administrator review.</Alert>
          <Card>
            <h2 className="font-semibold">Prove you control {data.domain}</h2>
            <p className="mt-1 text-sm text-gray-700">
              Add this DNS TXT record so the administrator can confirm your domain. A verified domain earns the
              "domain verified" badge that employers see.
            </p>
            <dl className="mt-3 space-y-2 text-sm">
              <div>
                <dt className="font-medium">Name</dt>
                <dd className="break-all rounded bg-gray-50 p-2 font-mono">{data.dns_record_name}</dd>
              </div>
              <div>
                <dt className="font-medium">Value</dt>
                <dd className="break-all rounded bg-gray-50 p-2 font-mono">{data.dns_record_value}</dd>
              </div>
            </dl>
          </Card>
        </div>
      )}

      {data.status === "rejected" && <Alert>Your application was not approved. Contact the SkillPass administrator.</Alert>}
      {data.status === "suspended" && (
        <Alert>Your issuer account is suspended. Credentials you issued show as revoked until it is reinstated.</Alert>
      )}

      {data.status === "approved" && (
        <div className="space-y-4">
          <Card>
            <h2 className="font-semibold">Your identity on SkillPass</h2>
            <dl className="mt-3 space-y-2 text-sm">
              <div>
                <dt className="font-medium">Domain</dt>
                <dd>{data.domain_verified ? "✔ Verified" : "Not yet verified"}</dd>
              </div>
              <div>
                <dt className="font-medium">Issuer ID</dt>
                <dd className="break-all font-mono">{data.did}</dd>
              </div>
            </dl>
          </Card>
          <div className="grid gap-3 sm:grid-cols-3">
            {[
              ["/issuer/issue", "Issue a credential"],
              ["/issuer/templates", "Manage templates"],
              ["/issuer/credentials", "Issued credentials"],
            ].map(([to, label]) => (
              <Link key={to} to={to} className="rounded-xl border border-gray-200 bg-white p-4 text-center text-sm font-semibold text-blue-800 hover:bg-blue-50">
                {label}
              </Link>
            ))}
          </div>
        </div>
      )}
    </>
  );
}
