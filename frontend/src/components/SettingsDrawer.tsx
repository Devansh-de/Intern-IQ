"use client";

import { useEffect, useState } from "react";
import {
  CheckCircle2,
  ExternalLink,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  Save,
  Trash2,
  X,
} from "lucide-react";

interface SettingItem {
  key: string;
  label: string;
  description: string;
  url: string;
  configured: boolean;
  masked_value: string;
}

interface SettingsDrawerProps {
  open: boolean;
  onClose: () => void;
}

export function SettingsDrawer({ open, onClose }: SettingsDrawerProps) {
  const [items, setItems] = useState<SettingItem[]>([]);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [revealed, setRevealed] = useState<Record<string, boolean>>({});
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedMessage, setSavedMessage] = useState<string | null>(null);

  async function loadSettings() {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/settings");
      if (!res.ok) {
        throw new Error(`Failed to load settings (HTTP ${res.status})`);
      }
      const data: SettingItem[] = await res.json();
      setItems(data);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not load API key settings."
      );
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (open) {
      setSavedMessage(null);
      setDrafts({});
      loadSettings();
    }
  }, [open]);

  async function handleSave(e: React.FormEvent) {
    e.preventDefault();
    const keysToSend = Object.entries(drafts)
      .filter(([, value]) => value.trim().length > 0)
      .map(([key, value]) => ({ key, value: value.trim() }));

    if (keysToSend.length === 0) {
      setError("Enter at least one API key value before saving.");
      return;
    }

    setSaving(true);
    setError(null);
    setSavedMessage(null);
    try {
      const res = await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ keys: keysToSend }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.detail || `Save failed (HTTP ${res.status})`);
      }
      setDrafts({});
      setSavedMessage(
        "Keys saved — next verification will use live enrichment."
      );
      await loadSettings();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save settings.");
    } finally {
      setSaving(false);
    }
  }

  async function handleClearKey(key: string) {
    setSaving(true);
    setError(null);
    setSavedMessage(null);
    try {
      const res = await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ keys: [{ key, value: "" }] }),
      });
      if (!res.ok) {
        throw new Error(`Failed to clear ${key}`);
      }
      setSavedMessage(`${key} cleared.`);
      await loadSettings();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to clear key.");
    } finally {
      setSaving(false);
    }
  }

  if (!open) return null;

  return (
    <div className="no-print fixed inset-0 z-50 flex justify-end bg-slate-950/75 backdrop-blur-sm">
      <div className="flex h-full w-full max-w-lg flex-col border-l border-slate-800 bg-slate-900 shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-800 px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-500/15 text-indigo-400">
              <KeyRound className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-base font-semibold text-white">
                API Key Settings
              </h2>
              <p className="text-xs text-slate-400">
                Optional keys for live LinkedIn, Places & MCA/MSME enrichment
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close settings"
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-800 hover:text-white"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Body */}
        <form
          onSubmit={handleSave}
          className="flex flex-1 flex-col overflow-hidden"
        >
          <div className="flex-1 space-y-4 overflow-y-auto px-6 py-5">
            {savedMessage && (
              <div className="flex items-center gap-2 rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3 text-xs text-emerald-200">
                <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                <span>{savedMessage}</span>
              </div>
            )}

            {error && (
              <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-200">
                {error}
              </div>
            )}

            {loading && items.length === 0 ? (
              <div className="flex items-center justify-center py-12 text-slate-400">
                <Loader2 className="mr-2 h-5 w-5 animate-spin" />
                <span className="text-sm">Loading settings...</span>
              </div>
            ) : (
              items.map((item) => {
                const isRevealed = Boolean(revealed[item.key]);
                return (
                  <div
                    key={item.key}
                    className="rounded-xl border border-slate-800 bg-slate-950/70 p-4"
                  >
                    <div className="mb-1.5 flex items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <label
                            htmlFor={`setting-${item.key}`}
                            className="text-sm font-semibold text-white"
                          >
                            {item.label}
                          </label>
                          <span
                            className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${
                              item.configured
                                ? "bg-emerald-500/15 text-emerald-300"
                                : "bg-slate-800 text-slate-400"
                            }`}
                          >
                            {item.configured ? "Configured" : "Not Set"}
                          </span>
                        </div>
                        <p className="mt-0.5 font-mono text-[11px] text-slate-500">
                          {item.key}
                        </p>
                      </div>
                      <a
                        href={item.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex shrink-0 items-center gap-1 text-xs text-indigo-400 hover:text-indigo-300"
                      >
                        Get key
                        <ExternalLink className="h-3 w-3" />
                      </a>
                    </div>

                    <p className="mb-3 text-xs text-slate-400">
                      {item.description}
                    </p>

                    <div className="flex items-center gap-2">
                      <div className="relative flex-1">
                        <input
                          id={`setting-${item.key}`}
                          type={isRevealed ? "text" : "password"}
                          value={drafts[item.key] ?? ""}
                          onChange={(e) =>
                            setDrafts((prev) => ({
                              ...prev,
                              [item.key]: e.target.value,
                            }))
                          }
                          placeholder={
                            item.configured
                              ? item.masked_value
                              : `Enter ${item.key}...`
                          }
                          className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 pr-9 font-mono text-xs text-white placeholder-slate-500 outline-none transition focus:border-indigo-500"
                        />
                        <button
                          type="button"
                          onClick={() =>
                            setRevealed((prev) => ({
                              ...prev,
                              [item.key]: !prev[item.key],
                            }))
                          }
                          aria-label={isRevealed ? "Hide key" : "Show key"}
                          className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-200"
                        >
                          {isRevealed ? (
                            <EyeOff className="h-3.5 w-3.5" />
                          ) : (
                            <Eye className="h-3.5 w-3.5" />
                          )}
                        </button>
                      </div>

                      {item.configured && (
                        <button
                          type="button"
                          disabled={saving}
                          onClick={() => handleClearKey(item.key)}
                          title={`Clear ${item.key}`}
                          className="rounded-lg border border-slate-700 bg-slate-900 p-2 text-slate-400 transition hover:border-rose-500/40 hover:text-rose-300 disabled:opacity-50"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {/* Footer */}
          <div className="flex items-center justify-between border-t border-slate-800 px-6 py-4">
            <p className="text-[11px] text-slate-500">
              Saved locally to <code className="text-slate-300">backend/.env</code>
            </p>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={onClose}
                className="rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-medium text-slate-300 transition hover:bg-slate-800"
              >
                Close
              </button>
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50"
              >
                {saving ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    Saving...
                  </>
                ) : (
                  <>
                    <Save className="h-3.5 w-3.5" />
                    Save Keys
                  </>
                )}
              </button>
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
