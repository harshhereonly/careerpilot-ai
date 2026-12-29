import {
  BarChart3Icon,
  BookmarkIcon,
  BriefcaseIcon,
  Building2Icon,
  ClipboardCheckIcon,
  ClipboardListIcon,
  FileSignatureIcon,
  FileTextIcon,
  GraduationCapIcon,
  LayoutDashboardIcon,
  MailIcon,
  MailSearchIcon,
  MessagesSquareIcon,
  SettingsIcon,
  SparklesIcon,
  UserRoundIcon,
  UsersIcon,
  type LucideIcon,
} from "lucide-react";

export type NavItem = {
  title: string;
  href: string;
  icon: LucideIcon;
  description: string;
};

export type NavGroup = { label: string; items: NavItem[] };

export const NAV_GROUPS: NavGroup[] = [
  {
    label: "Overview",
    items: [
      {
        title: "Dashboard",
        href: "/dashboard",
        icon: LayoutDashboardIcon,
        description: "Your opportunities, applications and outreach at a glance.",
      },
      {
        title: "Career profile",
        href: "/profile",
        icon: UserRoundIcon,
        description: "Your education, skills and what you are looking for.",
      },
    ],
  },
  {
    label: "Opportunities",
    items: [
      {
        title: "Internships",
        href: "/internships",
        icon: GraduationCapIcon,
        description: "Internships discovered for you and ranked against your resume.",
      },
      {
        title: "Jobs",
        href: "/jobs",
        icon: BriefcaseIcon,
        description: "Jobs discovered for you and ranked against your resume.",
      },
      {
        title: "Saved",
        href: "/saved",
        icon: BookmarkIcon,
        description: "Opportunities you saved or marked as interesting.",
      },
      {
        title: "Applications",
        href: "/applications",
        icon: ClipboardListIcon,
        description: "Every application, its status and its history.",
      },
      {
        title: "Resumes",
        href: "/resumes",
        icon: FileTextIcon,
        description: "Your resumes, their versions and what was extracted from them.",
      },
    ],
  },
  {
    label: "Outreach",
    items: [
      {
        title: "Contacts",
        href: "/contacts",
        icon: UsersIcon,
        description: "Recruiters and hiring managers you add yourself or import from CSV.",
      },
      {
        title: "Companies",
        href: "/companies",
        icon: Building2Icon,
        description: "Companies you are targeting and what is known about them, with sources.",
      },
      {
        title: "Email discovery",
        href: "/email-discovery",
        icon: MailSearchIcon,
        description: "Find and verify professional email addresses through a provider.",
      },
      {
        title: "Email generator",
        href: "/email-generator",
        icon: SparklesIcon,
        description: "Personalized drafts grounded in your verified resume facts.",
      },
      {
        title: "Cover letters",
        href: "/cover-letters",
        icon: FileSignatureIcon,
        description: "Opportunity-specific cover letters, editable and exportable as PDF.",
      },
      {
        title: "Review queue",
        href: "/review",
        icon: ClipboardCheckIcon,
        description: "Drafts waiting for your approval. Nothing is sent without it.",
      },
      {
        title: "Gmail",
        href: "/gmail",
        icon: MailIcon,
        description: "Your Gmail connection, sent emails, replies and follow-ups.",
      },
      {
        title: "Conversations",
        href: "/conversations",
        icon: MessagesSquareIcon,
        description: "Threads with your contacts and how they replied.",
      },
    ],
  },
  {
    label: "Insights",
    items: [
      {
        title: "Analytics",
        href: "/analytics",
        icon: BarChart3Icon,
        description: "How your search and outreach are going, from your own records.",
      },
      {
        title: "Settings",
        href: "/settings",
        icon: SettingsIcon,
        description: "Your account, appearance, sending limits and data.",
      },
    ],
  },
];

export const NAV_ITEMS: NavItem[] = NAV_GROUPS.flatMap((group) => group.items);

export function navItemFor(pathname: string): NavItem | undefined {
  return NAV_ITEMS.find((item) => pathname === item.href || pathname.startsWith(`${item.href}/`));
}

export function navItem(href: string): NavItem {
  const item = NAV_ITEMS.find((entry) => entry.href === href);
  if (!item) throw new Error(`No navigation entry for ${href}`);
  return item;
}
