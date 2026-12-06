"use client";

import { useEffect, useState } from "react";
import {
  Download,
  History,
  Loader2,
  Printer,
  Search,
  ShieldCheck,
  X,
} from "lucide-react";
import { DocumentVerifierCard } from "@/components/DocumentVerifierCard";
import { TrustScoreGauge } from "@/components/TrustScoreGauge";
import { VerificationCards } from "@/components/VerificationCards";
import type { HistorySummary, VerificationResponse } from "@/types/verification";

const SAMPLE_COMPANIES = [
  { name: "Zoho Corporation", url: "https://www.zoho.com" },
  { name: "Infosys Limited", url: "https://www.infosys.com" },
  { name: "Razorpay Software", url: "https://razorpay.com" },
];

export default function HomePage() {
  const [companyName, setCompanyName] = useState("");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<VerificationResponse | null>(null);
  const [history, setHistory] = useState<HistorySummary[]>([]);

  async function fetchHistory() {
    try {
      const res = await fetch("/api/history");
      if (res.ok) {
        const data: HistorySummary[] = await res.json();
        setHistory(data);
      }
    } catch {
      // Backend might still be starting
    }
  }

  useEffect(() => {
    fetchHistory();
  }, []);

  async function runVerification(name: string, url: string) {
    if (!name.trim() || !url.trim()) {
      setError("Please enter both the company name and website URL.");
      return;
    }

    setLoading(true);
    setError(null);

    try {
      const res = await fetch("/api/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          company_name: name.trim(),
          website_url: url.trim(),
        }),
      });

      if (!res.ok) {
        const errBody = await res.json().catch(() => ({}));
        throw new Error(errBody.detail || `Verification failed (HTTP ${res.status})`);
      }

      const data: VerificationResponse = await res.json();
      setReport(data);
      fetchHistory();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to verify company. Make sure the backend server is running."
      );
    } finally {
      setLoading(false);
    }
  }

  async function loadHistoryReport(id: number) {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`/api/history/${id}`);
      if (!res.ok) throw new Error("Unable to load saved report.");
      const data: VerificationResponse = await res.json();
      setReport(data);
      setCompanyName(data.company_name);
      setWebsiteUrl(data.website_url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load report.");
    } finally {
      setLoading(false);
    }
  }

  async function removeHistoryItem(id: number) {
    setHistory((prev) => prev.filter((item) => item.id !== id));
    try {
      await fetch(`/api/history/${id}`, { method: "DELETE" });
      fetchHistory();
    } catch {
      // Ignore network errors on dismiss
    }
  }

  function downloadJsonReport() {
    if (!report) return;
    const blob = new Blob([JSON.stringify(report, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${report.company_name.toLowerCase().replace(/\s+/g, "-")}-interniq-report.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6 lg:px-8">
      {/* Header */}
      <header className="mb-8 flex flex-wrap items-center justify-between gap-4 border-b border-slate-200/80 pb-5">
        <div className="flex items-center gap-3.5">
          <div className="flex h-11 w-11 items-center justify-center rounded-2xl bg-gradient-to-br from-teal-600 to-emerald-600 shadow-md shadow-teal-600/20">
            <ShieldCheck className="h-6 w-6 text-white" />
          </div>
          <div>
            <h1 className="text-2xl font-extrabold tracking-tight text-slate-900">
              InternIQ
            </h1>
            <p className="text-xs font-medium text-slate-500">
              In-App Internship &amp; Company Legitimacy Verification Engine
            </p>
          </div>
        </div>

        {report && (
          <div className="no-print flex items-center gap-2">
            <button
              type="button"
              onClick={downloadJsonReport}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-sm transition hover:bg-slate-50"
            >
              <Download className="h-3.5 w-3.5" />
              Export JSON
            </button>
            <button
              type="button"
              onClick={() => window.print()}
              className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 shadow-sm transition hover:bg-slate-50"
            >
              <Printer className="h-3.5 w-3.5" />
              Print / PDF
            </button>
          </div>
        )}
      </header>

      {/* Search Form */}
      <section className="no-print mb-6 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            runVerification(companyName, websiteUrl);
          }}
          className="grid grid-cols-1 gap-4 md:grid-cols-12"
        >
          <div className="md:col-span-5">
            <label
              htmlFor="company-name"
              className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-500"
            >
              Company Name
            </label>
            <input
              id="company-name"
              type="text"
              placeholder="e.g. Zoho Corporation"
              value={companyName}
              onChange={(e) => setCompanyName(e.target.value)}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-900 placeholder-slate-400 outline-none transition focus:border-teal-500 focus:bg-white focus:ring-4 focus:ring-teal-500/10"
            />
          </div>

          <div className="md:col-span-5">
            <label
              htmlFor="website-url"
              className="mb-1.5 block text-xs font-semibold uppercase tracking-wider text-slate-500"
            >
              Company Website Link
            </label>
            <input
              id="website-url"
              type="text"
              placeholder="e.g. https://www.zoho.com"
              value={websiteUrl}
              onChange={(e) => setWebsiteUrl(e.target.value)}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 text-sm text-slate-900 placeholder-slate-400 outline-none transition focus:border-teal-500 focus:bg-white focus:ring-4 focus:ring-teal-500/10"
            />
          </div>

          <div className="flex items-end md:col-span-2">
            <button
              type="submit"
              disabled={loading}
              className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-teal-600 to-emerald-600 px-4 py-3 text-sm font-semibold text-white shadow-md shadow-teal-600/20 transition hover:from-teal-700 hover:to-emerald-700 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Checking...
                </>
              ) : (
                <>
                  <Search className="h-4 w-4" />
                  Verify
                </>
              )}
            </button>
          </div>
        </form>

        <div className="mt-4 flex flex-wrap items-center gap-2 text-xs text-slate-500">
          <span className="font-medium">Quick test:</span>
          {SAMPLE_COMPANIES.map((sample) => (
            <button
              key={sample.name}
              type="button"
              disabled={loading}
              onClick={() => {
                setCompanyName(sample.name);
                setWebsiteUrl(sample.url);
                runVerification(sample.name, sample.url);
              }}
              className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 font-medium text-slate-700 transition hover:border-teal-300 hover:bg-teal-50 hover:text-teal-800"
            >
              {sample.name}
            </button>
          ))}
        </div>

        {error && (
          <div className="mt-4 rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
            {error}
          </div>
        )}
      </section>

      {/* Optional Offer Letter & Certificate Verification */}
      <DocumentVerifierCard />

      {/* Main Content */}
      {loading && (
        <div className="mb-8 rounded-2xl border border-teal-200 bg-teal-50/70 p-6 text-center">
          <Loader2 className="mx-auto mb-3 h-7 w-7 animate-spin text-teal-600" />
          <p className="text-sm font-medium text-teal-900">
            Fetching domain RDAP, SSL certificate, DNS records, website metadata,
            physical office coordinates, LinkedIn, reviews &amp; MCA/MSME records...
          </p>
        </div>
      )}

      {report ? (
        <div className="space-y-6">
          <TrustScoreGauge
            score={report.trust_score}
            verdict={report.verdict}
            summary={report.summary}
            companyName={report.company_name}
            websiteUrl={report.website_url}
            checkedAt={report.checked_at}
          />
          <VerificationCards data={report} />
        </div>
      ) : (
        !loading && (
          <div className="rounded-2xl border border-dashed border-slate-300 bg-white/70 p-10 text-center">
            <ShieldCheck className="mx-auto mb-3 h-10 w-10 text-teal-600/60" />
            <h2 className="text-lg font-semibold text-slate-900">
              Enter a Company Name &amp; Website Link
            </h2>
            <p className="mx-auto mt-1 max-w-xl text-sm text-slate-500">
              InternIQ automatically inspects domain age, SSL security, corporate
              registration (CIN/MCA &amp; MSME/GST), LinkedIn presence, physical
              office address, employee reviews, and internship scam signals directly on this page.
            </p>
          </div>
        )
      )}

      {/* Recent History */}
      {history.length > 0 && (
        <section className="no-print mt-10 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-slate-900">
            <History className="h-4 w-4 text-teal-600" />
            Recent Verifications
          </div>
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
            {history.slice(0, 4).map((item) => (
              <div
                key={item.id}
                className="group relative flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50/70 p-3 pr-8 text-left transition hover:border-teal-300 hover:bg-white"
              >
                <button
                  type="button"
                  onClick={() => loadHistoryReport(item.id)}
                  className="flex min-w-0 flex-1 items-center justify-between gap-2 text-left"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-slate-900">
                      {item.company_name}
                    </p>
                    <p className="truncate text-xs text-slate-500">
                      {item.website_url}
                    </p>
                  </div>
                  <span
                    className={`shrink-0 rounded-lg px-2 py-1 font-mono text-xs font-bold ${
                      item.trust_score >= 75
                        ? "bg-emerald-50 text-emerald-700"
                        : item.trust_score >= 45
                        ? "bg-amber-50 text-amber-700"
                        : "bg-rose-50 text-rose-700"
                    }`}
                  >
                    {item.trust_score}/100
                  </span>
                </button>
                <button
                  type="button"
                  onClick={() => removeHistoryItem(item.id)}
                  aria-label={`Remove ${item.company_name} from recent searches`}
                  title="Remove from recent"
                  className="absolute right-2 top-2 rounded-md p-1 text-slate-400 transition hover:bg-slate-200/70 hover:text-slate-700"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </section>
      )}
    </main>
  );
}
