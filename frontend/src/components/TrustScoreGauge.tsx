"use client";

import { ExternalLink, ShieldAlert, ShieldCheck, ShieldQuestion } from "lucide-react";

interface TrustScoreGaugeProps {
  score: number;
  verdict: "Likely Genuine" | "Moderate Risk" | "High Risk";
  summary: string;
  companyName: string;
  websiteUrl: string;
  checkedAt: string;
}

export function TrustScoreGauge({
  score,
  verdict,
  summary,
  companyName,
  websiteUrl,
  checkedAt,
}: TrustScoreGaugeProps) {
  const radius = 52;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (score / 100) * circumference;

  const palette =
    verdict === "Likely Genuine"
      ? {
          ring: "#059669",
          bg: "from-emerald-50/90 via-white to-teal-50/40",
          border: "border-emerald-200",
          badge: "bg-emerald-50 text-emerald-700 border-emerald-200",
          Icon: ShieldCheck,
        }
      : verdict === "Moderate Risk"
      ? {
          ring: "#d97706",
          bg: "from-amber-50/90 via-white to-orange-50/30",
          border: "border-amber-200",
          badge: "bg-amber-50 text-amber-700 border-amber-200",
          Icon: ShieldQuestion,
        }
      : {
          ring: "#dc2626",
          bg: "from-rose-50/90 via-white to-red-50/30",
          border: "border-rose-200",
          badge: "bg-rose-50 text-rose-700 border-rose-200",
          Icon: ShieldAlert,
        };

  const { Icon } = palette;
  const hrefUrl = websiteUrl.startsWith("http") ? websiteUrl : `https://${websiteUrl}`;

  return (
    <div
      className={`rounded-2xl border ${palette.border} bg-gradient-to-br ${palette.bg} p-6 shadow-sm`}
    >
      <div className="flex flex-col gap-6 md:flex-row md:items-center md:justify-between">
        <div className="flex flex-col gap-5 sm:flex-row sm:items-center">
          <div className="relative flex h-32 w-32 shrink-0 items-center justify-center rounded-2xl bg-white p-2 shadow-sm ring-1 ring-slate-200/70">
            <svg className="h-28 w-28 -rotate-90" viewBox="0 0 128 128">
              <circle
                cx="64"
                cy="64"
                r={radius}
                stroke="#e2e8f0"
                strokeWidth="10"
                fill="none"
              />
              <circle
                cx="64"
                cy="64"
                r={radius}
                stroke={palette.ring}
                strokeWidth="10"
                strokeLinecap="round"
                fill="none"
                strokeDasharray={circumference}
                strokeDashoffset={offset}
                className="transition-all duration-700 ease-out"
              />
            </svg>
            <div className="absolute flex flex-col items-center text-center">
              <span className="text-3xl font-extrabold tracking-tight text-slate-900">
                {score}
              </span>
              <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                / 100
              </span>
            </div>
          </div>

          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="text-2xl font-bold tracking-tight text-slate-900">
                {companyName}
              </h2>
              <span
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold ${palette.badge}`}
              >
                <Icon className="h-3.5 w-3.5" />
                {verdict}
              </span>
            </div>

            <a
              href={hrefUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 font-mono text-sm font-medium text-teal-700 underline-offset-2 transition-colors hover:text-teal-900 hover:underline"
            >
              {websiteUrl}
              <ExternalLink className="h-3.5 w-3.5 shrink-0" />
            </a>

            <p className="max-w-2xl text-sm leading-relaxed text-slate-600">
              {summary}
            </p>
            <p className="text-xs text-slate-400">
              Verified at {new Date(checkedAt).toLocaleString()}
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
