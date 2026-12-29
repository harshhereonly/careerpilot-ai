import { Suspense } from "react";

import { ReviewView } from "./review-view";

export const metadata = { title: "Review Queue" };

export default function Page() {
  return (
    <Suspense>
      <ReviewView />
    </Suspense>
  );
}
