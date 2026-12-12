import type { Option } from "@/components/l1/entry/types";
import { textareaClass } from "@/components/dashboard/controls";

export function TextComplaintInput({
  text,
  onText,
  mediums,
  mediumId,
  onMedium,
}: {
  text: string;
  onText: (value: string) => void;
  mediums: Option[];
  mediumId: number | null;
  onMedium: (id: number | null) => void;
}) {
  return (
    <div className="flex h-full flex-col gap-2">
      <label htmlFor="intake-text" className="text-[0.88rem] font-extrabold text-ink">Text complaint</label>
      <textarea
        id="intake-text"
        value={text}
        onChange={(e) => onText(e.target.value)}
        maxLength={20000}
        placeholder="Paste or type the complaint in Sinhala, Tamil, English or a mix"
        className={`${textareaClass} !h-[11rem]`}
      />
      <label htmlFor="intake-medium" className="text-[0.78rem] font-bold text-ink">How did the complaint reach SPRPTA?</label>
      <select
        id="intake-medium"
        value={mediumId ?? ""}
        onChange={(e) => onMedium(e.target.value ? Number(e.target.value) : null)}
        className="focus-ring h-10 rounded-[0.9rem] border-[1.5px] border-transparent bg-field px-3 text-[0.85rem] font-medium"
      >
        <option value="">Select the actual source</option>
        {mediums.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
      </select>
    </div>
  );
}
