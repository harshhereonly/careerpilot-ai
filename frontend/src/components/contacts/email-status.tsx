import { Badge } from "@/components/ui/badge";
import { EMAIL_STATUS_LABELS } from "@/lib/api/contacts";

export function EmailStatusBadge({ status }: { status: string }) {
  const variant =
    status === "verified"
      ? "default"
      : status === "invalid"
        ? "destructive"
        : status === "likely_valid"
          ? "secondary"
          : "outline";
  return <Badge variant={variant}>{EMAIL_STATUS_LABELS[status] ?? status}</Badge>;
}
