"use client";

import { useState } from "react";
import { api } from "@/lib/api-client";

type Clause = { clause_id: string; page: number; text: string; requires_review?: boolean };
type Action = "preview" | "index" | "activate";
type Stage = "selected" | "previewed" | "indexed" | "active";
const button = "rounded-full bg-crimson px-5 py-2 font-semibold text-white disabled:opacity-40";

export function PolicyDemo() {
  const [file, setFile] = useState<File | null>(null);
  const [clauses, setClauses] = useState<Clause[]>([]);
  const [stage, setStage] = useState<Stage>("selected");
  const [busy, setBusy] = useState<Action | null>(null);
  const [message, setMessage] = useState("");
  const [failed, setFailed] = useState(false);

  async function run(action: Action) {
    if (!file) return;
    setBusy(action);
    setFailed(false);
    setMessage("");
    const body = new FormData();
    body.set("file", file);
    try {
      const result = await api<{ clauses?: Clause[] }>(`/api/admin/policies/${action}-demo`, {
        method: "POST",
        body: action === "activate" ? undefined : body,
      });
      if (!result.ok) {
        setFailed(true);
        setMessage(result.message);
        return;
      }
      if (action === "preview") {
        const preview = result.data.clauses ?? [];
        setClauses(preview);
        const ids = preview.map((clause) => clause.clause_id).sort();
        const complete = ids.join(",") === "DEMO-01,DEMO-02";
        if (preview.some((clause) => clause.requires_review)) {
          setStage("selected");
          setMessage("Review the extracted scan text. To index, upload a verified PDF with selectable text.");
        } else {
          setStage(complete ? "previewed" : "selected");
          setMessage(complete ? "Review the two clauses before indexing." : "Choose a PDF with both demo clauses.");
        }
      } else if (action === "index") {
        setStage("indexed");
        setMessage("Two clauses indexed. Activate them to include them in search.");
      } else {
        setStage("active");
        setMessage("Two demo clauses activated.");
      }
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="space-y-5 rounded-[1.75rem] bg-white p-6">
      <div>
        <h2 className="text-xl font-bold">Upload a fictional policy PDF</h2>
        <p className="mt-1 text-sm text-slate-600">Use a PDF with DEMO-01 and DEMO-02. Indexing updates the local demo clauses.</p>
      </div>
      <div className="space-y-2">
        <label htmlFor="demo-policy-file" className="block text-sm font-semibold">PDF file</label>
        <input
          id="demo-policy-file"
          type="file"
          accept=".pdf,application/pdf"
          disabled={busy !== null}
          onChange={(event) => {
            setFile(event.currentTarget.files?.[0] ?? null);
            setStage("selected");
            setClauses([]);
            setFailed(false);
            setMessage("");
          }}
        />
      </div>
      <div className="flex flex-wrap gap-2">
        <button type="button" className={button} disabled={!file || busy !== null || stage === "indexed"} onClick={() => void run("preview")}>Preview</button>
        <button type="button" className={button} disabled={stage !== "previewed" || busy !== null} onClick={() => void run("index")}>Index</button>
        <button type="button" className={button} disabled={stage !== "indexed" || busy !== null} onClick={() => void run("activate")}>Activate</button>
      </div>
      <p role={failed ? "alert" : "status"} className={failed ? "text-sm text-crimson-deep" : "text-sm text-slate-700"}>
        {busy ? "Working…" : message}
      </p>
      {clauses.length > 0 && (
        <ul className="divide-y divide-slate-200 rounded-2xl border border-slate-200">
          {clauses.map((clause, index) => (
            <li key={`${clause.clause_id}-${clause.page}-${index}`} className="space-y-1 p-4">
              <h3 className="font-bold">{clause.clause_id} · Page {clause.page}</h3>
              <p className="text-sm text-slate-700">{clause.text}</p>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
