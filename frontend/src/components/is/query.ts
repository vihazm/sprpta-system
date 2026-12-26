/**
 * The case ID inside whatever was pasted or scanned. The QR code on a solution document holds a link such as
 * https://.../is/cases?id=SPRPTA-2026-000123, a person may paste that link, the bare ID, or "123".
 */
export function caseIdFrom(text: string): string {
  const typed = text.trim();
  try {
    const found = new URL(typed).searchParams.get("id");
    if (found) return found.trim();
  } catch {
    // not a link: it is the ID itself
  }
  return typed;
}

/** A date as "24 Nov 2026", in Sri Lankan time. */
export const formatDay = (iso: string) =>
  new Date(iso).toLocaleDateString("en-GB", { timeZone: "Asia/Colombo", day: "numeric", month: "short", year: "numeric" });

/** A moment as "24 Nov, 14:05", in Sri Lankan time. */
export const formatMoment = (time: number) =>
  new Date(time).toLocaleString("en-GB", { timeZone: "Asia/Colombo", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
