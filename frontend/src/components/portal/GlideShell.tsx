import Image from "next/image";
import { Suspense, type ReactNode } from "react";
import { ROLE_LABEL, type Role } from "@/lib/roles";
import { requireRole } from "@/lib/session";
import { AuthSync } from "./AuthSync";
import { GlideNav, GlideNavPlaceholder } from "./GlideNav";
import { GlidePanel } from "./GlidePanel";
import { LogoutButton } from "./LogoutButton";
import { Skeleton } from "./Skeleton";

/**
 * The signed-in frame of the staff roles: the crimson Glide side panel with the menu, the person
 * and Log out, and the page beside it. The frame is on screen at once; only the parts that name the person wait
 * for the session, which is checked with the backend on every request.
 */
export function GlideShell({ role, children, tools }: { role: Role; children: ReactNode; tools?: ReactNode }) {
  return (
    <div className="flex min-h-dvh gap-[1.375rem] bg-page p-[1.25rem] max-[899px]:flex-col max-[899px]:gap-[0.875rem] max-[899px]:p-[0.75rem]">
      <AuthSync />
      <GlidePanel>
        <Brand role={role} />

        <Suspense fallback={<GlideNavPlaceholder role={role} />}>
          <GlideNav role={role} />
        </Suspense>

        <div className="mt-auto flex flex-col gap-[0.75rem] border-t border-white/15 px-[0.375rem] pb-[0.125rem] pt-[0.875rem] max-[899px]:flex-row max-[899px]:items-center max-[899px]:justify-between">
          {tools}
          <Suspense fallback={<PersonSkeleton />}>
            <Person role={role} />
          </Suspense>
          <LogoutButton />
        </div>
      </GlidePanel>
      <main className="min-w-0 flex-1">{children}</main>
    </div>
  );
}

// The top of the panel: the SPRPTA logo on a white card (its dark lettering would not read on crimson), and under
// it where this person works.
function Brand({ role }: { role: Role }) {
  return (
    <div className="flex flex-col gap-[0.625rem] pb-[1.375rem]">
      <span className="flex items-center justify-center rounded-[1rem] bg-white px-[0.75rem] py-[0.5rem] shadow-[0_0.625rem_1.375rem_-0.625rem_rgba(0,0,0,0.5)]">
        <Image src="/images/sprpta-logo.png" alt="SPRPTA" width={400} height={103} priority className="h-[2.75rem] w-auto" />
      </span>
      <span className="min-h-[1.15em] px-[0.375rem] text-[0.71875rem] font-semibold leading-[1.15] text-white/70">
        <Suspense>
          <Context role={role} />
        </Suspense>
      </span>
    </div>
  );
}

// The line under SPRPTA: where this person works.
async function Context({ role }: { role: Role }) {
  const user = await requireRole(role);
  if (user.role === "l1") return user.areaName ? `${user.areaName} office` : null;
  if (user.role === "l2") return user.areaName ? `${user.areaName} area` : null;
  if (user.role === "l3") return "All areas";
  if (user.role === "admin") return "Administration";
  return null;
}

// "Nimal Perera" -> "NP"
function initials(name: string) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word[0].toUpperCase())
    .join("");
}

async function Person({ role }: { role: Role }) {
  const user = await requireRole(role);
  return (
    <div className="flex items-center gap-[0.625rem]">
      <Avatar>{initials(user.name)}</Avatar>
      <div className="leading-[1.3]">
        <p className="m-0 text-[0.875rem] font-bold">{user.name}</p>
        <p className="m-0 text-[0.75rem] text-white/72">{ROLE_LABEL[user.role]}</p>
      </div>
    </div>
  );
}

function PersonSkeleton() {
  return (
    <div className="flex items-center gap-[0.625rem]">
      <Avatar />
      <div className="flex flex-col gap-1.5">
        <Skeleton className="h-3.5 w-28 !bg-white/20" />
        <Skeleton className="h-3 w-20 !bg-white/15" />
      </div>
    </div>
  );
}

function Avatar({ children }: { children?: ReactNode }) {
  return (
    <span className="flex size-[2.375rem] flex-none items-center justify-center rounded-full border-[1.5px] border-white/50 bg-white/16 text-[0.8125rem] font-extrabold">
      {children}
    </span>
  );
}
