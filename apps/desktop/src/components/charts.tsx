// Graphiques SVG sans dépendance : tracés temps réel, jauges, grille des cœurs, anneau de santé.
import { useId, useState } from "react";

export type Vital = "cpu" | "mem" | "temp" | "net" | "disk" | "bat" | "io";

export const VITAL_VAR: Record<Vital, string> = {
  cpu: "var(--v-cpu)", mem: "var(--v-mem)", temp: "var(--v-temp)", net: "var(--v-net)",
  disk: "var(--v-disk)", bat: "var(--v-bat)", io: "var(--v-io)",
};

interface Series { values: (number | null)[]; color: string; label: string; fill?: boolean }

/** Tracé temps réel façon moniteur : aire en dégradé, grille, seuil optionnel, point de pouls sur la dernière valeur. */
export function Trace({
  series, height = 120, max, min = 0, threshold, format = (v) => v.toFixed(0), window = 90, grid = true, ariaLabel,
}: {
  series: Series[]; height?: number; max?: number; min?: number; threshold?: { value: number; label: string };
  format?: (v: number) => string; window?: number; grid?: boolean; ariaLabel: string;
}) {
  const id = useId().replace(/:/g, "");
  const [hover, setHover] = useState<number | null>(null);
  const W = 600;
  const H = height;
  const all = series.flatMap((s) => s.values.filter((v): v is number => v != null));
  const top = max ?? Math.max(1, ...all) * 1.15;
  const span = top - min || 1;
  const x = (i: number, n: number) => W - (n - 1 - i) * (W / (window - 1));
  const y = (v: number) => H - ((Math.min(Math.max(v, min), top) - min) / span) * (H - 6) - 3;

  const paths = series.map((s) => {
    const n = s.values.length;
    let d = "";
    let area = "";
    let started = false;
    let firstX = 0;
    let lastX = 0;
    s.values.forEach((v, i) => {
      if (v == null) return;
      const px = x(i, n);
      const py = y(v);
      if (!started) {
        d += `M${px},${py}`;
        area += `M${px},${H} L${px},${py}`;
        firstX = px;
        started = true;
      } else {
        d += ` L${px},${py}`;
        area += ` L${px},${py}`;
      }
      lastX = px;
    });
    area += ` L${lastX},${H} L${firstX},${H} Z`;
    const lastIdx = [...s.values].reverse().findIndex((v) => v != null);
    const li = lastIdx === -1 ? -1 : n - 1 - lastIdx;
    return { s, d, area: started ? area : "", last: li >= 0 ? { x: x(li, n), y: y(s.values[li] as number) } : null };
  });

  const n0 = series[0]?.values.length ?? 0;
  const hoverIdx = hover == null ? null : Math.round(n0 - 1 - (W - hover) / (W / (window - 1)));

  return (
    <div className="trace" style={{ height }}>
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img" aria-label={ariaLabel}
        onMouseMove={(e) => {
          const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect();
          setHover(((e.clientX - r.left) / r.width) * W);
        }}
        onMouseLeave={() => setHover(null)}>
        <defs>
          {series.map((s, i) => (
            <linearGradient key={i} id={`g${id}${i}`} x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" stopColor={s.color} stopOpacity="0.45" />
              <stop offset="100%" stopColor={s.color} stopOpacity="0" />
            </linearGradient>
          ))}
        </defs>
        {grid && [0.25, 0.5, 0.75].map((g) => (
          <line key={g} x1="0" x2={W} y1={H * g} y2={H * g} className="trace-grid" vectorEffect="non-scaling-stroke" />
        ))}
        {threshold && threshold.value < top && (
          <line x1="0" x2={W} y1={y(threshold.value)} y2={y(threshold.value)} className="trace-threshold" vectorEffect="non-scaling-stroke" />
        )}
        {paths.map(({ s, d, area }, i) => (
          <g key={i}>
            {s.fill !== false && area && <path d={area} fill={`url(#g${id}${i})`} />}
            <path d={d} fill="none" stroke={s.color} strokeWidth="2" vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
          </g>
        ))}
        {hover != null && <line x1={hover} x2={hover} y1="0" y2={H} className="trace-cursor" vectorEffect="non-scaling-stroke" />}
      </svg>
      {paths.map(({ s, last }, i) =>
        last ? <span key={i} className="pulse" style={{ left: `${(last.x / W) * 100}%`, top: last.y, background: s.color, color: s.color }} /> : null,
      )}
      {hoverIdx != null && hoverIdx >= 0 && hoverIdx < n0 && (
        <div className="trace-tip" style={{ left: `${((hover ?? 0) / W) * 100}%` }}>
          {series.map((s) => (
            <div key={s.label}><i style={{ background: s.color }} />{s.label} {s.values[hoverIdx] != null ? format(s.values[hoverIdx] as number) : "—"}</div>
          ))}
          <div className="muted">−{(n0 - 1 - hoverIdx) * 2} s</div>
        </div>
      )}
      {threshold && <span className="trace-threshold-label" style={{ top: y(threshold.value) - 16 }}>{threshold.label}</span>}
    </div>
  );
}

/** Mini-tracé sans axes pour les vignettes. */
export function Spark({ values, color, max, height = 36, window = 30 }: { values: (number | null)[]; color: string; max?: number; height?: number; window?: number }) {
  return <Trace series={[{ values: values.slice(-window), color, label: "" }]} height={height} max={max} grid={false} window={window} ariaLabel="tendance" />;
}

