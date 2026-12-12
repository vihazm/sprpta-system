// Roles, landing pages and side navigation (UI Flow Document, sections 1.2 and 1.3).
// Safe to import from server and client code. The backend remains the real
// authority on who may do what; this only shapes the interface.

import type { NavIcon } from "@/components/portal/nav-icons";

export type Role = "l1" | "l2" | "l3" | "admin" | "implementing_staff" | "cp";

export const ROLE_LABEL: Record<Role, string> = {
  l1: "Level 1 Office Staff",
  l2: "Level 2 Area Officer",
  l3: "Level 3 Chairman",
  admin: "System Administrator",
  implementing_staff: "Implementing Staff",
  cp: "Complainant",
};

// Where each role lands after login. The backend returns the same path.
export const LANDING_PATH: Record<Role, string> = {
  l1: "/l1/dashboard",
  l2: "/l2/dashboard",
  l3: "/l3/dashboard",
  admin: "/admin/dashboard",
  implementing_staff: "/is/cases",
  cp: "/cp/dashboard",
};

// First URL segment of each role's area, used for route guards.
const ROLE_PREFIX: Record<Role, string> = {
  l1: "/l1",
  l2: "/l2",
  l3: "/l3",
  admin: "/admin",
  implementing_staff: "/is",
  cp: "/cp",
};

export function isRole(value: unknown): value is Role {
  return typeof value === "string" && value in LANDING_PATH;
}

/** Which role's area a path belongs to, or null for public paths. */
export function roleForPath(pathname: string): Role | null {
  for (const role of Object.keys(ROLE_PREFIX) as Role[]) {
    const prefix = ROLE_PREFIX[role];
    if (pathname === prefix || pathname.startsWith(`${prefix}/`)) return role;
  }
  return null;
}

/**
 * Accept a ?next= target only if it is a path inside the signed-in role's own
 * area. Anything else (other sites, other roles, odd characters) is ignored,
 * so it cannot be used as an open redirect.
 */
export function safeNextPath(next: string | null | undefined, role: Role): string | null {
  if (!next || !next.startsWith("/") || next.startsWith("//") || next.includes("\\")) return null;
  return roleForPath(next.split("?")[0]) === role ? next : null;
}

// `icon` is drawn by the Glide side panel (the paths are in nav-icons.ts). `group` puts a heading above the first item
// of a group (used by the Level 1 menu).
export type NavItem = { label: string; href?: string; icon: NavIcon; group?: string };

// An item gets an href once its screen exists; until then it shows as "Soon".
export const NAV_ITEMS: Record<Role, NavItem[]> = {
  cp: [
    { label: "Dashboard", href: "/cp/dashboard", icon: "dashboard" },
    { label: "New complaint", href: "/cp/new-complaint", icon: "newDocument" },
    { label: "New suggestion", href: "/cp/new-suggestion", icon: "bulb" },
    { label: "My activity", href: "/cp/activity", icon: "list" },
  ],
  implementing_staff: [{ label: "Case search", href: "/is/cases", icon: "search" }],
  l1: [
    { label: "Dashboard", href: "/l1/dashboard", icon: "dashboard", group: "Complaint management" },
    { label: "New Complaint", href: "/l1/new-complaint", icon: "newDocument", group: "Complaint management" },
    { label: "My Complaints", href: "/l1/complaints", icon: "complaints", group: "Complaint management" },
    { label: "Draft Complaints", href: "/l1/drafts", icon: "list", group: "Complaint management" },
    { label: "Incomplete Cases", href: "/l1/incomplete", icon: "flag", group: "Complaint management" },
    { label: "Portal Submissions", href: "/l1/portal-submissions", icon: "inbox", group: "Complaint management" },
    { label: "Bus & Permit Lookup", href: "/l1/bus-lookup", icon: "bus", group: "Lookup & verification" },
    { label: "Driver Directory", href: "/l1/driver-directory", icon: "users", group: "Lookup & verification" },
    { label: "Conductor Directory", href: "/l1/conductor-directory", icon: "users", group: "Lookup & verification" },
    { label: "Duplicate Check", href: "/l1/duplicate-check", icon: "search", group: "Lookup & verification" },
    { label: "Performance Leaderboard", href: "/l1/leaderboard", icon: "star", group: "Performance management" },
    { label: "New Recommendation", href: "/l1/new-recommendation", icon: "bulb", group: "Recommendations" },
  ],
  l2: [
    { label: "Dashboard", href: "/l2/dashboard", icon: "dashboard" },
    { label: "Cases", href: "/l2/cases", icon: "cases" },
    { label: "Workload", href: "/l2/workload", icon: "clock" },
    { label: "Recommendations", href: "/l2/recommendations", icon: "bulb" },
    { label: "Watchlist", href: "/l2/watchlist", icon: "flag" },
    { label: "Reports", href: "/l2/reports", icon: "report" },
  ],
  l3: [
    { label: "Dashboard", href: "/l3/dashboard", icon: "dashboard" },
    { label: "Statistics", href: "/l3/statistics", icon: "chart" },
    { label: "Escalated cases", href: "/l3/escalated", icon: "escalate" },
    ...(process.env.NODE_ENV === "development"
      ? [{ label: "AI suggestion demo", href: "/l3/suggestion-demo", icon: "bulb" as const }]
      : []),
    { label: "Recommendations", href: "/l3/recommendations", icon: "bulb" },
    { label: "Reports", href: "/l3/reports", icon: "report" },
    { label: "Audit trail", href: "/l3/audit", icon: "clock" },
    { label: "Ratings", href: "/l3/ratings", icon: "star" },
    { label: "Appeals", href: "/l3/appeals", icon: "scales" },
  ],
  admin: [
    { label: "Dashboard", href: "/admin/dashboard", icon: "dashboard" },
    { label: "Users", href: "/admin/users", icon: "users" },
    { label: "Master data", href: "/admin/master-data", icon: "database" },
    { label: "Message templates", href: "/admin/message-templates", icon: "message" },
    process.env.NODE_ENV === "development"
      ? { label: "Policy documents", href: "/admin/policies", icon: "book" }
      : { label: "Policy documents", icon: "book" },
    { label: "Settings", href: "/admin/settings", icon: "sliders" },
    { label: "System health", href: "/admin/system-health", icon: "pulse" },
    { label: "Usage logs", href: "/admin/usage-logs", icon: "clock" },
    { label: "Statistics and reports", href: "/admin/statistics", icon: "chart" },
  ],
};
