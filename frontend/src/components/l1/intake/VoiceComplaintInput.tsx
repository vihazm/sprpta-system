"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { muted } from "@/components/dashboard/ui";

const MB = 1024 * 1024;
const EXTENSIONS = [".mp3", ".m4a", ".wav", ".ogg", ".webm"];

export function voiceProblem(file: File): string | null {
  if (!EXTENSIONS.some((e) => file.name.toLowerCase().endsWith(e))) return "Only MP3, M4A, WAV, OGG and WebM recordings can be read.";
  if (file.size > 25 * MB) return "The recording is larger than 25 MB.";
  if (file.size === 0) return "The recording is empty.";
  return null;
}

const small = "focus-ring h-7 cursor-pointer rounded-full border border-[#E5E7EB] bg-white px-2.5 text-[0.72rem] font-bold hover:border-crimson";

// A voice complaint: upload a recording or record one here. The caller must have agreed to be recorded (the box below),
// the server reads it once and does not keep the recording, and the text it hears is shown for checking before it is used.
export function VoiceComplaintInput({
  file,
  onFile,
  consent,
  onConsent,
  available,
}: {
  file: File | null;
  onFile: (file: File | null) => void;
  consent: boolean;
  onConsent: (value: boolean) => void;
  available: boolean | null; // whether the server can transcribe; null while unknown
}) {
  const [recording, setRecording] = useState(false);
  const [micError, setMicError] = useState<string | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);
  const canRecord = typeof window !== "undefined" && typeof MediaRecorder !== "undefined" && !!navigator.mediaDevices?.getUserMedia;
  const preview = useMemo(() => (file ? URL.createObjectURL(file) : null), [file]);
  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview); }, [preview]);
  useEffect(() => () => recorder.current?.stream.getTracks().forEach((t) => t.stop()), []);

  async function start() {
    setMicError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const chunks: Blob[] = [];
      const r = new MediaRecorder(stream);
      r.ondataavailable = (e) => e.data.size > 0 && chunks.push(e.data);
      r.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        onFile(new File(chunks, `recording-${Date.now()}.webm`, { type: "audio/webm" }));
        setRecording(false);
      };
      recorder.current = r;
      r.start();
      setRecording(true);
    } catch {
      setMicError("The microphone could not be used. Allow it in the browser, or upload a recording instead.");
    }
  }

  return (
    <div className="flex h-full flex-col gap-2">
      <p className="text-[0.88rem] font-extrabold text-ink">Voice complaint</p>
      <label className="flex items-start gap-2 text-[0.76rem] font-semibold">
        <input type="checkbox" checked={consent} onChange={(e) => onConsent(e.target.checked)} className="mt-0.5" />
        <span>The caller agreed to be recorded.</span>
      </label>
      <label className="focus-within:ring-2 flex min-h-[4rem] cursor-pointer flex-col items-center justify-center rounded-[0.9rem] border-[1.5px] border-dashed border-[#D1D5DB] bg-field p-3 text-center text-[0.78rem] font-semibold">
        <span>Upload recording</span>
        <span className="font-normal text-muted">MP3, M4A, WAV, OGG or WebM</span>
        <input type="file" accept=".mp3,.m4a,.wav,.ogg,.webm,audio/*" className="sr-only" onChange={(e) => onFile(e.target.files?.[0] ?? null)} />
      </label>
      {canRecord && (
        <button
          type="button"
          disabled={!consent && !recording}
          onClick={() => (recording ? recorder.current?.stop() : void start())}
          className={`${small} h-9 ${recording ? "!border-red-600 !text-red-700" : ""} disabled:cursor-not-allowed disabled:opacity-50`}
        >
          {recording ? "Stop recording" : "Record now"}
        </button>
      )}
      {micError && <p className="text-[0.74rem] font-semibold text-red-700" role="alert">{micError}</p>}
      {available === false && <p className="text-[0.74rem] font-semibold text-amber-800">Voice transcription is not set up on this server yet.</p>}
      {file && preview && (
        <>
          <audio controls src={preview} className="w-full" aria-label="The recording" />
          <button type="button" className={small} onClick={() => onFile(null)}>Remove</button>
          <p className={`${muted} break-all`}>{file.name} · {(file.size / 1024).toFixed(0)} KB</p>
        </>
      )}
      <p className={muted}>The recording is read once and is not saved on the server.</p>
    </div>
  );
}
