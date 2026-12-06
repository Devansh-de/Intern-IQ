"use client";

import { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  FileCheck2,
  FileUp,
  Loader2,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import type { DocumentVerificationResponse } from "@/types/verification";

export function DocumentVerifierCard() {
  const [open, setOpen] = useState(false);
  const [docType, setDocType] = useState<"offer_letter" | "internship_certificate">("offer_letter");
  const [companyName, setCompanyName] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<DocumentVerificationResponse | null>(null);

  async function handleVerifyDocument(e: React.FormEvent) {
    e.preventDefault();
    if (!file) {
      setError("Please select a PDF or image file (PNG/JPG/WEBP).");
      return;
    }
    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const formData = new FormData();
      formData.append("file", file);
      formData.append("doc_type", docType);
      if (companyName.trim()) {
        formData.append("company_name", companyName.trim());
      }

      const res = await fetch("/api/verify-document", {
        method: "POST",
        body: formData,
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Document check failed (HTTP ${res.status})`);
      }
      const data: DocumentVerificationResponse = await res.json();
      setResult(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to verify document.");
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="no-print mb-8 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-50 text-teal-700 ring-1 ring-teal-200">
            <FileCheck2 className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Optional: Offer Letter &amp; Internship Certificate Verification
            </h2>
            <p className="text-xs text-slate-500">
              Upload PDF or Image — AI + Random Forest &amp; XGBoost check for fake logos, missing signatures, suspicious wording &amp; grammar issues
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="rounded-xl border border-slate-200 bg-slate-50 px-3.5 py-2 text-xs font-semibold text-slate-700 transition hover:border-teal-300 hover:bg-teal-50 hover:text-teal-800"
        >
          {open ? "Hide Upload Box" : "Upload Letter / Certificate"}
        </button>
      </div>

      {open && (
        <form onSubmit={handleVerifyDocument} className="mt-5 space-y-4 border-t border-slate-100 pt-5">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-12">
            <div className="md:col-span-3">
              <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-500">
                Document Type
              </label>
              <select
                value={docType}
                onChange={(e) =>
                  setDocType(e.target.value as "offer_letter" | "internship_certificate")
                }
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm text-slate-900 outline-none focus:border-teal-500 focus:bg-white"
              >
                <option value="offer_letter">Offer Letter</option>
                <option value="internship_certificate">Internship Certificate</option>
              </select>
            </div>

            <div className="md:col-span-3">
              <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-500">
                Company Name (Optional)
              </label>
              <input
                type="text"
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
                placeholder="e.g. Zoho Corporation"
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm text-slate-900 placeholder-slate-400 outline-none focus:border-teal-500 focus:bg-white"
              />
            </div>

            <div className="md:col-span-4">
              <label className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-500">
                Upload PDF or Image (PNG / JPG / WEBP)
              </label>
              <input
                type="file"
                accept=".pdf,.png,.jpg,.jpeg,.webp,application/pdf,image/png,image/jpeg,image/webp"
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-teal-600 file:px-3 file:py-1 file:text-xs file:font-semibold file:text-white hover:file:bg-teal-700"
              />
            </div>

            <div className="flex items-end md:col-span-2">
              <button
                type="submit"
                disabled={loading}
                className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-teal-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-teal-700 disabled:opacity-60"
              >
                {loading ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Scanning...
                  </>
                ) : (
                  <>
                    <FileUp className="h-4 w-4" />
                    Scan File
                  </>
                )}
              </button>
            </div>
          </div>

          {error && (
            <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-xs text-rose-700">
              {error}
            </div>
          )}

          {result && (
            <div className="space-y-4 rounded-xl border border-slate-200 bg-slate-50/70 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  {result.verdict === "Likely Genuine" ? (
                    <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                  ) : result.verdict === "Suspicious" ? (
                    <AlertTriangle className="h-5 w-5 text-amber-600" />
                  ) : (
                    <ShieldAlert className="h-5 w-5 text-rose-600" />
                  )}
                  <div>
                    <p className="text-sm font-semibold text-slate-900">
                      {result.filename} — {result.verdict} ({result.trust_score}/100)
                    </p>
                    <p className="text-xs text-slate-500">
                      Analyzed by: {result.analyzed_by}
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2 text-xs">
                  <span className="rounded-full border border-slate-200 bg-white px-2.5 py-1 font-medium text-slate-700">
                    RF Scam: {result.ml_scam_report.random_forest_scam_prob}%
                  </span>
                  <span className="rounded-full border border-slate-200 bg-white px-2.5 py-1 font-medium text-slate-700">
                    XGB Scam: {result.ml_scam_report.xgboost_scam_prob}%
                  </span>
                </div>
              </div>

              <p className="rounded-lg border border-slate-200 bg-white p-3 text-xs leading-relaxed text-slate-700">
                {result.ai_summary}
              </p>

              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <div className="rounded-lg border border-slate-200 bg-white p-3">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Fake / Mismatched Logo Check
                  </p>
                  <p className="mt-1 text-xs text-slate-800">{result.fake_logo_check}</p>
                </div>
                <div className="rounded-lg border border-slate-200 bg-white p-3">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Missing Signatures &amp; Stamp Check
                  </p>
                  <p className="mt-1 text-xs text-slate-800">{result.missing_signature_check}</p>
                </div>
                <div className="rounded-lg border border-slate-200 bg-white p-3">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Suspicious Wording Check
                  </p>
                  <p className="mt-1 text-xs text-slate-800">{result.suspicious_wording_check}</p>
                </div>
                <div className="rounded-lg border border-slate-200 bg-white p-3">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Grammar &amp; Formatting Check
                  </p>
                  <p className="mt-1 text-xs text-slate-800">{result.grammar_issues_check}</p>
                </div>
              </div>

              {result.red_flags.length > 0 && (
                <div className="rounded-lg border border-rose-200 bg-rose-50 p-3">
                  <p className="mb-1 flex items-center gap-1.5 text-xs font-semibold text-rose-700">
                    <Sparkles className="h-3.5 w-3.5" />
                    Detected Document Red Flags
                  </p>
                  <ul className="list-disc space-y-0.5 pl-4 text-xs text-rose-800">
                    {result.red_flags.map((f, idx) => (
                      <li key={idx}>{f}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </form>
      )}
    </section>
  );
}
