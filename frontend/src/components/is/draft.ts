// An unfinished "Mark as done", kept on this device so a closed page or a lost signal does not lose it. It is stored
// per person, so someone else who signs in on the same phone is not shown it, and it is forgotten after a week.

export type Draft = { note: string; day: string; savedAt: number };

const PREFIX = "sprpta-done-note";
const KEEP_FOR = 7 * 24 * 60 * 60 * 1000;

const keyOf = (userId: number, caseId: number) => `${PREFIX}:${userId}:${caseId}`;

function parse(text: string | null): Draft | null {
  if (!text) return null;
  try {
    const { note, day, savedAt } = JSON.parse(text) as Partial<Draft>;
    if (typeof note !== "string" || typeof day !== "string" || typeof savedAt !== "number" || Date.now() - savedAt > KEEP_FOR) return null;
    return { note, day, savedAt };
  } catch {
    return null;
  }
}

// A browser can refuse storage (a private window, or no space). The form then works as usual, without keeping the note.

export function readDraft(userId: number, caseId: number): Draft | null {
  try {
    return parse(localStorage.getItem(keyOf(userId, caseId)));
  } catch {
    return null;
  }
}

export function saveDraft(userId: number, caseId: number, note: string, day: string) {
  try {
    localStorage.setItem(keyOf(userId, caseId), JSON.stringify({ note, day, savedAt: Date.now() }));
  } catch {
    // not kept
  }
}

export function clearDraft(userId: number, caseId: number) {
  try {
    localStorage.removeItem(keyOf(userId, caseId));
  } catch {
    // nothing was kept
  }
}

/** Removes the notes that are too old to use, whoever wrote them. */
export function forgetOldDrafts() {
  try {
    for (const key of Object.keys(localStorage)) {
      if (key.startsWith(`${PREFIX}:`) && !parse(localStorage.getItem(key))) localStorage.removeItem(key);
    }
  } catch {
    // nothing to clean
  }
}
