# CareerPilot Capture (Chrome extension)

A Manifest V3 extension (WXT + React + TypeScript) for saving a contact to CareerPilot by
typing it in. It is **manual capture only**:

- Permissions: `storage` only. No `tabs`, `activeTab`, `scripting`, content scripts, or host access
  to LinkedIn or any other site. It cannot read, change or navigate the pages you visit, and it never
  collects in bulk.
- Host access is limited to the CareerPilot API and Supabase Auth (to refresh your session).

## Connect

Click **Connect** in the popup. It opens CareerPilot Settings, where **Connect extension** hands your
session to the extension (only the CareerPilot site is allowed to, via `externally_connectable`).
Set `NEXT_PUBLIC_EXTENSION_ID` on the web app to the extension's ID so the button can find it.

## Build

```
npm install
npm run build      # output in .output/chrome-mv3, load it unpacked in chrome://extensions
npm test
```

Copy `.env.example` to `.env` to point at another API. Only public values go there.