/** Jauge en arc (270°) avec zones de couleur. */
export function ArcGauge({ value, max = 100, label, unit, color, warn, crit, size = 132 }: {
  value: number | null; max?: number; label: string; unit: string; color: string; warn?: number; crit?: number; size?: number;
}) {
  const r = 52;
  const c = 2 * Math.PI * r;
  const arc = c * 0.75;
  const frac = value == null ? 0 : Math.min(1, Math.max(0, value / max));
  const tone = value == null ? "var(--muted)" : crit != null && value >= crit ? "var(--sev-critical)" : warn != null && value >= warn ? "var(--sev-medium)" : color;
  return (
    <figure className="gauge" style={{ width: size }}>
      <svg viewBox="0 0 128 128" aria-hidden="true">
        <circle cx="64" cy="64" r={r} className="gauge-track" strokeDasharray={`${arc} ${c}`} transform="rotate(135 64 64)" />
        {warn != null && (
          <circle cx="64" cy="64" r={r} className="gauge-zone" stroke="var(--sev-medium)"
            strokeDasharray={`0 ${arc * (warn / max)} ${arc * (1 - warn / max)} ${c}`} transform="rotate(135 64 64)" />
        )}
        {frac > 0.005 && (
          <circle cx="64" cy="64" r={r} className="gauge-fill" stroke={tone}
            strokeDasharray={`${arc * frac} ${c}`} transform="rotate(135 64 64)" />
        )}
      </svg>
      <div className="gauge-text">
        <span className="gauge-value" style={{ color: tone }}>{value == null ? "—" : Math.round(value)}</span>
        <span className="gauge-unit">{value == null ? "non mesuré" : unit}</span>
      </div>
      <figcaption>{label}</figcaption>
    </figure>
  );
}

/** Couleur de chaleur : vert (repos) → jaune → rouge (saturé). */
export function heat(v: number, light = false): string {
  const h = Math.min(1, Math.max(0, v / 100));
  return light ? `hsl(${145 - h * 145} 70% ${90 - h * 42}%)` : `hsl(${145 - h * 145} 78% ${18 + h * 36}%)`;
}

/** Grille thermique des cœurs : une ligne par cœur, une colonne par échantillon (SVG). */
export function CoreGrid({ history, columns = 45 }: { history: number[][]; columns?: number }) {
  const cols = history.slice(-columns);
  const cores = cols[cols.length - 1]?.length ?? 0;
  if (!cores) return <p className="muted small">En attente des premières mesures…</p>;
  const light = typeof document !== "undefined" && document.documentElement.dataset.theme === "light";
  const last = cols[cols.length - 1];
  const offset = columns - cols.length;
  return (
    <div className="coregrid" role="img" aria-label={`Charge de ${cores} cœurs logiques sur ${cols.length * 2} secondes`}>
      {Array.from({ length: cores }, (_, ci) => (
        <div className="core-row" key={ci}>
          <span className="core-label">{ci}</span>
          <svg className="core-cells" viewBox={`0 0 ${columns * 10} 10`} preserveAspectRatio="none" aria-hidden="true">
            <rect x="0" y="0" width={columns * 10} height="10" className="core-bg" />
            {cols.map((row, k) => (
              <rect key={k} x={(offset + k) * 10 + 1} y="0" width="8" height="10" rx="1.5" fill={heat(row[ci] ?? 0, light)} />
            ))}
          </svg>
          <span className="core-value" style={{ color: heat(Math.max(40, last[ci] ?? 0), false) }}>{Math.round(last[ci] ?? 0)}%</span>
        </div>
      ))}
    </div>
  );
}

/** Anneau de santé segmenté par domaine (poids = longueur, couleur = état). */
export function HealthRing({ value, domains }: {
  value: number | null;
  domains: { domain: string; weight: number; score: number | null; evaluated: boolean }[];
}) {
  const r = 56;
  const c = 2 * Math.PI * r;
  const total = domains.reduce((a, d) => a + d.weight, 0) || 1;
  const gap = 3;
  let offset = 0;
  const tone = (s: number | null, ev: boolean) =>
    !ev ? "var(--line-strong)" : s == null ? "var(--muted)" : s >= 90 ? "var(--ok)" : s >= 70 ? "var(--sev-medium)" : s >= 45 ? "var(--sev-high)" : "var(--sev-critical)";
  return (
    <svg viewBox="0 0 140 140" className="health-ring" aria-hidden="true">
      {domains.map((d) => {
        const len = (d.weight / total) * c - gap;
        const el = (
          <circle key={d.domain} cx="70" cy="70" r={r} fill="none" stroke={tone(d.score, d.evaluated)} strokeWidth="12"
            strokeDasharray={`${Math.max(len, 1)} ${c}`} strokeDashoffset={-offset} transform="rotate(-90 70 70)">
            <title>{d.domain} : {d.evaluated ? d.score : "non évalué"}</title>
          </circle>
        );
        offset += len + gap;
        return el;
      })}
      <text x="70" y="72" textAnchor="middle" className="health-value">{value == null ? "—" : Math.round(value)}</text>
      <text x="70" y="92" textAnchor="middle" className="health-sub">sur 100</text>
    </svg>
  );
}

/** Barre horizontale de pourcentage colorée. */
export function Meter({ value, color, max = 100 }: { value: number | null; color: string; max?: number }) {
  const pct = value == null ? 0 : Math.min(100, (value / max) * 100);
  return <span className="meter"><span style={{ width: `${pct}%`, background: color }} /></span>;
}
