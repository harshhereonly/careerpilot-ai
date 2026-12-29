import type { Metadata } from "next";

import { ModulePage } from "@/components/layout/module-page";
import { navItem } from "@/lib/navigation";

export const metadata: Metadata = { title: "Contacts" };

const item = navItem("/contacts");

export default function Page() {
  return <ModulePage item={item} />;
}
