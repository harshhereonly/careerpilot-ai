import { defineConfig } from "wxt";

// Build-time settings (see .env.example): public values only. The publishable Supabase key is
// public by design; no secret key or API key is ever bundled into the extension.
const apiUrl = process.env.WXT_API_URL ?? "https://careerpilot-api-z9q7.onrender.com";
const appUrl = process.env.WXT_APP_URL ?? "https://careerpilot-ai-six-hazel.vercel.app";
const supabaseUrl = process.env.WXT_SUPABASE_URL ?? "https://vgbadezmkxkboxpsoiid.supabase.co";

const origin = (url: string) => `${new URL(url).origin}/*`;

export default defineConfig({
  modules: ["@wxt-dev/module-react"],
  manifest: {
    name: "CareerPilot Capture",
    description: "Type in a contact you found and save it to your CareerPilot contacts. It does not read or change any web page.",
    // Only storage. No tabs, activeTab, scripting or content scripts, and no host access to
    // LinkedIn or any other site: the extension cannot see the pages you visit.
    permissions: ["storage"],
    host_permissions: [origin(apiUrl), origin(supabaseUrl)],
    // Lets the CareerPilot web app hand over your session when you click "Connect".
    externally_connectable: { matches: [origin(appUrl), "http://localhost:3000/*"] },
    action: { default_title: "Save a contact to CareerPilot" },
  },
});
