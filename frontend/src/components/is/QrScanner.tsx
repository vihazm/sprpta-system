"use client";

import { useEffect, useRef, useState } from "react";

// The browser's own QR reader. Not every browser has it (Chrome on Android does, Safari on iPhone does not), so the
// scan button only shows where it exists. The phone's camera app can always scan the code and open the link.
type Detector = { detect: (source: HTMLVideoElement) => Promise<{ rawValue: string }[]> };
type DetectorClass = new (options: { formats: string[] }) => Detector;

const detectorClass = (): DetectorClass | undefined =>
  typeof window === "undefined" ? undefined : (window as unknown as { BarcodeDetector?: DetectorClass }).BarcodeDetector;

/** True where a QR code can be read with the camera inside the page. */
export const canScan = () => !!detectorClass() && typeof navigator !== "undefined" && !!navigator.mediaDevices?.getUserMedia;

/** The camera opens full screen, reads the first QR code it sees, and hands its text back. */
export function QrScanner({ onResult, onClose }: { onResult: (text: string) => void; onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const [problem, setProblem] = useState("");

  useEffect(() => {
    dialog.current?.showModal();
    let stopped = false;
    let stream: MediaStream | null = null;
    let timer: ReturnType<typeof setInterval> | undefined;

    async function start() {
      const Detector = detectorClass();
      if (!Detector) return setProblem("This browser cannot read QR codes. Use the camera app, or type the case ID.");
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" }, audio: false });
      } catch {
        return setProblem("The camera could not be opened. Allow camera access for this site, or type the case ID.");
      }
      if (stopped || !video.current) return stream.getTracks().forEach((t) => t.stop());
      video.current.srcObject = stream;
      await video.current.play().catch(() => undefined);
      const reader = new Detector({ formats: ["qr_code"] });
      timer = setInterval(async () => {
        if (!video.current || video.current.readyState < 2) return;
        const found = await reader.detect(video.current).catch(() => []);
        if (found[0]?.rawValue && !stopped) {
          stopped = true;
          onResult(found[0].rawValue);
        }
      }, 250);
    }
    void start();

    return () => {
      stopped = true;
      if (timer) clearInterval(timer);
      stream?.getTracks().forEach((t) => t.stop()); // the camera light goes off
    };
  }, [onResult]);

  return (
    <dialog
      ref={dialog}
      aria-label="Scan the QR code"
      onCancel={(e) => {
        e.preventDefault();
        onClose();
      }}
      className="m-auto w-[min(32rem,calc(100vw-1.5rem))] rounded-[1.75rem] bg-white p-5 text-ink shadow-[0_30px_60px_-20px_rgba(60,20,30,0.45)] backdrop:bg-ink/60"
    >
      <h2 className="m-0 font-display text-[1.4rem] leading-[1.2]">Scan the QR code</h2>
      <p className="mb-3 mt-1 text-[0.82rem] text-muted">Hold the code on the solution document in front of the camera.</p>
      {problem ? (
        <p role="alert" className="rounded-[1rem] bg-[#fff6f5] px-4 py-3 text-[0.84rem] font-semibold text-error">
          {problem}
        </p>
      ) : (
        <div className="relative overflow-hidden rounded-[1.25rem] bg-black">
          <video ref={video} playsInline muted className="aspect-square w-full object-cover" />
          <span aria-hidden="true" className="pointer-events-none absolute inset-[18%] rounded-[1.1rem] border-[3px] border-white/80" />
        </div>
      )}
      <button
        type="button"
        onClick={onClose}
        className="focus-ring mt-4 h-12 w-full cursor-pointer rounded-[0.95rem] border-0 bg-field text-[0.9rem] font-bold text-slate-ink transition-colors hover:bg-[#e7e8eb]"
      >
        Cancel
      </button>
    </dialog>
  );
}
