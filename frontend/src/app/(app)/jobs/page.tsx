import { OpportunityBrowser } from "@/components/opportunities/browser";

export const metadata = { title: "Jobs" };

export default function Page() {
  return <OpportunityBrowser kind="job" />;
}
