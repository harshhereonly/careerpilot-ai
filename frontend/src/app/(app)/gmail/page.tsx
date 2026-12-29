import { Suspense } from "react";

import { GmailView } from "./gmail-view";

export const metadata = { title: "Gmail" };

export default function Page() {
  return (
    <Suspense>
      <GmailView />
    </Suspense>
  );
}
