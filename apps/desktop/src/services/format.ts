import type { Measurement } from "../types/api";

export function formatBytes(n: unknown, lang: "fr" | "en" = "fr"): string {
  if (typeof n !== "number" || !Number.isFinite(n)) return "—";
  const units = lang === "fr" ? ["o", "Ko", "Mo", "Go", "To", "Po"] : ["B", "KB", "MB", "GB", "TB", "PB"];
  let v = n;
  let i = 0;
  while (Math.abs(v) >= 1024 && i < units.length - 1) {
    v /= 1024;
    i++;
  }
  return `${v.toLocaleString(lang, { maximumFractionDigits: i === 0 ? 0 : 1 })} ${units[i]}`;
}

const UNIT_LABEL: Record<string, string> = { degC: "°C", "%": "%", RPM: "tr/min", ms: "ms", MHz: "MHz", s: "s", h: "h", ratio: "×" };

export function formatValue(value: unknown, unit: string | null | undefined, lang: "fr" | "en" = "fr"): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "boolean") return lang === "fr" ? (value ? "oui" : "non") : value ? "yes" : "no";
  if (unit === "bytes") return formatBytes(value, lang);
  if (typeof value === "number") {
    const s = value.toLocaleString(lang, { maximumFractionDigits: 1 });
    if (!unit || unit === "count" || unit === "boolean") return s;
    return `${s} ${UNIT_LABEL[unit] ?? unit}`;
  }
  return String(value);
}

export function formatDate(iso: string | null | undefined, lang: "fr" | "en" = "fr"): string {
  if (!iso) return "—";
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`);
  return d.toLocaleString(lang === "fr" ? "fr-FR" : "en-GB", { dateStyle: "medium", timeStyle: "short" });
}

export function pick(ms: Measurement[] | undefined, metric: string, component?: string): Measurement | undefined {
  return ms?.find((m) => m.metric === metric && (component === undefined || m.component === component));
}

export function pickAll(ms: Measurement[] | undefined, metric: string): Measurement[] {
  return ms?.filter((m) => m.metric === metric) ?? [];
}

export const STATUS_LABEL: Record<string, { fr: string; en: string }> = {
  ok: { fr: "mesuré", en: "measured" },
  unavailable: { fr: "non exposé", en: "not exposed" },
  permission_denied: { fr: "droits insuffisants", en: "permission denied" },
  timeout: { fr: "délai dépassé", en: "timeout" },
  error: { fr: "erreur", en: "error" },
};
