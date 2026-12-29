import { Badge } from "@/components/ui/badge";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

/** Match score with the honest caveat one hover away. */
export function MatchBadge({ score }: { score: number | null | undefined }) {
  if (score === null || score === undefined)
    return <Badge variant="outline">Not matched yet</Badge>;
  const variant = score >= 70 ? "default" : score >= 45 ? "secondary" : "outline";
  return (
    <Tooltip>
      <TooltipTrigger render={<Badge variant={variant} />}>
        {Math.round(score)}% match
      </TooltipTrigger>
      <TooltipContent className="max-w-xs">
        How well your profile fits the listing&apos;s text. Not a prediction of being shortlisted or
        hired.
      </TooltipContent>
    </Tooltip>
  );
}
