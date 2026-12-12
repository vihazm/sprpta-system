// Shown on a case that is not overdue yet but whose time target is only a few days away (see DUE_SOON_DAYS in the
// backend). Like Overdue it is a flag only: it is never a status and nothing happens automatically.
export function DueSoonBadge({ large = false }: { large?: boolean }) {
  return (
    <span
      className={`inline-flex whitespace-nowrap rounded-full bg-amber-100 px-[0.55rem] py-[0.15rem] font-extrabold text-amber-900 ${large ? "text-[0.75rem]" : "text-[0.66rem]"}`}
    >
      Due soon
    </span>
  );
}
