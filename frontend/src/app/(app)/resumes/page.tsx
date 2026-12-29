import type { Metadata } from "next";

import { ResumesView } from "./resumes-view";

export const metadata: Metadata = { title: "Resumes" };

export default function Page() {
  return <ResumesView />;
}
