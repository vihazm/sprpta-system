import { useEffect, useMemo, useState } from "react";
import { muted } from "@/components/dashboard/ui";

const MB = 1024 * 1024;
export const IMAGE_TYPES = ["image/jpeg", "image/png"];

export function imageProblem(file: File): string | null {
  if (!IMAGE_TYPES.includes(file.type)) return "Only JPG and PNG images can be read.";
  if (file.size > 10 * MB) return "The image is larger than 10 MB.";
  return null;
}

export function ImageComplaintUpload({
  file,
  onFile,
  available,
}: {
  file: File | null;
  onFile: (file: File | null) => void;
  available: boolean | null; // whether the server can read text from images; null while unknown
}) {
  const [over, setOver] = useState(false);

  return (
    <div className="flex h-full flex-col gap-2">
      <p className="text-[0.88rem] font-extrabold text-ink">Image complaint</p>
      <label
        onDragOver={(e) => { e.preventDefault(); setOver(true); }}
        onDragLeave={() => setOver(false)}
        onDrop={(e) => { e.preventDefault(); setOver(false); onFile(e.dataTransfer.files[0] ?? null); }}
        className={`focus-within:ring-2 flex min-h-[5rem] cursor-pointer flex-col items-center justify-center rounded-[0.9rem] border-[1.5px] border-dashed p-3 text-center text-[0.78rem] font-semibold ${over ? "border-crimson bg-crimson/5" : "border-[#D1D5DB] bg-field"}`}
      >
        <span>Upload image</span>
        <span className="font-normal text-muted">or drop a JPG / PNG here</span>
        <input type="file" accept=".jpg,.jpeg,.png" className="sr-only" onChange={(e) => onFile(e.target.files?.[0] ?? null)} />
      </label>
      {available === false && <p className="text-[0.74rem] font-semibold text-amber-800">Reading text from images is not set up on this server yet.</p>}
      {file && <ImagePreview key={`${file.name}-${file.size}-${file.lastModified}`} file={file} onRemove={() => onFile(null)} />}
    </div>
  );
}

const small = "focus-ring h-7 cursor-pointer rounded-full border border-[#E5E7EB] bg-white px-2.5 text-[0.72rem] font-bold hover:border-crimson";

// Keyed by the file, so choosing another image starts again at normal size and rotation.
function ImagePreview({ file, onRemove }: { file: File; onRemove: () => void }) {
  const [zoom, setZoom] = useState(1);
  const [turn, setTurn] = useState(0);
  const preview = useMemo(() => URL.createObjectURL(file), [file]);
  useEffect(() => () => URL.revokeObjectURL(preview), [preview]);
  return (
    <>
      <div className="h-32 overflow-auto rounded-[0.7rem] border border-[#E5E7EB] bg-white">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img src={preview} alt={`Preview of ${file.name}`} style={{ transform: `rotate(${turn}deg) scale(${zoom})`, transformOrigin: "top left" }} className="max-w-full" />
      </div>
      <div className="flex flex-wrap gap-1">
        <button type="button" className={small} onClick={() => setZoom((z) => Math.min(3, z + 0.25))}>Zoom in</button>
        <button type="button" className={small} onClick={() => setZoom((z) => Math.max(0.5, z - 0.25))}>Zoom out</button>
        <button type="button" className={small} onClick={() => setTurn((t) => (t + 90) % 360)}>Rotate</button>
        <button type="button" className={small} onClick={onRemove}>Remove</button>
      </div>
      <p className={`${muted} break-all`}>{file.name} · {(file.size / 1024).toFixed(0)} KB</p>
    </>
  );
}
