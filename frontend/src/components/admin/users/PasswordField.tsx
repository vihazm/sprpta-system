import { Field, inputClass } from "@/components/dashboard/controls";
import { generatePassword } from "./password";

// A password the administrator types or generates, shown so it can be passed on.
export function PasswordField({
  id,
  label,
  value,
  onChange,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <Field label={label} htmlFor={id}>
      <div className="flex gap-2">
        <input
          id={id}
          className={`${inputClass} min-w-0 flex-1`}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          autoComplete="off"
        />
        <button
          type="button"
          onClick={() => onChange(generatePassword())}
          className="focus-ring h-11 cursor-pointer rounded-full border-[1.5px] border-[#E5E7EB] bg-white px-4 text-[0.78rem] font-bold text-slate-ink transition-colors hover:border-crimson hover:text-crimson"
        >
          Generate
        </button>
      </div>
    </Field>
  );
}
