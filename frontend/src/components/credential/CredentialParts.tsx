import type { FieldInfo, IssuerBrief, VerifyStatus } from "../../api/types";
import { formatValue } from "../../lib/format";
import { Alert } from "../ui";

export function IssuerLine({ issuer }: { issuer: IssuerBrief }) {
  return (
    <p className="text-sm text-gray-700">
      Issued by <strong>{issuer.name}</strong> ({issuer.domain}){" "}
      <span className={issuer.verified ? "text-green-800" : "text-amber-800"}>
        · {issuer.verified ? "domain verified" : "domain not verified"}
      </span>
    </p>
  );
}

export function ClaimTable({
  claims,
  fields,
  showShareable = false,
}: {
  claims: Record<string, unknown>;
  fields: FieldInfo[];
  showShareable?: boolean;
}) {
  return (
    <table className="mt-3 w-full text-sm">
      <tbody>
        {fields.map((f) => (
          <tr key={f.key} className="border-t border-gray-100 align-top">
            <th scope="row" className="w-2/5 py-1.5 pr-2 text-left font-medium text-gray-600">
              {f.label}
            </th>
            <td className="break-words py-1.5">
              {formatValue(claims[f.key])}
              {showShareable && !f.shareable && (
                <span className="ml-2 rounded bg-gray-100 px-1.5 py-0.5 text-xs text-gray-700">never shared</span>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function StatusWarning({ status, reason }: { status: VerifyStatus; reason?: string | null }) {
  if (status === "valid") return null;
  const text: Record<Exclude<VerifyStatus, "valid">, string> = {
    revoked: `The issuer has revoked this credential${reason ? `: ${reason}` : ""}. Employers will see it as revoked.`,
    expired: "This credential has expired. Employers will see it as expired.",
    invalid: "This credential failed its signature check. Employers will not see its details.",
  };
  return <Alert kind={status === "expired" ? "warning" : "error"}>{text[status]}</Alert>;
}
