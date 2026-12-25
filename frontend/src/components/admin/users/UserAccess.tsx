"use client";

import { useState } from "react";
import { PillButton, muted } from "@/components/dashboard/ui";
import { notify } from "@/lib/notify";
import { resetPassword, sendPasswordLink } from "./api";
import { PasswordField } from "./PasswordField";
import { MIN_PASSWORD_LENGTH } from "./password";
import type { StaffUser } from "./types";

// Getting someone back in: set a new password for them, or email a link with which they choose it.
export function UserAccess({ user, onDone }: { user: StaffUser; onDone: () => void }) {
  const [password, setPassword] = useState<string | null>(null); // null until "Reset password" is chosen
  const [busy, setBusy] = useState(false);
  const hasEmail = user.login.includes("@");

  async function reset() {
    if (password === null) return;
    if (password.length < MIN_PASSWORD_LENGTH) {
      return notify.error("Check the password", `It needs at least ${MIN_PASSWORD_LENGTH} characters.`);
    }
    setBusy(true);
    const result = await resetPassword(user.id, password);
    setBusy(false);
    if (!result.ok) return notify.error("Could not reset the password", result.message);
    notify.success("Password reset", `${user.name} was signed out. Give them the new password.`);
    setPassword(null);
    onDone();
  }

  async function sendLink() {
    setBusy(true);
    const result = await sendPasswordLink(user.id);
    setBusy(false);
    if (!result.ok) return notify.error("Could not send the link", result.message);
    notify.success("Link sent", `${user.name} can choose a password from the email.`);
    onDone();
  }

  return (
    <div className="flex flex-col gap-2 border-t border-[#f1ebed] pt-3">
      <p className="text-[0.81rem] font-bold">Password</p>
      {password === null ? (
        <div className="flex flex-wrap gap-2">
          <PillButton onClick={() => setPassword("")} disabled={busy}>
            Reset password
          </PillButton>
          <PillButton onClick={sendLink} disabled={busy || !hasEmail || user.status === "inactive"}>
            Email a set-password link
          </PillButton>
        </div>
      ) : (
        <>
          <PasswordField id="reset-password" label="New password" value={password} onChange={setPassword} />
          <p className={muted}>Copy it before saving. It is not shown again, and the person is signed out.</p>
          <div className="flex gap-2">
            <PillButton primary onClick={reset} disabled={busy}>
              Set this password
            </PillButton>
            <PillButton onClick={() => setPassword(null)} disabled={busy}>
              Cancel
            </PillButton>
          </div>
        </>
      )}
      {!hasEmail && <p className={muted}>They sign in with a phone number, so no link can be emailed.</p>}
    </div>
  );
}
