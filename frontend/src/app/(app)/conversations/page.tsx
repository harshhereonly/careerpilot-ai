import type { Metadata } from "next";
import { Suspense } from "react";

import { ConversationsView } from "./conversations-view";

export const metadata: Metadata = { title: "Email Conversations" };

export default function Page() {
  return (
    <Suspense>
      <ConversationsView />
    </Suspense>
  );
}
