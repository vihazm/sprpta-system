import { Note } from "@/components/dashboard/Note";

// What the server says still stops the complaint being forwarded. It only reports the forwarding rules.
export function ForwardPreview({ blockers }: { blockers: string[] }) {
  if (blockers.length === 0) return <Note tone="good">Nothing blocks forwarding. You can press Forward.</Note>;

  return (
    <div role="status" className="rounded-[0.9rem] bg-amber-50 px-3 py-2.5 text-[0.78rem] leading-[1.45] text-amber-900">
      <p className="font-extrabold">Before this can be forwarded</p>
      <ul className="mt-1 list-disc pl-4">
        {blockers.map((blocker) => (
          <li key={blocker}>{blocker}</li>
        ))}
      </ul>
    </div>
  );
}
