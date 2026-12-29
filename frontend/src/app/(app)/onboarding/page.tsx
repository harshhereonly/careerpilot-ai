import type { Metadata } from "next";

import { OnboardingWizard } from "./wizard";

export const metadata: Metadata = { title: "Get set up" };

export default function Page() {
  return <OnboardingWizard />;
}
