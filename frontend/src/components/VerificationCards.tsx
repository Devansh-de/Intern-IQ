"use client";

import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  Cpu,
  ExternalLink,
  FileBadge2,
  Globe,
  Linkedin,
  MapPin,
  MessageSquareQuote,
  Sparkles,
} from "lucide-react";
import type { VerificationResponse } from "@/types/verification";

function StatusPill({
  label,
  tone,
}: {
  label: string;
  tone: "good" | "warn" | "bad" | "neutral";
}) {
  const styles = {
    good: "bg-emerald-50 text-emerald-700 border-emerald-200",
    warn: "bg-amber-50 text-amber-700 border-amber-200",
    bad: "bg-rose-50 text-rose-700 border-rose-200",
    neutral: "bg-slate-100 text-slate-700 border-slate-200",
  }[tone];

  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${styles}`}
    >
      {label}
    </span>
  );
}

function DataRow({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: string | null | undefined;
  mono?: boolean;
}) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-slate-100 py-2 text-sm last:border-none">
      <span className="shrink-0 text-slate-500">{label}</span>
      <span
        className={`text-right text-slate-900 ${
          mono ? "font-mono text-xs break-all" : ""
        }`}
      >
        {value || "Not available"}
      </span>
    </div>
  );
}

export function VerificationCards({ data }: { data: VerificationResponse }) {
  const {
    registry_report: reg,
    domain_report: dom,
    office_report: off,
    linkedin_report: li,
    website_report: web,
    score_factors: factors,
  } = data;

  // Merge: prefer registry data, fall back to what was extracted directly from website
  const displayCin = reg.cin || web.extracted_cin;
  const displayGstin = reg.gstin || web.extracted_gstin;
  const displayUdyam = reg.msme_udyam_id || web.extracted_udyam;
  const cinFromSiteOnly = !reg.cin && !!web.extracted_cin;
  const gstFromSiteOnly = !reg.gstin && !!web.extracted_gstin;

  const osmEmbedUrl =
    off.latitude !== null && off.longitude !== null
      ? `https://www.openstreetmap.org/export/embed.html?bbox=${off.longitude - 0.012}%2C${off.latitude - 0.01}%2C${off.longitude + 0.012}%2C${off.latitude + 0.01}&layer=mapnik&marker=${off.latitude}%2C${off.longitude}`
      : null;

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* 1. MCA / CIN & License Registration */}
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <div className="rounded-lg bg-teal-50 p-2 text-teal-700">
                <Building2 className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-base font-semibold text-slate-900">
                  MCA / CIN & License Status
                </h3>
                <p className="text-xs text-slate-500">
                  Source: {reg.source.replaceAll("_", " ")}
                </p>
              </div>
            </div>
            <StatusPill
              label={reg.license_status}
              tone={
                reg.license_status === "Active"
                  ? "good"
                  : reg.license_status === "Expired" ||
                    reg.license_status === "Inactive"
                  ? "bad"
                  : "warn"
              }
            />
          </div>

          <div className="space-y-0.5">
            <DataRow label="CIN Number" value={displayCin} mono />
            {cinFromSiteOnly && (
              <p className="text-[11px] text-amber-700 pb-1">⚠ CIN extracted from website — not yet live-verified against MCA registry</p>
            )}
            <DataRow label="MCA Company Status" value={reg.company_status || (cinFromSiteOnly ? "Extracted (live check needed)" : null)} />
            <DataRow label="Incorporation Date" value={reg.incorporation_date} />
            <DataRow label="Company Class" value={reg.company_class} />
            <DataRow
              label="Directors"
              value={reg.directors.length > 0 ? reg.directors.join(", ") : null}
            />
            <DataRow label="Registered Address" value={reg.registered_address} />
          </div>

          {reg.notes.length > 0 && (
            <div className="mt-3 rounded-lg bg-slate-50 p-3 text-xs text-slate-500">
              {reg.notes.map((note, idx) => (
                <p key={idx}>{note}</p>
              ))}
            </div>
          )}
        </section>

        {/* 2. MSME / Udyam & GST */}
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <div className="rounded-lg bg-cyan-50 p-2 text-cyan-700">
                <FileBadge2 className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-base font-semibold text-slate-900">
                  MSME / Udyam & GST Verification
                </h3>
                <p className="text-xs text-slate-500">
                  Tax & small-enterprise registration records
                </p>
              </div>
            </div>
            <StatusPill
              label={`MSME: ${reg.msme_status}`}
              tone={
                reg.msme_status === "Registered"
                  ? "good"
                  : reg.msme_status === "Expired"
                  ? "bad"
                  : "neutral"
              }
            />
          </div>

          <div className="space-y-0.5">
            <DataRow
              label="MSME Udyam ID"
              value={
                displayUdyam ||
                (reg.company_class?.toLowerCase() === "public" ||
                (displayCin && displayCin.includes("PLC"))
                  ? "N/A (Large Public Enterprise)"
                  : null)
              }
              mono={Boolean(displayUdyam)}
            />
            <DataRow
              label="MSME Status"
              value={
                (reg.msme_status === "Not Found" || reg.msme_status === "Unverified") &&
                (reg.company_class?.toLowerCase() === "public" ||
                  (displayCin && displayCin.includes("PLC")))
                  ? "Not Applicable (Large Public Company)"
                  : reg.msme_status
              }
            />
            <DataRow label="GSTIN" value={displayGstin} mono />
            {gstFromSiteOnly && (
              <p className="text-[11px] text-amber-700 pb-1">⚠ GSTIN extracted from website — format valid, not live-verified with GST portal</p>
            )}
            <DataRow label="GST Status" value={reg.gst_status} />
            <DataRow
              label="Verification Source"
              value={
                reg.source === "data_gov_in_api"
                  ? "🏛️ Official data.gov.in MCA API"
                  : reg.is_live_registry_verified
                  ? "✅ Live KYB API (Government Registry)"
                  : reg.source === "local_mca_seed_dataset"
                  ? "📋 Local MCA Seed Dataset"
                  : reg.source === "serper_public_registry" || reg.source === "tavily_public_registry"
                  ? "🔎 Public Registry Search (ZaubaCorp / Tofler)"
                  : reg.source === "ai_enriched"
                  ? "🤖 AI Public Record Enrichment"
                  : reg.source === "website_extracted_only"
                  ? "🔍 Extracted from Company Website"
                  : "⚠ Not Configured"
              }
            />
          </div>
        </section>

        {/* 3. Domain & SSL Validity */}
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <div className="rounded-lg bg-emerald-50 p-2 text-emerald-700">
                <Globe className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-base font-semibold text-slate-900">
                  Domain, SSL & Email Security
                </h3>
                <p className="text-xs text-slate-500">
                  RDAP registration, TLS certificate & DNS auth
                </p>
              </div>
            </div>
            <StatusPill
              label={dom.ssl_valid ? "SSL Valid" : "SSL Missing/Invalid"}
              tone={dom.ssl_valid ? "good" : "bad"}
            />
          </div>

          <div className="space-y-0.5">
            <DataRow label="Domain" value={dom.domain} mono />
            <DataRow
              label="Reachability"
              value={
                dom.is_reachable
                  ? `Online (HTTP ${dom.http_status})`
                  : "Unreachable"
              }
            />
            <DataRow
              label="Domain Age"
              value={
                dom.domain_age_days !== null
                  ? `${dom.domain_age_days} days (${(dom.domain_age_days / 365).toFixed(1)} yrs)`
                  : null
              }
            />
            <DataRow label="Registered On" value={dom.created_date} />
            <DataRow label="Domain Expires" value={dom.expiry_date} />
            <DataRow label="Registrar" value={dom.registrar} />
            <DataRow
              label="SSL Issuer / Expiry"
              value={
                dom.ssl_valid
                  ? `${dom.ssl_issuer || "Trusted CA"} (until ${dom.ssl_expiry || "N/A"})`
                  : "None"
              }
            />
            <DataRow
              label="Email DNS (MX / SPF / DMARC)"
              value={`MX: ${dom.has_mx_records ? "Yes" : "No"} | SPF: ${
                dom.has_spf_record ? "Yes" : "No"
              } | DMARC: ${dom.has_dmarc_record ? "Yes" : "No"}`}
            />
          </div>
        </section>

        {/* 4. LinkedIn Company Presence */}
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-4 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <div className="rounded-lg bg-sky-50 p-2 text-sky-700">
                <Linkedin className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-base font-semibold text-slate-900">
                  LinkedIn Account Details
                </h3>
                <p className="text-xs text-slate-500">
                  Source: {li.source.replaceAll("_", " ")}
                </p>
              </div>
            </div>
            <StatusPill
              label={
                li.is_verified
                  ? li.website_match
                    ? "Verified Match"
                    : "Discovered"
                  : "Not Found"
              }
              tone={
                li.is_verified
                  ? li.website_match
                    ? "good"
                    : "warn"
                  : "bad"
              }
            />
          </div>

          <div className="space-y-0.5">
            <DataRow label="Profile Title" value={li.company_title} />
            {/* Clickable LinkedIn profile link */}
            <div className="flex items-start justify-between gap-4 border-b border-slate-100 py-2 text-sm last:border-none">
              <span className="shrink-0 text-slate-500">Profile URL</span>
              {li.profile_url ? (
                <a
                  href={li.profile_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-right font-mono text-xs text-sky-700 underline-offset-2 hover:text-sky-100 hover:underline break-all transition-colors"
                >
                  {li.profile_url}
                  <ExternalLink className="h-3 w-3 shrink-0 ml-1" />
                </a>
              ) : (
                <span className="text-right text-slate-900 text-sm">Not available</span>
              )}
            </div>
            <DataRow label="Industry" value={li.industry} />
            <DataRow label="Size / Followers" value={li.followers_or_size} />
            <DataRow
              label="Website Match"
              value={li.website_match ? "Confirmed match" : "Unconfirmed"}
            />
          </div>

          {li.summary && (
            <p className="mt-3 rounded-lg bg-slate-50 p-3 text-xs leading-relaxed text-slate-600">
              {li.summary}
            </p>
          )}
          {li.notes.length > 0 && (
            <div className="mt-2 space-y-1 text-xs text-slate-500">
              {li.notes.map((note, idx) => (
                <p key={idx}>{note}</p>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* 5. Physical Office Verification + Embedded Map */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className="rounded-lg bg-amber-50 p-2 text-amber-700">
              <MapPin className="h-5 w-5" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-slate-900">
                Physical Office Verification
              </h3>
              <p className="text-xs text-slate-500">
                Extracted from company pages and geocoded via {off.source.replaceAll("_", " ")}
              </p>
            </div>
          </div>
          <StatusPill
            label={
              off.is_verified
                ? `Verified (${off.confidence} confidence)`
                : "Not Verified"
            }
            tone={off.is_verified ? "good" : off.raw_address ? "warn" : "bad"}
          />
        </div>

        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <div className="space-y-0.5">
            <DataRow label="Extracted Address" value={off.raw_address} />
            <DataRow label="Geocoded Location" value={off.verified_address} />
            <DataRow
              label="City / State / Country"
              value={
                [off.city, off.state, off.country].filter(Boolean).join(", ") ||
                null
              }
            />
            <DataRow
              label="Coordinates"
              value={
                off.latitude !== null && off.longitude !== null
                  ? `${off.latitude.toFixed(5)}, ${off.longitude.toFixed(5)}`
                  : null
              }
              mono
            />
            {off.all_addresses && off.all_addresses.length > 1 && (
              <div className="pt-2">
                <p className="mb-1 text-xs font-medium text-slate-500">
                  All Discovered Addresses ({off.all_addresses.length})
                </p>
                <ul className="space-y-1 rounded-lg bg-slate-50 p-2.5 text-xs text-slate-700">
                  {off.all_addresses.map((addr, idx) => (
                    <li key={idx} className="leading-relaxed">
                      • {addr}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {off.notes.length > 0 && (
              <div className="mt-3 rounded-lg bg-slate-50 p-3 text-xs text-slate-500">
                {off.notes.map((n, idx) => (
                  <p key={idx}>{n}</p>
                ))}
              </div>
            )}
          </div>

          <div className="overflow-hidden rounded-xl border border-slate-200 bg-slate-50">
            {osmEmbedUrl ? (
              <iframe
                title="Verified Physical Office Map"
                src={osmEmbedUrl}
                className="h-56 w-full border-0"
                loading="lazy"
              />
            ) : (
              <div className="flex h-56 items-center justify-center p-4 text-center text-xs text-slate-500">
                No mappable coordinates could be resolved for this company&apos;s address.
              </div>
            )}
          </div>
        </div>
      </section>

      {/* 6. Website Content & Scam Audit */}
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="mb-4 flex items-center gap-2.5">
          <div className="rounded-lg bg-rose-50 p-2 text-rose-700">
            <AlertTriangle className="h-5 w-5" />
          </div>
          <div>
            <h3 className="text-base font-semibold text-slate-900">
              Website Content & Scam Audit
            </h3>
            <p className="text-xs text-slate-500">
              Scanned {web.pages_scanned.length} page(s) from company site
            </p>
          </div>
        </div>

        {web.red_flags.length > 0 ? (
          <div className="mb-4 space-y-2 rounded-xl border border-rose-200 bg-rose-50 p-3.5">
            <p className="text-xs font-semibold uppercase tracking-wider text-rose-700">
              Detected Red Flags
            </p>
            <ul className="list-disc space-y-1 pl-4 text-sm text-rose-800">
              {web.red_flags.map((flag, i) => (
                <li key={i}>{flag}</li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="mb-4 rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">
            No upfront-fee or recruitment scam keywords detected on scanned pages.
          </div>
        )}

        <div className="space-y-0.5">
          <DataRow label="Site Title" value={web.title} />
          <DataRow
            label="Official Emails"
            value={
              web.official_domain_emails.length > 0
                ? web.official_domain_emails.join(", ")
                : null
            }
            mono
          />
          <DataRow
            label="Free Webmail Emails"
            value={
              web.free_webmail_emails.length > 0
                ? web.free_webmail_emails.join(", ")
                : null
            }
            mono
          />
          <DataRow
            label="Phones"
            value={web.phones.length > 0 ? web.phones.join(", ") : null}
            mono
          />
          <DataRow
            label="Compliance Pages"
            value={`Privacy Policy: ${
              web.has_privacy_policy ? "Yes" : "No"
            } | Terms: ${web.has_terms_of_service ? "Yes" : "No"}`}
          />
        </div>
      </section>

      {/* 6B. Employee & Intern Reviews (NLP Sentiment) + ML Scam Detector */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {data.review_report && (
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <div className="rounded-lg bg-sky-50 p-2 text-sky-700">
                  <MessageSquareQuote className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="text-base font-semibold text-slate-900">
                    Reviews &amp; NLP Sentiment
                  </h3>
                  <p className="text-xs text-slate-500">
                    Glassdoor, AmbitionBox, Indeed &amp; Google Reviews
                  </p>
                </div>
              </div>
              <StatusPill
                label={
                  data.review_report.status === "analyzed"
                    ? `${data.review_report.overall_sentiment}${
                        data.review_report.average_rating
                          ? ` (${data.review_report.average_rating}/5)`
                          : ""
                      }`
                    : "No Public Reviews"
                }
                tone={
                  data.review_report.overall_sentiment === "Positive"
                    ? "good"
                    : data.review_report.overall_sentiment === "Scam Warning" ||
                      data.review_report.overall_sentiment === "Negative"
                    ? "bad"
                    : data.review_report.status === "analyzed"
                    ? "warn"
                    : "neutral"
                }
              />
            </div>

            {data.review_report.status === "analyzed" ? (
              <div className="space-y-3">
                <div className="grid grid-cols-3 gap-2 text-center text-xs">
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-2 text-emerald-700">
                    Positive: {data.review_report.positive_count}
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-2 text-slate-600">
                    Neutral: {data.review_report.neutral_count}
                  </div>
                  <div className="rounded-lg border border-rose-200 bg-rose-50 p-2 text-rose-700">
                    Negative: {data.review_report.negative_count}
                  </div>
                </div>

                {data.review_report.scam_keywords_found.length > 0 && (
                  <div className="rounded-lg border border-rose-200 bg-rose-50 p-2.5 text-xs text-rose-800">
                    Scam terms in reviews:{" "}
                    {data.review_report.scam_keywords_found.join(", ")}
                  </div>
                )}

                <div className="max-h-56 space-y-2 overflow-y-auto pr-1">
                  {data.review_report.reviews.map((rev, idx) => (
                    <div
                      key={idx}
                      className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs"
                    >
                      <div className="mb-1 flex items-center justify-between gap-2">
                        <span className="font-semibold text-teal-700">
                          {rev.platform}
                          {rev.rating ? ` • ${rev.rating}/5` : ""}
                        </span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                            rev.sentiment === "Positive"
                              ? "bg-emerald-50 text-emerald-700"
                              : rev.sentiment === "Negative"
                              ? "bg-rose-50 text-rose-700"
                              : "bg-slate-100 text-slate-600"
                          }`}
                        >
                          {rev.sentiment}
                        </span>
                      </div>
                      <p className="text-slate-600">{rev.snippet}</p>
                      {rev.url && (
                        <a
                          href={rev.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="mt-1 inline-flex items-center gap-1 text-[11px] text-teal-700 hover:text-teal-700"
                        >
                          View source
                          <ExternalLink className="h-3 w-3" />
                        </a>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            ) : (
              <p className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-500">
                {data.review_report.notes[0] ||
                  "No review snippets found for this company."}
              </p>
            )}
          </section>
        )}

        {data.ml_scam_report && (
          <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <div className="rounded-lg bg-amber-50 p-2 text-amber-700">
                  <Cpu className="h-5 w-5" />
                </div>
                <div>
                  <h3 className="text-base font-semibold text-slate-900">
                    ML Scam Pattern Detector
                  </h3>
                  <p className="text-xs text-slate-500">
                    Random Forest &amp; XGBoost pattern classification
                  </p>
                </div>
              </div>
              <StatusPill
                label={data.ml_scam_report.risk_label}
                tone={
                  data.ml_scam_report.risk_label === "Low Scam Risk"
                    ? "good"
                    : data.ml_scam_report.risk_label === "Moderate Risk"
                    ? "warn"
                    : "bad"
                }
              />
            </div>

            <div className="mb-4 grid grid-cols-3 gap-2.5 text-center">
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] text-slate-500">Random Forest</p>
                <p className="mt-1 font-mono text-lg font-bold text-slate-900">
                  {data.ml_scam_report.random_forest_scam_prob}%
                </p>
                <p className="text-[10px] text-slate-500">scam probability</p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] text-slate-500">XGBoost</p>
                <p className="mt-1 font-mono text-lg font-bold text-slate-900">
                  {data.ml_scam_report.xgboost_scam_prob}%
                </p>
                <p className="text-[10px] text-slate-500">scam probability</p>
              </div>
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                <p className="text-[11px] text-slate-500">Combined</p>
                <p className="mt-1 font-mono text-lg font-bold text-teal-700">
                  {data.ml_scam_report.combined_scam_prob}%
                </p>
                <p className="text-[10px] text-slate-500">ensemble risk</p>
              </div>
            </div>

            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
              <p className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-slate-500">
                Top Model Signals
              </p>
              <ul className="space-y-1 text-xs text-slate-600">
                {data.ml_scam_report.top_signals.map((sig, idx) => (
                  <li key={idx}>• {sig}</li>
                ))}
              </ul>
            </div>
          </section>
        )}
      </div>

      {/* 7. AI Legitimacy Analyst */}
      {data.ai_report && (
        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2.5">
              <div className="rounded-lg bg-violet-50 p-2 text-violet-700">
                <Sparkles className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-base font-semibold text-slate-900">
                  AI Legitimacy Analyst
                </h3>
                <p className="text-xs text-slate-500">
                  {data.ai_report.provider
                    ? `Powered by ${data.ai_report.provider} (${data.ai_report.model})`
                    : "Supports Free Gemini, Free Groq, Local Ollama, OpenAI GPT & Claude"}
                </p>
              </div>
            </div>
            <StatusPill
              label={
                data.ai_report.status === "analyzed"
                  ? "AI Analyzed"
                  : data.ai_report.status === "error"
                  ? "AI Error"
                  : "Optional — Not Configured"
              }
              tone={
                data.ai_report.status === "analyzed"
                  ? "good"
                  : data.ai_report.status === "error"
                  ? "warn"
                  : "neutral"
              }
            />
          </div>

          {data.ai_report.status === "analyzed" ? (
            <div className="space-y-3">
              {data.ai_report.legitimacy_assessment && (
                <p className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 text-sm leading-relaxed text-slate-700">
                  {data.ai_report.legitimacy_assessment}
                </p>
              )}

              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <DataRow
                  label="Inferred Industry"
                  value={data.ai_report.inferred_industry}
                />
                <DataRow
                  label="Inferred Headquarters"
                  value={data.ai_report.inferred_headquarters}
                />
              </div>

              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {data.ai_report.positive_signals.length > 0 && (
                  <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-3">
                    <p className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-emerald-700">
                      Positive Signals
                    </p>
                    <ul className="space-y-1 text-xs text-slate-600">
                      {data.ai_report.positive_signals.map((sig, i) => (
                        <li key={i}>• {sig}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {data.ai_report.risk_signals.length > 0 && (
                  <div className="rounded-xl border border-rose-200 bg-rose-50/70 p-3">
                    <p className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-rose-700">
                      Risk Signals
                    </p>
                    <ul className="space-y-1 text-xs text-slate-600">
                      {data.ai_report.risk_signals.map((sig, i) => (
                        <li key={i}>• {sig}</li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>

              {data.ai_report.review_consensus && (
                <div className="rounded-xl border border-sky-200 bg-sky-50/70 p-3.5 text-xs leading-relaxed text-slate-700">
                  <p className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-sky-700">
                    Reviews &amp; Reputation Consensus
                  </p>
                  {data.ai_report.review_consensus}
                </div>
              )}

              {data.ai_report.verification_checklist &&
                data.ai_report.verification_checklist.length > 0 && (
                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-3">
                    <p className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-teal-700">
                      Before You Accept — Verification Checklist
                    </p>
                    <ul className="space-y-1 text-xs text-slate-600">
                      {data.ai_report.verification_checklist.map((step, i) => (
                        <li key={i}>✓ {step}</li>
                      ))}
                    </ul>
                  </div>
                )}

              {data.ai_report.recommendation_for_student && (
                <div className="rounded-xl border border-teal-200 bg-teal-50 p-3 text-xs text-teal-900">
                  <span className="font-semibold">Student Advice: </span>
                  {data.ai_report.recommendation_for_student}
                </div>
              )}
            </div>
          ) : (
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs text-slate-500">
              {data.ai_report.notes.map((note, idx) => (
                <p key={idx}>{note}</p>
              ))}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
