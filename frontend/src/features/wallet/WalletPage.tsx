import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { acceptCredential, declineCredential, fetchIncoming, fetchWallet } from "../../api/wallet";
import type { IncomingCredential, WalletCredential } from "../../api/types";
import { ClaimTable, IssuerLine, StatusWarning } from "../../components/credential/CredentialParts";
import { Alert, Button, Card, Empty, Loading, PageTitle, StatusBadge } from "../../components/ui";
import { errorMessage, formatDate } from "../../lib/format";

export function OfferCard({ offer, onDone }: { offer: IncomingCredential; onDone?: () => void }) {
  const queryClient = useQueryClient();
  const done = () => {
    queryClient.invalidateQueries({ queryKey: ["wallet"] });
    queryClient.invalidateQueries({ queryKey: ["incoming"] });
    onDone?.();
  };
  const accept = useMutation({ mutationFn: () => acceptCredential(offer.id), onSuccess: done });
  const decline = useMutation({ mutationFn: () => declineCredential(offer.id), onSuccess: done });
  const error = accept.error ?? decline.error;

  return (
    <Card className="border-amber-300">
      <h3 className="font-semibold text-gray-900">{offer.template_name}</h3>
      <IssuerLine issuer={offer.issuer} />
      <ClaimTable claims={offer.claims} fields={offer.claim_fields} />
      {offer.evidence_url && (
        <p className="mt-2 text-sm">
          <a className="text-blue-700 underline" href={offer.evidence_url} target="_blank" rel="noreferrer noopener">
            View evidence
          </a>
        </p>
      )}
      {error && <div className="mt-3"><Alert>{errorMessage(error)}</Alert></div>}
      <div className="mt-4 flex gap-2">
        <Button onClick={() => accept.mutate()} disabled={accept.isPending || decline.isPending}>
          Accept
        </Button>
        <Button variant="secondary" onClick={() => decline.mutate()} disabled={accept.isPending || decline.isPending}>
          Decline
        </Button>
      </div>
    </Card>
  );
}

function CredentialCard({ c }: { c: WalletCredential }) {
  const preview = c.claim_fields.slice(0, 3);
  return (
    <article className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm">
      <div className="flex items-start justify-between gap-3">
        <div>
          <h3 className="font-semibold text-gray-900">{c.template_name}</h3>
          <p className="text-sm text-gray-600">
            {c.issuer.name} · {formatDate(c.issued_at)}
          </p>
        </div>
        <StatusBadge status={c.status} />
      </div>
      {c.status !== "valid" && (
        <div className="mt-3">
          <StatusWarning status={c.status} reason={c.revocation_reason} />
        </div>
      )}
      <ClaimTable claims={c.claims} fields={preview} />
      <div className="mt-4 flex flex-wrap gap-3 text-sm font-medium">
        <Link className="text-blue-700 underline" to={`/wallet/credentials/${c.id}`}>
          View details
        </Link>
        {c.status !== "revoked" && c.status !== "invalid" && (
          <Link className="text-blue-700 underline" to={`/wallet/share?credential=${c.id}`}>
            Share
          </Link>
        )}
      </div>
    </article>
  );
}

export default function WalletPage() {
  const wallet = useQuery({ queryKey: ["wallet"], queryFn: fetchWallet });
  const incoming = useQuery({ queryKey: ["incoming"], queryFn: fetchIncoming });

  if (wallet.isLoading || incoming.isLoading) return <Loading />;
  if (wallet.isError) return <Alert>{errorMessage(wallet.error)}</Alert>;

  const items = wallet.data ?? [];
  const offers = incoming.data ?? [];
  const valid = items.filter((c) => c.status === "valid").length;

  return (
    <>
      <PageTitle
        title="My wallet"
        subtitle={`${valid} valid of ${items.length} credential${items.length === 1 ? "" : "s"}`}
        action={
          <Link
            to="/wallet/share"
            className="inline-flex min-h-10 items-center rounded-lg bg-blue-700 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-800"
          >
            Share credentials
          </Link>
        }
      />

      {offers.length > 0 && (
        <section aria-labelledby="offers" className="mb-8">
          <h2 id="offers" className="mb-3 text-lg font-semibold">
            Waiting for you ({offers.length})
          </h2>
          <div className="grid gap-4 md:grid-cols-2">
            {offers.map((o) => (
              <OfferCard key={o.id} offer={o} />
            ))}
          </div>
        </section>
      )}

      <section aria-labelledby="creds">
        <h2 id="creds" className="mb-3 text-lg font-semibold">
          Credentials
        </h2>
        {items.length === 0 ? (
          <Empty title="No credentials yet">
            When an issuer sends you one, accept it here. Use the same email address the issuer has on file.
          </Empty>
        ) : (
          <div className="grid gap-4 md:grid-cols-2">
            {items.map((c) => (
              <CredentialCard key={c.id} c={c} />
            ))}
          </div>
        )}
      </section>
    </>
  );
}
