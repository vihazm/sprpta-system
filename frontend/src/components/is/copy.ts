import { notify } from "@/lib/notify";

/** Puts a case ID on the clipboard and says so. */
export async function copyReference(reference: string) {
  try {
    await navigator.clipboard.writeText(reference);
    notify.success("Copied", `${reference} is on the clipboard.`);
  } catch {
    notify.error("Could not copy", "Select the case ID and copy it by hand.");
  }
}
