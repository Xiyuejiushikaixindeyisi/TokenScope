import type { CdfDistribution, ComparisonPoint } from '../../api/kv-workbench';

export function formatDurationNs(nsStr: string | null | undefined): string {
  if (!nsStr) return '—';
  const ns = Number(nsStr);
  if (!Number.isFinite(ns) || ns < 0) return '—';
  const sec = ns / 1e9;
  if (sec < 1) return `${Math.round(ns / 1e6)} ms`;
  if (sec < 60) return `${sec.toFixed(sec < 10 ? 1 : 0)} s`;
  if (sec < 3600) return `${(sec / 60).toFixed(1)} min`;
  return `${(sec / 3600).toFixed(2)} h`;
}

export function formatPct(rate: number | null | undefined): string {
  if (rate === null || rate === undefined || !Number.isFinite(rate)) return '—';
  return `${(rate * 100).toFixed(2)}%`;
}

export function CdfChart({ cdf, color = '#2b62e8' }: { cdf: CdfDistribution; color?: string }) {
  const W = 480;
  const H = 200;
  const pad = { l: 44, r: 16, t: 16, b: 34 };
  const plotW = W - pad.l - pad.r;
  const plotH = H - pad.t - pad.b;

  if (!cdf.points.length) {
    return <p className="muted">当前 2 小时窗口内无有效复用样本点。</p>;
  }

  const maxSec = Math.max(1, ...cdf.points.map(p => Number(p.x_ns) / 1e9));
  const xPos = (nsStr: string) => {
    const sec = Math.max(0, Number(nsStr) / 1e9);
    const norm = Math.log10(1 + sec) / Math.log10(1 + maxSec);
    return pad.l + norm * plotW;
  };
  const yPos = (ratio: number) => pad.t + (1 - Math.max(0, Math.min(1, ratio))) * plotH;

  const pathD = cdf.points
    .map((p, idx) => `${idx === 0 ? 'M' : 'L'}${xPos(p.x_ns).toFixed(1)},${yPos(p.cumulative_ratio).toFixed(1)}`)
    .join(' ');
  const areaD = `${pathD} L${xPos(cdf.points[cdf.points.length - 1]!.x_ns).toFixed(1)},${(pad.t + plotH).toFixed(1)} L${xPos(cdf.points[0]!.x_ns).toFixed(1)},${(pad.t + plotH).toFixed(1)} Z`;

  return (
    <div>
      <svg className="kv-svg" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${cdf.kind} CDF 图`}>
        {[0, 0.25, 0.5, 0.75, 1].map(tick => {
          const y = yPos(tick);
          return (
            <g key={tick}>
              <line x1={pad.l} y1={y} x2={W - pad.r} y2={y} stroke="#edf1f7" strokeWidth="1" />
              <text x={pad.l - 6} y={y + 3} textAnchor="end" fontSize="10" fill="#64748b">
                {Math.round(tick * 100)}%
              </text>
            </g>
          );
        })}
        <path d={areaD} fill={color} fillOpacity="0.12" />
        <path d={pathD} fill="none" stroke={color} strokeWidth="2.2" />
        {cdf.p50_ns && (() => {
          const x = xPos(cdf.p50_ns);
          const nearRight = x > W - pad.r - 84;
          return (
            <g>
              <line x1={x} y1={pad.t} x2={x} y2={pad.t + plotH} stroke="#137364" strokeDasharray="3 3" strokeWidth="1.2" />
              <text
                x={nearRight ? x - 4 : x + 4}
                y={pad.t + 12}
                textAnchor={nearRight ? 'end' : 'start'}
                fontSize="10"
                fill="#137364"
              >
                P50 {formatDurationNs(cdf.p50_ns)}
              </text>
            </g>
          );
        })()}
        {cdf.p90_ns && (() => {
          const x = xPos(cdf.p90_ns);
          const nearRight = x > W - pad.r - 84;
          return (
            <g>
              <line x1={x} y1={pad.t} x2={x} y2={pad.t + plotH} stroke="#935d10" strokeDasharray="3 3" strokeWidth="1.2" />
              <text
                x={nearRight ? x - 4 : x + 4}
                y={pad.t + 26}
                textAnchor={nearRight ? 'end' : 'start'}
                fontSize="10"
                fill="#935d10"
              >
                P90 {formatDurationNs(cdf.p90_ns)}
              </text>
            </g>
          );
        })()}
        <text x={pad.l} y={H - 8} fontSize="10" fill="#64748b">0 s</text>
        <text x={W - pad.r} y={H - 8} textAnchor="end" fontSize="10" fill="#64748b">
          {formatDurationNs(String(Math.round(maxSec * 1e9)))}（对数时间轴）
        </text>
      </svg>
      <div className="kv-legend">
        <span>样本事件：{cdf.total_count}</span>
        <span>P50：{formatDurationNs(cdf.p50_ns)}</span>
        <span>P90：{formatDurationNs(cdf.p90_ns)}</span>
        <span>P95：{formatDurationNs(cdf.p95_ns)}</span>
      </div>
    </div>
  );
}

const SERIES_COLORS = ['#2b62e8', '#0e7a69', '#d97706', '#7c3aed', '#dc2626', '#0891b2'];

export function formatCapacityGb(gb: number | string): string {
  const num = Number(gb);
  if (!Number.isFinite(num)) return `${gb} GB`;
  if (num >= 1024 && num % 1024 === 0) return `${num / 1024} TB`;
  return `${num} GB`;
}

export function CapacityCurveChart({
  points,
  idealHitRate,
  seriesLabel,
  workingSetHotGb,
  workingSetFullGb,
}: {
  points: ComparisonPoint[];
  idealHitRate: number | null;
  seriesLabel: (p: ComparisonPoint) => string;
  workingSetHotGb?: string | null | undefined;
  workingSetFullGb?: string | null | undefined;
}) {
  const W = 680;
  const H = 260;
  const pad = { l: 48, r: 22, t: 18, b: 36 };
  const plotW = W - pad.l - pad.r;
  const plotH = H - pad.t - pad.b;

  if (!points.length) return <p className="muted">点击“运行仿真”生成容量 × 命中率对比曲线。</p>;

  const caps = [...new Set(points.map(p => Number(p.capacity_gb)))].sort((a, b) => a - b);
  const grouped = new Map<string, ComparisonPoint[]>();
  for (const pt of points) {
    const key = seriesLabel(pt);
    const list = grouped.get(key) ?? [];
    list.push(pt);
    grouped.set(key, list);
  }
  const xPos = (gb: number) => {
    if (caps.length <= 1) return pad.l + plotW / 2;
    const idx = caps.indexOf(gb);
    return pad.l + (idx / (caps.length - 1)) * plotW;
  };
  const yPos = (rate: number) => pad.t + (1 - Math.max(0, Math.min(1, rate))) * plotH;

  const seriesEntries = [...grouped.entries()];

  return (
    <div>
      <svg className="kv-svg" viewBox={`0 0 ${W} ${H}`} role="img" aria-label="容量与命中率对比曲线">
        {[0, 0.25, 0.5, 0.75, 1].map(tick => {
          const y = yPos(tick);
          return (
            <g key={tick}>
              <line x1={pad.l} y1={y} x2={W - pad.r} y2={y} stroke="#edf1f7" strokeWidth="1" />
              <text x={pad.l - 6} y={y + 3} textAnchor="end" fontSize="10" fill="#64748b">
                {Math.round(tick * 100)}%
              </text>
            </g>
          );
        })}
        {idealHitRate !== null && (
          <g>
            <line x1={pad.l} y1={yPos(idealHitRate)} x2={W - pad.r} y2={yPos(idealHitRate)} stroke="#94a3b8" strokeDasharray="5 4" strokeWidth="1.4" />
            <text x={W - pad.r} y={yPos(idealHitRate) - 5} textAnchor="end" fontSize="10" fill="#475569">
              无限容量上限 {formatPct(idealHitRate)}
            </text>
          </g>
        )}
        {caps.map(gb => (
          <text key={gb} x={xPos(gb)} y={H - 10} textAnchor="middle" fontSize="10" fill="#64748b">
            {formatCapacityGb(gb)}
          </text>
        ))}
        {seriesEntries.map(([label, pts], sIdx) => {
          const color = SERIES_COLORS[sIdx % SERIES_COLORS.length]!;
          const sorted = [...pts].sort((a, b) => Number(a.capacity_gb) - Number(b.capacity_gb));
          const d = sorted
            .map((p, i) => `${i === 0 ? 'M' : 'L'}${xPos(Number(p.capacity_gb)).toFixed(1)},${yPos(p.hit_rate ?? 0).toFixed(1)}`)
            .join(' ');
          return (
            <g key={label}>
              <path d={d} fill="none" stroke={color} strokeWidth="2.4" />
              {sorted.map(p => {
                const evictNote =
                  p.evicted_blocks !== undefined && p.evicted_blocks !== null
                    ? ` · 驱逐 ${p.evicted_blocks} 块`
                    : '';
                const satNote = p.saturated_at_capacity ? ' · 已饱和' : '';
                return (
                  <circle
                    key={`${label}-${p.capacity_gb}`}
                    cx={xPos(Number(p.capacity_gb))}
                    cy={yPos(p.hit_rate ?? 0)}
                    r="4"
                    fill={color}
                  >
                    <title>{`${label} · ${formatCapacityGb(p.capacity_gb)} · 命中率 ${formatPct(p.hit_rate)} (${p.charged_block_capacity} blocks${evictNote}${satNote})`}</title>
                  </circle>
                );
              })}
            </g>
          );
        })}
      </svg>
      <div className="kv-legend">
        {seriesEntries.map(([label], idx) => (
          <span key={label} className="kv-legend-item">
            <i className="kv-swatch" style={{ background: SERIES_COLORS[idx % SERIES_COLORS.length] }} />
            {label}
          </span>
        ))}
        {workingSetHotGb && (
          <span className="kv-legend-item">
            热工作集 C_hot：{formatCapacityGb(workingSetHotGb)}
          </span>
        )}
        {workingSetFullGb && (
          <span className="kv-legend-item">
            全工作集 C_full：{formatCapacityGb(workingSetFullGb)}
          </span>
        )}
        <span className="kv-legend-item">
          分级参考：≤64 GB 单卡 HBM · 128–512 GB 跨卡/Host DRAM · ≥1 TB DRAM+SSD 池
        </span>
      </div>
    </div>
  );
}
