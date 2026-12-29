import { ModulePage } from "@/components/layout/module-page";
import { navItem } from "@/lib/navigation";

const item = navItem("/email-generator");

export const metadata = { title: item.title };

export default function Page() {
  return <ModulePage item={item} />;
}
