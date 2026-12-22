import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";
import { fetchWalletItem } from "../../api/wallet";
import { ClaimTable, IssuerLine, StatusWarning } from "../../components/credential/CredentialParts";
import { Alert, Card, Loading, PageTitle, StatusBadge } from "../../components/ui";
import { errorMessage, formatDate } from "../../lib/format";

export default function CredentialDetailPage() {
  const { id = "" } = useParams();
  const { data, isLoading, error } = useQuery({
    queryKey: ["wallet", id],
    queryFn: () => fetchWalletItem(id),
  });

  if (isLoading) return <Loading />;
  if (error || !data) return <Alert>{errorMessage(error)}</Alert>;

  return (
    <>
      <p className="mb-3 text-sm">
        <Link className="text-blue-700 underline" to="/wallet">
          ← Back to wallet
        </Link>
      </p>
      <PageTitle title={data.template_name} action={<StatusBadge status={data.status} />} />
      <Card>
        <IssuerLine issuer={data.issuer} />
        <p className="mt-1 text-sm text-gray-600">
          Issued {formatDate(data.issued_at)} · Valid until {data.valid_until ? formatDate(data.valid_until) : "no expiry"}
        </p>
        {data.status !== "valid" && (
          <div className="mt-3">
            <StatusWarning status={data.status} reason={data.revocation_reason} />
          </div>
        )}
        <ClaimTable claims={data.claims} fields={data.claim_fields} showShareable />
        {data.evidence_url && (
          <p className="mt-4 text-sm">
            <a className="text-blue-700 underline" href={data.evidence_url} target="_blank" rel="noreferrer noopener">
              View evidence
            </a>
          </p>
        )}
        {data.status !== "revoked" && data.status !== "invalid" && (
          <p className="mt-5">
            <Link
              to={`/wallet/share?credential=${data.id}`}
              className="inline-flex min-h-10 items-center rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800"
            >
              Share this credential
            </Link>
          </p>
        )}
      </Card>
    </>
  );
}
