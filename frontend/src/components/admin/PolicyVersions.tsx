"use client";

import { useEffect, useState } from "react";
import { Field, inputClass, textareaClass } from "@/components/dashboard/controls";
import { Card, CardHeading, Chip, PillButton, muted, type ChipTone } from "@/components/dashboard/ui";
import { api, type ApiResult } from "@/lib/api-client";
import { notify } from "@/lib/notify";

// The Policy documents screen (development prototype): upload a policy PDF, correct its clauses, index them with the
// local AI model, approve and activate the version, and test which clauses a complaint matches.

type Clause = { ref: string; page_start: number; page_end: number; text: string };
type Version = {
  id: number;
  document_key: string;
  version_label: string;
  status: string;
  clause_count: number;
  index_error: string | null;
};
type Match = Clause & { document_key: string; version_label: string; similarity: number; clause_text: string };
type Stage = "start" | "drafted" | "indexed" | "active";

const BASE = "/api/admin/local-policy-versions";
const AI_DOWN = "The local AI service is not running. Start Ollama, then try again.";
const STATUS_TONE: Record<string, ChipTone> = { draft: "info", indexed: "warn", active: "ok", retired: "info" };

const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? "" : "s"}`;
const pages = (c: { page_start: number; page_end: number }) =>
  c.page_start === c.page_end ? `Page ${c.page_start}` : `Pages ${c.page_start}-${c.page_end}`;

/** The error text to show: our own message, or a plain explanation when the AI service is down. */
function problem(result: ApiResult<unknown>): string {
  if (result.ok) return "";
  return result.status === 503 ? AI_DOWN : result.message;
}

export function PolicyVersions() {
  const [file, setFile] = useState<File | null>(null);
  const [fileKey, setFileKey] = useState(0); // remounts the file input so it clears for the next upload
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
  const [setupProblem, setSetupProblem] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [complaint, setComplaint] = useState("");
  const [matches, setMatches] = useState<Match[] | null>(null);
  const [renaming, setRenaming] = useState<number | null>(null);
  const [newKey, setNewKey] = useState("");
  const [newLabel, setNewLabel] = useState("");

  useEffect(() => {
    let current = true;
    void api<{ versions: Version[] }>(BASE).then((result) => {
      if (!current) return;
      if (result.ok) {
        setVersions(result.data.versions);
        setSetupProblem("");
      } else {
        setSetupProblem(result.message);
      }
    });
    return () => {
      current = false;
    };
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

  const upload = () =>
    step(async () => {
      if (!file) return null;
      const body = new FormData();
      body.set("file", file);
      body.set("document_key", documentKey.trim());
      body.set("version_label", versionLabel.trim());
      const result = await api<{ version_id: number; ocr_applied: boolean; suggested_clauses: Clause[] }>(BASE, {
        method: "POST",
        body,
      });
      if (!result.ok) return problem(result);
      setVersionId(result.data.version_id);
      setClauses(result.data.suggested_clauses);
      setStage("drafted");
      setRefresh((count) => count + 1);
      const found = result.data.suggested_clauses.length;
      setMessage(
        found === 0
          ? "No numbered clauses were found in this PDF."
          : `${plural(found, "clause")} found${result.data.ocr_applied ? " (read by OCR, check the text carefully)" : ""}. Correct the text or remove wrong ones, then index.`,
      );
      return null;
    });

  const index = () =>
    step(async () => {
      const review = await api(`${BASE}/${versionId}/review`, { method: "PUT", body: { clauses } });
      if (!review.ok) return problem(review);
      const indexed = await api(`${BASE}/${versionId}/index`, { method: "POST" });
      setRefresh((count) => count + 1);
      if (!indexed.ok) return problem(indexed);
      setStage("indexed");
      setMessage("Clauses indexed. Confirm that SPRPTA has approved this document, then activate it.");
      return null;
    });

  const activate = () =>
    step(async () => {
      const result = await api(`${BASE}/${versionId}/activate?approval_confirmed=true`, { method: "POST" });
      if (!result.ok) return problem(result);
      setStage("active");
      setRefresh((count) => count + 1);
      setMessage("This version is active. The version that was active before is retired.");
      notify.success("Policy version active", `${documentKey.trim()} ${versionLabel.trim()}`);
      return null;
    });

  const retire = (version: Version) =>
    step(async () => {
      const result = await api(`${BASE}/${version.id}/retire`, { method: "POST" });
      if (!result.ok) return problem(result);
      setRefresh((count) => count + 1);
      notify.success("Version retired", `${version.document_key} ${version.version_label} is no longer searched.`);
      return null;
    });

  const startRename = (version: Version) => {
    setRenaming(version.id);
    setNewKey(version.document_key);
    setNewLabel(version.version_label);
  };

  const rename = (version: Version) =>
    step(async () => {
      const result = await api(`${BASE}/${version.id}/rename`, {
        method: "PUT",
        body: { document_key: newKey.trim(), version_label: newLabel.trim() },
      });
      if (!result.ok) return problem(result);
      setRenaming(null);
      setRefresh((count) => count + 1);
      notify.success("Version renamed", `${newKey.trim()} ${newLabel.trim()}`);
      return null;
    });

  const search = () =>
    step(async () => {
      const result = await api<{ clauses: Match[] }>(`${BASE}/retrieval-demo`, {
        method: "POST",
        body: { complaint: complaint.trim() },
      });
      if (!result.ok) return problem(result);
      setMatches(result.data.clauses);
      return null;
    });

  // Back to an empty form for the next upload; the list of versions stays.
  function startOver() {
    setFile(null);
    setFileKey((n) => n + 1);
    setDocumentKey("");
    setVersionLabel("");
    setVersionId(null);
    setClauses([]);
    setApproved(false);
    setStage("start");
    setMessage("");
    setFailed(false);
  }

  const editable = stage === "drafted" && !busy;
  const changeText = (position: number, text: string) =>
    setClauses((all) => all.map((clause, i) => (i === position ? { ...clause, text } : clause)));
  const removeClause = (position: number) => setClauses((all) => all.filter((_, i) => i !== position));
  const canUpload = file !== null && documentKey.trim() !== "" && versionLabel.trim() !== "" && stage === "start";
  const canIndex = stage === "drafted" && clauses.length > 0 && clauses.every((clause) => clause.text.trim() !== "");
  const formLocked = busy || stage !== "start" || setupProblem !== "";

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h2 className="text-[1.25rem] font-extrabold tracking-[-0.015em]">Policy documents</h2>
        <p className={`mt-0.5 ${muted}`}>
          Upload a policy, check its clauses, index them with the local AI model and activate the version. Only active
          versions are searched. This page works in development only.
        </p>
      </div>

      {setupProblem && (
        <Card className="border-l-4 border-crimson">
          <h3 className="text-[1.06rem] font-extrabold">Policy documents are not set up on this computer</h3>
          <p className={muted}>{setupProblem}</p>
        </Card>
      )}

      <Card>
        <CardHeading
          title="Upload a policy version"
          subtitle="Use the same document key for every version of one policy."
          action={
            stage !== "start" ? (
              <PillButton onClick={startOver} disabled={busy}>
                Upload another version
              </PillButton>
            ) : undefined
          }
        />
        <div className="grid grid-cols-1 gap-3 min-[700px]:grid-cols-2">
          <Field label="Document key" htmlFor="policy-key">
            <input
              id="policy-key"
              className={inputClass}
              maxLength={100}
              placeholder="For example fare-rules"
              value={documentKey}
              disabled={formLocked}
              onChange={(e) => setDocumentKey(e.currentTarget.value)}
            />
          </Field>
          <Field label="Version label" htmlFor="policy-label">
            <input
              id="policy-label"
              className={inputClass}
              maxLength={100}
              placeholder="For example 2026-v1"
              value={versionLabel}
              disabled={formLocked}
              onChange={(e) => setVersionLabel(e.currentTarget.value)}
            />
          </Field>
        </div>
        <Field label="PDF file (up to 10 MB and 35 pages)" htmlFor="policy-file">
          <input
            key={fileKey}
            id="policy-file"
            type="file"
            accept=".pdf,application/pdf"
            disabled={formLocked}
            className="text-[0.81rem] file:mr-3 file:cursor-pointer file:rounded-full file:border-[1.5px] file:border-[#E5E7EB] file:bg-white file:px-[0.95rem] file:py-[0.4rem] file:text-[0.78rem] file:font-bold file:text-slate-ink hover:file:border-crimson hover:file:text-crimson"
            onChange={(event) => setFile(event.currentTarget.files?.[0] ?? null)}
          />
        </Field>
        {stage === "indexed" && (
          <label className="flex items-center gap-2 text-[0.81rem] font-semibold">
            <input
              type="checkbox"
              className="size-4 accent-crimson"
              checked={approved}
              onChange={(e) => setApproved(e.currentTarget.checked)}
            />
            SPRPTA has approved this document
          </label>
        )}
        <div className="flex flex-wrap gap-2">
          <PillButton primary disabled={!canUpload || busy || setupProblem !== ""} onClick={() => void upload()}>
            Upload
          </PillButton>
          <PillButton primary disabled={!canIndex || busy} onClick={() => void index()}>
            Index
          </PillButton>
          <PillButton primary disabled={stage !== "indexed" || !approved || busy} onClick={() => void activate()}>
            Activate
          </PillButton>
        </div>
        {(busy || message) && (
          <p role={failed ? "alert" : "status"} className={`text-[0.81rem] ${failed ? "font-bold text-error" : "text-ink"}`}>
            {busy ? "Working…" : message}
          </p>
        )}
        {clauses.length > 0 && (
          <ul className="flex flex-col gap-2">
            {clauses.map((clause, position) => (
              <li key={`${clause.ref}-${position}`} className="flex flex-col gap-2 rounded-[1.25rem] bg-[#f7f4f5] p-4">
                <div className="flex items-center justify-between gap-3">
                  <h4 className="text-[0.88rem] font-extrabold">
                    {clause.ref} <span className={muted}>· {pages(clause)}</span>
                  </h4>
                  {editable && (
                    <PillButton onClick={() => removeClause(position)}>Remove</PillButton>
                  )}
                </div>
                {editable ? (
                  <textarea
                    aria-label={`Text of ${clause.ref}`}
                    className={`${textareaClass} !bg-white`}
                    maxLength={6000}
                    value={clause.text}
                    onChange={(event) => changeText(position, event.currentTarget.value)}
                  />
                ) : (
                  <p className="text-[0.81rem] leading-[1.5]">{clause.text}</p>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card>
        <CardHeading title="Test a complaint" subtitle="Shows which active clauses a complaint matches, most alike first." />
        <textarea
          aria-label="Complaint text"
          className={textareaClass}
          maxLength={1000}
          placeholder="For example: The bus did not show its route number."
          value={complaint}
          onChange={(e) => setComplaint(e.currentTarget.value)}
        />
        <div>
          <PillButton
            primary
            disabled={busy || complaint.trim() === "" || setupProblem !== ""}
            onClick={() => void search()}
          >
            Find matching clauses
          </PillButton>
        </div>
        {matches !== null &&
          (matches.length === 0 ? (
            <p className={muted}>No active clause matches this complaint.</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {matches.map((m) => (
                <li key={`${m.document_key}-${m.version_label}-${m.ref}`} className="rounded-[1.25rem] bg-[#f7f4f5] p-4">
                  <p className="text-[0.88rem] font-extrabold">
                    {m.ref} <span className={muted}>· {m.document_key} {m.version_label} · {pages(m)}</span>
                  </p>
                  <p className="mt-1 text-[0.81rem] leading-[1.5]">{m.clause_text}</p>
                  <p className={`mt-1 ${muted}`}>{Math.round(m.similarity * 100)}% alike</p>
                </li>
              ))}
            </ul>
          ))}
      </Card>

      <Card>
        <CardHeading title="Policy versions" subtitle="Newest first within each document." />
        {versions.length === 0 ? (
          <p className={muted}>{setupProblem ? "Not available until the setup is done." : "No policy has been uploaded yet."}</p>
        ) : (
          <ul className="flex flex-col divide-y divide-[#efe9ea]">
            {versions.map((version) => (
              <li key={version.id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-[0.81rem]">
                {renaming === version.id ? (
                  <span className="flex flex-wrap items-center gap-2">
                    <input
                      aria-label="New document key"
                      className={inputClass}
                      maxLength={100}
                      value={newKey}
                      onChange={(e) => setNewKey(e.currentTarget.value)}
                    />
                    <input
                      aria-label="New version label"
                      className={inputClass}
                      maxLength={100}
                      value={newLabel}
                      onChange={(e) => setNewLabel(e.currentTarget.value)}
                    />
                    <PillButton
                      primary
                      disabled={busy || newKey.trim() === "" || newLabel.trim() === ""}
                      onClick={() => void rename(version)}
                    >
                      Save
                    </PillButton>
                    <PillButton disabled={busy} onClick={() => setRenaming(null)}>
                      Cancel
                    </PillButton>
                  </span>
                ) : (
                <span className="flex flex-wrap items-center gap-2">
                  <span className="font-bold">
                    {version.document_key} {version.version_label}
                  </span>
                  <Chip tone={STATUS_TONE[version.status] ?? "info"}>{version.status}</Chip>
                  <span className={muted}>{plural(version.clause_count, "clause")}</span>
                  {version.index_error && <span className="font-bold text-error">Indexing failed: {version.index_error}</span>}
                </span>
                )}
                <span className="flex items-center gap-2">
                  {renaming !== version.id && (
                    <PillButton disabled={busy} onClick={() => startRename(version)}>
                      Rename
                    </PillButton>
                  )}
                  <a
                    className="focus-ring font-bold text-crimson hover:underline"
                    href={`${BASE}/${version.id}/source`}
                    target="_blank"
                    rel="noreferrer"
                  >
                    Original PDF
                  </a>
                  {version.status !== "retired" && (
                    <PillButton disabled={busy} onClick={() => void retire(version)}>
                      Retire
                    </PillButton>
                  )}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
