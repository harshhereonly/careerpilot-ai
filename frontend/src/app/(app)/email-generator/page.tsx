import { Suspense } from "react";

import { EmailGeneratorView } from "./email-generator-view";

export const metadata = { title: "Email Generator" };

export default function Page() {
  return (
    <Suspense>
      <EmailGeneratorView />
    </Suspense>
  );
}
