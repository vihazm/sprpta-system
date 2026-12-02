"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api-client";

type Clause = { ref: string; page_start: number; page_end: number; text: string };
type Version = {
  id: number; document_key: string; version_label: string; status: string; clause_count: number; index_error: string | null;
};
type Stage = "start" | "drafted" | "indexed" | "active";
const BASE = "/api/admin/local-policy-versions";
const button = "rounded-full bg-crimson px-5 py-2 font-semibold text-white disabled:opacity-40";
const field = "w-full rounded-lg border border-slate-300 px-3 py-2";

export function PolicyVersions() {
  const [file, setFile] = useState<File | null>(null);
  const [documentKey, setDocumentKey] = useState("");
  const [versionLabel, setVersionLabel] = useState("");
  const [versionId, setVersionId] = useState<number | null>(null);
  const [clauses, setClauses] = useState<Clause[]>([]);
  const [approved, setApproved] = useState(false);
  const [stage, setStage] = useState<Stage>("start");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [failed, setFailed] = useState(false);
  const [versions, setVersions] = useState<Version[]>([]);
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    let current = true;
    void api<{ versions: Version[] }>(BASE).then((result) => {
      if (current && result.ok) setVersions(result.data.versions);
    });
    return () => { current = false; };
  }, [refresh]);

  async function step(work: () => Promise<string | null>) {
    setBusy(true);
    setFailed(false);
    setMessage("");
    try {
      const error = await work();
      if (error) {
        setFailed(true);
        setMessage(error);
      }
    } finally {
      setBusy(false);
    }
  }

  const upload = () => step(async () => {
    if (!file) return null;
    const body = new FormData();
    body.set("file", file);
    body.set("document_key", documentKey.trim());
    body.set("version_label", versionLabel.trim());
    const result = await api<{ version_id: number; ocr_applied: boolean; suggested_clauses: Clause[] }>(BASE, { method: "POST", body });
    if (!result.ok) return result.message;
    setVersionId(result.data.version_id);
    setClauses(result.data.suggested_clauses);
    setStage("drafted");
    setMessage(
      result.data.suggested_clauses.length === 0
        ? "No numbered clauses were found in this PDF."
        : `${result.data.suggested_clauses.length} clauses found${result.data.ocr_applied ? " (read by OCR, check the text carefully)" : ""}. Correct the text or remove wrong ones, then index.`,
    );
    return null;
  });

  const index = () => step(async () => {
    const review = await api(`${BASE}/${versionId}/review`, { method: "PUT", body: { clauses } });
    if (!review.ok) return review.message;
    const indexed = await api(`${BASE}/${versionId}/index`, { method: "POST" });
    if (!indexed.ok) return indexed.message;
    setStage("indexed");
    setMessage("Clauses indexed. Confirm SPRPTA approval, then activate this version.");
    return null;
  });

  const activate = () => step(async () => {
    const result = await api(`${BASE}/${versionId}/activate?approval_confirmed=true`, { method: "POST" });
    if (!result.ok) return result.message;
    setStage("active");
    setRefresh((count) => count + 1);
    setMessage("This version is active. Earlier versions of the same document are retired.");
    return null;
  });

  const retire = (id: number) => step(async () => {
    const result = await api(`${BASE}/${id}/retire`, { method: "POST" });
    if (!result.ok) return result.message;
    setRefresh((count) => count + 1);
    setMessage("Version retired. It is no longer used for suggestions.");
    return null;
  });

  const editable = stage === "drafted" && !busy;
  const changeText = (position: number, text: string) =>
    setClauses((all) => all.map((clause, i) => (i === position ? { ...clause, text } : clause)));
  const removeClause = (position: number) => setClauses((all) => all.filter((_, i) => i !== position));
  const canIndex = stage === "drafted" && clauses.length > 0 && clauses.every((clause) => clause.text.trim() !== "");

  const canUpload = file !== null && documentKey.trim() !== "" && versionLabel.trim() !== "" && stage === "start";

  return (
    <section className="space-y-5 rounded-[1.75rem] bg-white p-6">
      <div>
        <h2 className="text-xl font-bold">Upload a policy version</h2>
        <p className="mt-1 text-sm text-slate-600">
          Only active versions are used for AI suggestions. Use the same document key for a new version of the same policy.
        </p>
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="grid gap-1 text-sm font-semibold">
          Document key
          <input className={field} value={documentKey} disabled={busy || stage !== "start"} onChange={(e) => setDocumentKey(e.currentTarget.value)} />
        </label>
        <label className="grid gap-1 text-sm font-semibold">
          Version label
          <input className={field} value={versionLabel} disabled={busy || stage !== "start"} onChange={(e) => setVersionLabel(e.currentTarget.value)} />
        </label>
      </div>
      <div className="space-y-2">
        <label htmlFor="policy-file" className="block text-sm font-semibold">PDF file</label>
        <input id="policy-file" type="file" accept=".pdf,application/pdf" disabled={busy || stage !== "start"}
          onChange={(event) => setFile(event.currentTarget.files?.[0] ?? null)} />
      </div>
      {stage === "indexed" && (
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={approved} onChange={(e) => setApproved(e.currentTarget.checked)} />
          SPRPTA has approved this document
        </label>
      )}
      <div className="flex flex-wrap gap-2">
        <button type="button" className={button} disabled={!canUpload || busy} onClick={() => void upload()}>Upload</button>
        <button type="button" className={button} disabled={!canIndex || busy} onClick={() => void index()}>Index</button>
        <button type="button" className={button} disabled={stage !== "indexed" || !approved || busy} onClick={() => void activate()}>Activate</button>
      </div>
      <p role={failed ? "alert" : "status"} className={failed ? "text-sm text-crimson-deep" : "text-sm text-slate-700"}>
        {busy ? "Working…" : message}
      </p>
      {clauses.length > 0 && (
        <ul className="divide-y divide-slate-200 rounded-2xl border border-slate-200">
          {clauses.map((clause, position) => (
            <li key={`${clause.ref}-${position}`} className="space-y-1 p-4">
              <div className="flex items-center justify-between gap-3">
                <h3 className="font-bold">
                  {clause.ref} · {clause.page_start === clause.page_end ? `Page ${clause.page_start}` : `Pages ${clause.page_start}-${clause.page_end}`}
                </h3>
                {editable && (
                  <button type="button" className="text-sm font-semibold text-crimson-deep" onClick={() => removeClause(position)}>
                    Remove
                  </button>
                )}
              </div>
              {editable ? (
                <textarea
                  aria-label={`Text of ${clause.ref}`}
                  className={field}
                  rows={3}
                  value={clause.text}
                  onChange={(event) => changeText(position, event.currentTarget.value)}
                />
              ) : (
                <p className="text-sm text-slate-700">{clause.text}</p>
              )}
            </li>
          ))}
        </ul>
      )}
      {versions.length > 0 && (
        <div className="space-y-2">
          <h3 className="font-bold">Policy versions</h3>
          <ul className="divide-y divide-slate-200 rounded-2xl border border-slate-200">
            {versions.map((version) => (
              <li key={version.id} className="flex flex-wrap items-center justify-between gap-2 p-3 text-sm">
                <span>
                  <span className="font-semibold">{version.document_key} {version.version_label}</span>
                  {" · "}{version.status}{" · "}{version.clause_count} clauses
                  {version.index_error && <span className="text-crimson-deep">{" · "}{version.index_error}</span>}
                </span>
                <span className="flex items-center gap-4">
                  <a className="font-semibold text-crimson-deep" href={`${BASE}/${version.id}/source`} target="_blank" rel="noreferrer">
                    Original PDF
                  </a>
                  {version.status !== "retired" && (
                    <button type="button" className="font-semibold text-crimson-deep disabled:opacity-40" disabled={busy} onClick={() => void retire(version.id)}>
                      Retire
                    </button>
                  )}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
