import { Badge } from "@/components/ui/badge";
import type { Quality } from "@/lib/api/writing";

export function QualityPanel({
  quality,
  facts,
  explanation,
}: {
  quality: Quality;
  facts?: { id: string; text: string }[];
  explanation?: string | null;
}) {
  return (
    <section className="grid gap-2 rounded-lg border p-3 text-sm">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-medium">Quality check</h3>
        {quality.score !== null ? (
          <Badge
            variant={
              quality.score >= 80 ? "default" : quality.score >= 50 ? "secondary" : "destructive"
            }
          >
            {quality.score} / 100
          </Badge>
        ) : null}
      </div>
      {quality.issues.length === 0 ? (
        <p className="text-muted-foreground">No problems found.</p>
      ) : null}
      <ul className="grid gap-1">
        {quality.issues.map((i) => (
          <li
            key={`${i.code}-${i.message}`}
            className={i.severity === "error" ? "text-destructive" : "text-muted-foreground"}
          >
            {i.severity === "error" ? "Must fix: " : "Consider: "}
            {i.message}
          </li>
        ))}
      </ul>
      {explanation ? (
        <p className="text-muted-foreground">Why it is personalised: {explanation}</p>
      ) : null}
      {facts && facts.length ? (
        <div>
          <p className="font-medium">Based on these facts of yours</p>
          <ul className="list-disc pl-5 text-muted-foreground">
            {facts.map((f) => (
              <li key={f.id}>{f.text}</li>
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}
