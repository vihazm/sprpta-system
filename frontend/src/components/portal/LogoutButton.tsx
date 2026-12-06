"use client";

import { useState } from "react";
import { signOut } from "@/lib/auth-client";

/** The outlined Log out button of the Glide side panel (docs/design.md, 5.3). */
export function LogoutButton() {
  const [busy, setBusy] = useState(false);
  return (
    <button
      type="button"
      disabled={busy}
      onClick={() => {
        setBusy(true);
        void signOut();
      }}
      className="glide-logout flex h-[2.5rem] cursor-pointer items-center justify-center gap-[0.5rem] rounded-[0.8125rem] border-[1.5px] border-white/35 bg-transparent px-[1rem] text-[0.8125rem] font-bold text-white transition-[background,color] duration-250 disabled:cursor-wait disabled:opacity-60"
    >
      <svg
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth={2}
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
        className="size-[1rem]"
      >
        <path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l-4-4 4-4M6 12h10" />
      </svg>
      {busy ? "Logging out…" : "Log out"}
    </button>
  );
}
