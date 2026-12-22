import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router-dom";
import { previewClaim } from "../../api/wallet";
import { Alert, Card, Loading, PageTitle } from "../../components/ui";
import { OfferCard } from "./WalletPage";

/** Opened from the claim link the issuer sends. Only the student whose email matches can see it. */
export default function ClaimPage() {
  const { token = "" } = useParams();
  const navigate = useNavigate();
  const { data, isLoading, isError } = useQuery({
    queryKey: ["claim", token],
    queryFn: () => previewClaim(token),
    retry: false,
  });

  if (isLoading) return <Loading />;
  if (isError || !data) {
    return (
      <>
        <PageTitle title="Credential offer" />
        <Alert>
          This link is not valid for your account. It may have expired or been used already, or it was sent to a
          different email address. Sign in with the email the issuer used, or ask them for a new link.
        </Alert>
        <p className="mt-4 text-sm">
          <Link className="text-blue-700 underline" to="/wallet">
            Go to my wallet
          </Link>
        </p>
      </>
    );
  }
  return (
    <>
      <PageTitle title="You have a new credential" subtitle="Review it, then accept or decline." />
      <div className="max-w-xl">
        <OfferCard offer={data} onDone={() => navigate("/wallet", { replace: true })} />
        <Card className="mt-4 text-sm text-gray-700">
          After you accept, find it in your <Link className="text-blue-700 underline" to="/wallet">wallet</Link>.
        </Card>
      </div>
    </>
  );
}
