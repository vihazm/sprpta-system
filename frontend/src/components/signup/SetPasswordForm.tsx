"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { FieldError } from "@/components/login/FieldError";
import { PasswordInput } from "@/components/login/PasswordInput";
import { api } from "@/lib/api-client";
import { notify } from "@/lib/notify";
import { validateConfirmPassword, validateNewPassword } from "@/lib/validators";
import { heading, primaryButton, textButton } from "./styles";

/** A staff member chooses a password with the link the System Administrator emailed. */
export function SetPasswordForm() {
  const router = useRouter();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [tried, setTried] = useState(false);
  const [busy, setBusy] = useState(false);

  const errors = { password: validateNewPassword(password), confirm: validateConfirmPassword(password, confirm) };

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    setTried(true);
    if (errors.password || errors.confirm) return;
    const token = new URLSearchParams(window.location.hash.slice(1)).get("token") ?? "";
    if (!token) return notify.error("Link incomplete", "Open the link from the email again.");

    setBusy(true);
    const result = await api<null>("/api/auth/set-password", { method: "POST", body: { token, password } });
    if (result.ok) {
      notify.success("Password set", "Sign in with your new password.");
      router.replace("/"); // stays "busy" while the sign-in page loads
      return;
    }
    setBusy(false);
    notify.error("Could not set the password", result.message);
  }

  return (
    <section className="flex flex-col px-[2.9rem] pb-[2.1rem] pt-[2.7rem] max-[899px]:px-[1.4rem] max-[899px]:pb-[1.5rem] max-[899px]:pt-[1.7rem]">
      <h2 className={heading}>Set your password</h2>
      <p className="mb-0 mt-[0.6rem] text-[0.92rem] text-muted">For your SPRPTA staff account.</p>
      <form noValidate onSubmit={submit} className="mt-[1.4rem] flex flex-col gap-[0.9rem]">
        {(["password", "confirm"] as const).map((field) => (
          <div key={field} className="flex flex-col gap-[0.4rem]">
            <label htmlFor={`sp-${field}`} className="text-[0.84rem] font-bold">
              {field === "password" ? "New password" : "Confirm new password"}
            </label>
            <PasswordInput
              id={`sp-${field}`}
              value={field === "password" ? password : confirm}
              onChange={field === "password" ? setPassword : setConfirm}
              autoComplete="new-password"
              placeholder={field === "password" ? "At least 8 characters" : "Type it again"}
              invalid={tried && !!errors[field]}
              describedBy={`sp-${field}-err`}
            />
            <FieldError id={`sp-${field}-err`} message={tried ? errors[field] : ""} />
          </div>
        ))}
        <button type="submit" disabled={busy} className={`${primaryButton} mt-[0.3rem]`}>
          {busy ? "Saving…" : "Set password"}
        </button>
      </form>
      <p className="mb-0 mt-[1.1rem] text-center">
        <Link href="/" className={textButton}>
          Back to sign in
        </Link>
      </p>
    </section>
  );
}
