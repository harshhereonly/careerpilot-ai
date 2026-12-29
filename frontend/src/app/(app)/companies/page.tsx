import type { Metadata } from "next";

import { ModulePage } from "@/components/layout/module-page";
import { navItem } from "@/lib/navigation";

export const metadata: Metadata = { title: "Companies" };

const item = navItem("/companies");

export default function Page() {
  return <ModulePage item={item} />;
}
