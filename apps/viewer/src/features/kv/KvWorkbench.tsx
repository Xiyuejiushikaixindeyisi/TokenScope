import { useEffect, useMemo, useRef, useState } from 'react';
import {
  fp16BytesPerBlock,
  KvWorkbenchClient,
  type AnalysisDataView,
  type AppidProfileRow,
  type AppidRetentionRule,
  type CatalogEntry,
  type ComparisonResults,
  type HotspotDetail,
  type HotspotRow,
  type KvLayoutSpec,
  type PolicyId,
  type Precision,
  type ValidationMode,
} from '../../api/kv-workbench';
import type { V2Client } from '../../api/v2/client';
import type { CatalogEntry as MaCatalogEntry } from '../../api/v2/generated/ma/Catalog';
import { errorText, Modal } from '../v2/common';
import { CapacityCurveChart, CdfChart, formatCapacityGb, formatDurationNs, formatPct } from './KvCharts';
import { KvTerm } from './terms';
import './kv.css';

export function ColleagueSubTabs({ page }: { page: string }) {
  const tabs = [
    { route: 'ma', label: 'MA 集群监控' },
    { route: 'ma/kv-data', label: 'KV 数据分析' },
    { route: 'ma/kv-eviction', label: 'KV 驱逐策略' },
    { route: 'ma/kv-retention', label: 'KV 驻留策略' },
  ] as const;
  return (
    <nav className="kv-subtabs" aria-label="同事工作台视图切换">
      {tabs.map(t => (
        <a
          key={t.route}
          href={`#/${t.route}`}
          className="kv-subtab"
          aria-current={page === t.route ? 'page' : undefined}
        >
          {t.label}
        </a>
      ))}
    </nav>
  );
}

function fmtInt(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return '—';
  const s = String(value).trim();
  if (!/^-?\d+$/.test(s)) return s || '—';
  return s.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
}

function defaultRuleForAppid(row: AppidProfileRow): AppidRetentionRule {
  if (
    row.traffic_archetype === 'high_freq_short_interval' ||
    row.traffic_archetype === 'long_span_template' ||
    (row.ideal_hit_rate !== null && row.ideal_hit_rate >= 0.4)
  ) {
    return { appid: row.appid, tier: 'high', protection_duration_ns: '900000000000', refresh_mode: 'sliding' };
  }
  if (row.traffic_archetype === 'high_one_shot_cold') {
    return { appid: row.appid, tier: 'bypass', protection_duration_ns: '0', refresh_mode: 'sliding' };
  }
  return { appid: row.appid, tier: 'normal', protection_duration_ns: '0', refresh_mode: 'sliding' };
}

const ARCHETYPE_LABEL: Record<string, { label: string; tone: string }> = {
  high_freq_short_interval: { label: '高频短间隔', tone: 'teal' },
  long_span_template: { label: '长活跃跨度模板', tone: 'blue' },
  medium_long_multi_turn: { label: '中长多轮对话', tone: 'blue' },
  long_context_workflow: { label: '长上下文工作流', tone: 'amber' },
  high_one_shot_cold: { label: '高一次性冷流量', tone: 'red' },
  unclassified: { label: '常规混合', tone: 'gray' },
};

const POLICY_LABEL: Record<string, string> = {
  lru_leaf_v1: 'LRU (基线叶节点)',
  fifo_leaf_v1: 'FIFO (先进先出)',
  lfu_leaf_v1: 'LFU (频次优先)',
  s3fifo_prefix_v1: 'S3-FIFO (自动抗扫描)',
  freq_admit_lru_v1: 'Freq-Admit (二次准入)',
  retention_appid_priority_v1: 'APPID 差异化保护 (降级)',
  hard_ttl_lru_v1: 'Hard TTL + LRU (辅助)',
};

const DEFAULT_CAPACITIES_GB = ['32', '64', '128', '256', '512', '1024', '2048'];

function normalizeCapacityList(caps: string[]): string[] {
  const uniq = [...new Set(caps)];
  uniq.sort((a, b) => Number(a) - Number(b));
  return uniq;
}

function parseCustomCapacityGb(raw: string): string | null {
  const trimmed = raw.trim();
  if (!/^(0|[1-9][0-9]*)(\.[0-9]+)?$/.test(trimmed)) return null;
  const val = Number(trimmed);
  if (!Number.isFinite(val) || val <= 0 || val > 65536) return null;
  return trimmed;
}

function delay(ms: number) {
  return new Promise(resolve => setTimeout(resolve, ms));
}

export function KvWorkbench({ api, page }: { api: V2Client; page: string }) {
  const client = useMemo(() => new KvWorkbenchClient(api.instance), [api.instance]);

  // Catalog & layouts
  const [layouts, setLayouts] = useState<KvLayoutSpec[]>([]);
  const [catalog, setCatalog] = useState<CatalogEntry[]>([]);
  const [maRuns, setMaRuns] = useState<MaCatalogEntry[]>([]);
  const [selectedAnalysisId, setSelectedAnalysisId] = useState('');
  const [selectedUuid, setSelectedUuid] = useState('');
  const [globalError, setGlobalError] = useState('');
  const [loadingCatalog, setLoadingCatalog] = useState(false);

  // Page 1 data
  const [dataView, setDataView] = useState<AnalysisDataView | null>(null);
  const [appids, setAppids] = useState<AppidProfileRow[]>([]);
  const [hotspots, setHotspots] = useState<HotspotRow[]>([]);
  const [totalCreditedAll, setTotalCreditedAll] = useState<string>('0');
  const [hotspotFilterAppid, setHotspotFilterAppid] = useState<string>('');
  const [hotspotSort, setHotspotSort] = useState<'credited_tokens' | 'reuse' | 'tokens'>('credited_tokens');
  const [hotspotDetail, setHotspotDetail] = useState<HotspotDetail | null>(null);
  const [cdfMethodOpen, setCdfMethodOpen] = useState(false);
  const [loadingPage1, setLoadingPage1] = useState(false);

  // New Analysis modal (ScopePlan -> Analysis)
  const [newModalOpen, setNewModalOpen] = useState(false);
  const [sourceKind, setSourceKind] = useState<'ma_run_full_2h' | 'ma_file_2h'>('ma_run_full_2h');
  const [maRunIdInput, setMaRunIdInput] = useState('');
  const [fileRefInput, setFileRefInput] = useState('');
  const [modelIdInput, setModelIdInput] = useState('GLM-5.3');
  const [specInput, setSpecInput] = useState('');
  const [winStartInput, setWinStartInput] = useState('2025-11-24T10:00:00Z');
  const [winEndInput, setWinEndInput] = useState('2025-11-24T12:00:00Z');
  const [seedInput, setSeedInput] = useState('kv-v5-default');
  const [jobBusy, setJobBusy] = useState(false);
  const [jobStatusText, setJobStatusText] = useState('');

  // Page 2 Eviction controls & results
  const [precision, setPrecision] = useState<Precision>('fp16');
  const [evictionCaps, setEvictionCaps] = useState<string[]>(['32', '64', '128', '256', '512', '1024', '2048']);
  const [evictionCustomGb, setEvictionCustomGb] = useState<string>('');
  const [evictionPolicies, setEvictionPolicies] = useState<PolicyId[]>(['lru_leaf_v1', 'fifo_leaf_v1', 'lfu_leaf_v1']);
  const [evictionResults, setEvictionResults] = useState<ComparisonResults | null>(null);
  const [evictionBusy, setEvictionBusy] = useState(false);

  // Page 3 Retention controls & results
  const [retTab, setRetTab] = useState<'auto' | 'appid' | 'ttl'>('auto');
  const [retCaps, setRetCaps] = useState<string[]>(['32', '64', '128', '256', '512', '1024', '2048']);
  const [retCustomGb, setRetCustomGb] = useState<string>('');
  const [retCapRatio, setRetCapRatio] = useState<number>(0.4);
  const [retValMode, setRetValMode] = useState<ValidationMode>('full_2h_offline');
  const [appidRules, setAppidRules] = useState<AppidRetentionRule[]>([]);
  const [ttlMode, setTtlMode] = useState<'sliding' | 'fixed'>('sliding');
  const [ttlDurationsSec, setTtlDurationsSec] = useState<string[]>(['300', '900', '1800']);
  const [retResultsByTab, setRetResultsByTab] = useState<{
    auto: ComparisonResults | null;
    appid: ComparisonResults | null;
    ttl: ComparisonResults | null;
  }>({ auto: null, appid: null, ttl: null });
  const [breakdownCapGb, setBreakdownCapGb] = useState<string>('');
  const [retBusy, setRetBusy] = useState(false);
  const retResults = retResultsByTab[retTab];
  const setRetResultsForTab = (tab: 'auto' | 'appid' | 'ttl') => (res: ComparisonResults) =>
    setRetResultsByTab(prev => ({ ...prev, [tab]: res }));

  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  async function refreshCatalog() {
    setLoadingCatalog(true);
    setGlobalError('');
    try {
      const [layResp, catResp] = await Promise.all([client.layouts(), client.catalog()]);
      if (!mountedRef.current) return;
      setLayouts(layResp.layouts ?? []);
      const entries = catResp.entries ?? [];
      setCatalog(entries);
      if (entries.length > 0 && !selectedAnalysisId) {
        const first = entries[0]!;
        setSelectedAnalysisId(first.analysis_id);
        setSelectedUuid(first.selected_uuids[0] ?? '');
      }
      try {
        const maCat = await api.request('ma', 'Catalog', '/catalog', { query: { offset: '0', limit: 50 } });
        if (mountedRef.current) {
          setMaRuns(maCat.entries);
          if (maCat.entries.length > 0 && !maRunIdInput) {
            setMaRunIdInput(maCat.entries[0]!.ma_run_id);
          }
        }
      } catch {
        // MA catalog optional if none exists yet
      }
    } catch (e) {
      if (mountedRef.current) setGlobalError(errorText(e));
    } finally {
      if (mountedRef.current) setLoadingCatalog(false);
    }
  }

  useEffect(() => {
    void refreshCatalog();
  }, [client]);

  const activeEntry = useMemo(
    () => catalog.find(c => c.analysis_id === selectedAnalysisId) ?? null,
    [catalog, selectedAnalysisId],
  );

  // Load Page 1 facts + any persisted default/latest comparison results (pure GET, never triggers computation)
  useEffect(() => {
    if (!selectedAnalysisId || !selectedUuid) {
      setDataView(null);
      setAppids([]);
      setHotspots([]);
      return;
    }
    const ac = new AbortController();
    setLoadingPage1(true);
    setGlobalError('');
    setEvictionResults(null);
    setRetResultsByTab({ auto: null, appid: null, ttl: null });
    const optionalLatest = (kind: 'eviction' | 'retention_auto' | 'retention_appid_priority' | 'retention_hard_ttl') =>
      client.getLatestComparison(selectedAnalysisId, selectedUuid, kind, ac.signal).catch(() => null);
    void Promise.all([
      client.getAnalysisData(selectedAnalysisId, selectedUuid, ac.signal),
      client.getAppidProfiles(selectedAnalysisId, selectedUuid, ac.signal),
      client.getHotspots(
        selectedAnalysisId,
        selectedUuid,
        { sort: hotspotSort, ...(hotspotFilterAppid ? { appid: hotspotFilterAppid } : {}), limit: 50 },
        ac.signal,
      ),
      optionalLatest('eviction'),
      optionalLatest('retention_auto'),
      optionalLatest('retention_appid_priority'),
      optionalLatest('retention_hard_ttl'),
    ])
      .then(([dv, ap, hs, latestEvict, latestAuto, latestAppid, latestTtl]) => {
        if (!mountedRef.current) return;
        const rows = ap.rows ?? [];
        setDataView(dv);
        setAppids(rows);
        setHotspots(hs.rows ?? []);
        setTotalCreditedAll(hs.total_credited_tokens_all_chains ?? '0');
        setAppidRules(rows.map(defaultRuleForAppid));
        setEvictionResults(latestEvict);
        setRetResultsByTab({
          auto: latestAuto,
          appid: latestAppid,
          ttl: latestTtl,
        });
      })
      .catch(e => {
        if (mountedRef.current && (e as Error).name !== 'AbortError') setGlobalError(errorText(e));
      })
      .finally(() => {
        if (mountedRef.current) setLoadingPage1(false);
      });
    return () => ac.abort();
  }, [client, selectedAnalysisId, selectedUuid]);

  // Reload hotspots when filter or sort changes
  useEffect(() => {
    if (!selectedAnalysisId || !selectedUuid) return;
    const ac = new AbortController();
    void client
      .getHotspots(
        selectedAnalysisId,
        selectedUuid,
        { sort: hotspotSort, ...(hotspotFilterAppid ? { appid: hotspotFilterAppid } : {}), limit: 50 },
        ac.signal,
      )
      .then(hs => {
        if (mountedRef.current) {
          setHotspots(hs.rows ?? []);
          setTotalCreditedAll(hs.total_credited_tokens_all_chains ?? '0');
        }
      })
      .catch(() => {});
    return () => ac.abort();
  }, [client, selectedAnalysisId, selectedUuid, hotspotFilterAppid, hotspotSort]);

  const activeLayout = useMemo(
    () =>
      layouts.find(l => l.layout_id === dataView?.layout_id) ??
      layouts.find(l => l.model_id === dataView?.model_id) ??
      null,
    [layouts, dataView],
  );

  const layoutPayloadStats = useMemo(
    () => (activeLayout ? fp16BytesPerBlock(activeLayout) : { blockBytes: 0, fixedStateBytes: 0 }),
    [activeLayout],
  );

  async function handleRunNewAnalysis(e: React.FormEvent) {
    e.preventDefault();
    setJobBusy(true);
    setGlobalError('');
    setJobStatusText('提交完整 2 小时实例范围规划…');
    try {
      const tsKey = `${Date.now()}`;
      const source =
        sourceKind === 'ma_run_full_2h'
          ? { source_kind: 'ma_run_full_2h', ma_run_id: maRunIdInput.trim() }
          : {
              source_kind: 'ma_file_2h',
              file_ref: fileRefInput.trim(),
              model_id: modelIdInput,
              model_standard_name: specInput.trim(),
              window_start_utc: winStartInput.trim(),
              window_end_utc: winEndInput.trim(),
            };
      let plan = await client.submitScopePlan({
        submission_key: `ui-plan-${tsKey}`,
        source,
        selection_seed: seedInput.trim() || 'kv-v5-default',
      });
      while (plan.state === 'queued' || plan.state === 'running') {
        setJobStatusText(`扫描 2h 全量实例与离群检测（${plan.state}）…`);
        await delay(400);
        plan = await client.getScopePlan(plan.plan_id);
      }
      if (plan.state !== 'completed' || !plan.plan_manifest_sha256) {
        throw new Error(plan.error_detail || plan.error_code || '范围规划失败');
      }
      setJobStatusText(`已选定 ${plan.selected_uuids.length} 个实例，提交前缀事实构建…`);
      let analysis = await client.submitAnalysis({
        submission_key: `ui-an-${tsKey}`,
        plan_id: plan.plan_id,
        plan_manifest_sha256: plan.plan_manifest_sha256,
      });
      while (analysis.state === 'queued' || analysis.state === 'running') {
        setJobStatusText(`构建前缀树、CDF、APPID 画像与热点链（${analysis.completed_units}/${analysis.total_units}）…`);
        await delay(500);
        analysis = await client.getAnalysis(analysis.analysis_id);
      }
      if (analysis.state !== 'completed') {
        throw new Error(analysis.error_detail || analysis.error_code || 'KV 数据分析失败');
      }
      await refreshCatalog();
      setSelectedAnalysisId(analysis.analysis_id);
      setSelectedUuid(analysis.selected_uuids[0] ?? '');
      setNewModalOpen(false);
      setJobStatusText('');
    } catch (err) {
      setGlobalError(errorText(err));
      setJobStatusText('');
    } finally {
      setJobBusy(false);
    }
  }

  async function runComparison(
    kind: 'eviction' | 'retention_auto' | 'retention_appid_priority' | 'retention_hard_ttl',
    payload: Record<string, unknown>,
    setBusy: (b: boolean) => void,
    setResults: (r: ComparisonResults) => void,
  ) {
    if (!dataView) return;
    setBusy(true);
    setGlobalError('');
    try {
      let receipt = await client.submitComparison({
        submission_key: `ui-cmp-${kind}-${Date.now()}`,
        analysis_id: dataView.analysis_id,
        facts_digest: dataView.facts_digest,
        instance_uuid: dataView.instance_uuid,
        comparison_kind: kind,
        layout_id: dataView.layout_id,
        ...payload,
      });
      while (receipt.state === 'queued' || receipt.state === 'running') {
        await delay(350);
        receipt = await client.getComparison(receipt.comparison_id);
      }
      if (receipt.state !== 'completed') {
        throw new Error(receipt.error_detail || receipt.error_code || '仿真任务失败');
      }
      const res = await client.getComparisonResults(receipt.comparison_id);
      if (mountedRef.current) setResults(res);
    } catch (err) {
      if (mountedRef.current) setGlobalError(errorText(err));
    } finally {
      if (mountedRef.current) setBusy(false);
    }
  }

  async function openHotspot(h: HotspotRow) {
    if (!dataView) return;
    try {
      const det = await client.getHotspotDetail(dataView.analysis_id, dataView.instance_uuid, h.hotspot_id);
      if (mountedRef.current) setHotspotDetail(det);
    } catch (err) {
      if (mountedRef.current) setGlobalError(errorText(err));
    }
  }

  const pageTitle =
    page === 'ma/kv-eviction'
      ? 'KV 驱逐策略与容量规划'
      : page === 'ma/kv-retention'
        ? 'KV 驻留策略与抗扫描保护'
        : 'KV cache 数据分析';

  const pageDesc =
    page === 'ma/kv-eviction'
      ? '按模型真实 KV 布局将逻辑容量 GB × 精度映射为块预算，对比 LRU / FIFO / LFU 命中拐点'
      : page === 'ma/kv-retention'
        ? '三模式渐进评估：自动抗扫描保护 → 分 APPID 差异化保护（到期降级） → 硬 TTL 回收成本对照'
        : '基于完整 2 小时 MA 数据，冷起点重放识别复用规律、分 APPID 画像与互斥热点前缀链';

  const totalCreditedNum = Math.max(1, Number(totalCreditedAll) || 1);

  return (
    <div className="kv-workbench">
      <ColleagueSubTabs page={page} />

      <div className="page-head">
        <div>
          <h1>{pageTitle}</h1>
          <p>{pageDesc}</p>
        </div>
        <div className="actions">
          <button type="button" className="btn" disabled={loadingCatalog} onClick={() => void refreshCatalog()}>
            刷新目录
          </button>
          <button type="button" className="primary" onClick={() => setNewModalOpen(true)}>
            新建 2h KV 分析
          </button>
        </div>
      </div>

      <details className="kv-guide" open>
        <summary>
          <span>1 分钟读懂 KV 同事工作台：输入 → 离散仿真 → 工程输出决策</span>
          <span className="kv-guide-hint">悬停带虚线术语可查看白话解释与仿真口径</span>
        </summary>
        <div className="kv-guide-grid">
          <div className="kv-guide-step">
            <small>① 输入数据</small>
            <strong>完整 2 小时 MA 数据 + 冻结模型布局</strong>
            <p>复用已完成 MA 运行的完整 2h（pre+now 合并）或单份 2h CSV，无需 GPU 推理与额外预热文件。</p>
          </div>
          <div className="kv-guide-step">
            <small>② 离散事件仿真</small>
            <strong>空缓存冷启动 · 逐请求前缀树重放</strong>
            <p>按处理时间顺序重放完整 2h 请求，统一采用叶节点原子驱逐（prefix_leaf_atomic_v1）保证前缀封闭。</p>
          </div>
          <div className="kv-guide-step">
            <small>③ 工程输出决策</small>
            <strong>体检 → 配容量 → 定驻留保护策略</strong>
            <p>① 看分 APPID 热点链与复用间隔；② 找 GB×精度拐点；③ 量化抗扫描与差异化保护的净收益/挤占。</p>
          </div>
        </div>
      </details>

      {globalError && (
        <p role="alert" className="notice">
          {globalError}
        </p>
      )}

      <section className="filter-panel" aria-label="KV 分析范围">
        <div className="filter-main">
          <label className="filter-field">
            <span className="field-caption">已发布 2h KV 分析</span>
            <select
              aria-label="选择已发布KV分析"
              value={selectedAnalysisId}
              onChange={e => {
                const nextId = e.target.value;
                setSelectedAnalysisId(nextId);
                const found = catalog.find(c => c.analysis_id === nextId);
                setSelectedUuid(found?.selected_uuids[0] ?? '');
                setHotspotFilterAppid('');
              }}
            >
              <option value="">请选择已完成的 KV 分析…</option>
              {catalog.map(c => (
                <option key={c.analysis_id} value={c.analysis_id}>
                  {c.model_standard_name} ({c.model_id}) · {c.window_coverage} · {c.analysis_id}
                </option>
              ))}
            </select>
          </label>
          <label className="filter-field">
            <span className="field-caption">分析实例 · instance_uuid</span>
            <select
              aria-label="选择实例UUID"
              value={selectedUuid}
              onChange={e => {
                setSelectedUuid(e.target.value);
                setHotspotFilterAppid('');
              }}
              disabled={!activeEntry}
            >
              {(activeEntry?.selected_uuids ?? []).map(u => (
                <option key={u} value={u}>
                  {u}
                </option>
              ))}
            </select>
          </label>
          {dataView && (
            <div className="filter-field">
              <span className="field-caption">窗口与布局状态</span>
              <span>
                <KvTerm termKey="cold_2h">
                  {dataView.window_coverage} ({dataView.window_seconds}s)
                </KvTerm>{' '}
                · Block {dataView.effective_block_size} ·{' '}
                <span
                  className={`kv-pill ${
                    dataView.layout_status === 'verified_payload'
                      ? 'teal'
                      : dataView.layout_status === 'conditional_estimate'
                        ? 'amber'
                        : 'red'
                  }`}
                >
                  {dataView.layout_status}
                </span>
              </span>
            </div>
          )}
        </div>
      </section>

      {!dataView ? (
        <section className="kv-card">
          <h3>{loadingPage1 ? '正在读取已发布的 2 小时 KV 事实…' : '尚未选择 KV 分析结果'}</h3>
          <p className="muted">
            页面浏览严格只读、不触发后台计算。请从上方下拉框打开已完成的 2 小时分析，或点击右上角“新建 2h KV 分析”基于已完成 MA 运行或 2h CSV 创建。
          </p>
        </section>
      ) : page === 'ma/kv-eviction' ? (
        /* ==================== PAGE 2: EVICTION & CAPACITY ==================== */
        <section aria-label="KV 驱逐与容量规划">
          {activeLayout && (
            <div className={activeLayout.status === 'unavailable' ? 'kv-callout-warn' : 'kv-callout-info'}>
              <strong>
                模型 KV 布局：{activeLayout.model_id} · {activeLayout.layout_kind ?? activeLayout.architecture ?? 'unknown'} ({activeLayout.status})
              </strong>
              <br />
              {activeLayout.status === 'unavailable' ? (
                <>
                  当前模型本地缺失 <code>config.json</code>（{activeLayout.reason_code ?? 'MODEL_CONFIG_MISSING'}
                  ），后端禁止套用示例 GQA 公式换算 GB 容量（将返回 422 <code>LAYOUT_UNAVAILABLE</code>）。Page 1 数据分析不受影响。
                </>
              ) : (
                <>
                  FP16 每块净载荷：{fmtInt(layoutPayloadStats.blockBytes)} B（Block {activeLayout.default_block_size}）
                  {layoutPayloadStats.fixedStateBytes > 0
                    ? ` · 含非量化 FP32 线性状态 ${fmtInt(layoutPayloadStats.fixedStateBytes)} B/检查点块`
                    : ''}
                  {dataView.working_set_gb_hot && dataView.working_set_gb_full
                    ? ` · 2h 工作集参考(FP16)：热 C_hot ≈ ${formatCapacityGb(dataView.working_set_gb_hot)} / 全 C_full ≈ ${formatCapacityGb(dataView.working_set_gb_full)}`
                    : ''}
                  {activeLayout.caveat ? ` · ${activeLayout.caveat}` : ''}
                </>
              )}
            </div>
          )}

          <div className="kv-card">
            <div className="kv-card-head">
              <div>
                <h3>驱逐策略 × 容量（GB）× 精度仿真配置</h3>
                <div className="kv-card-sub">GB 统一按十进制 10⁹ 字节映射为有效 Block 容量；仅缩放可量化 KV 载荷</div>
              </div>
              {evictionResults && (
                <a className="btn" href={client.exportComparisonUrl(evictionResults.comparison_id)} download>
                  导出 JSON 结果
                </a>
              )}
            </div>

            <div className="kv-controls-row">
              <span className="field-caption">KV 精度：</span>
              <div className="kv-chip-group" role="group" aria-label="选择精度">
                {(['fp16', 'fp8', 'int8', 'int4'] as Precision[]).map(p => (
                  <button
                    key={p}
                    type="button"
                    className="kv-chip"
                    aria-pressed={precision === p}
                    onClick={() => setPrecision(p)}
                  >
                    {p.toUpperCase()}
                  </button>
                ))}
              </div>
            </div>

            <div className="kv-controls-row">
              <span className="field-caption">对比策略：</span>
              <div className="kv-chip-group" role="group" aria-label="选择驱逐策略">
                {(['lru_leaf_v1', 'fifo_leaf_v1', 'lfu_leaf_v1'] as PolicyId[]).map(pol => {
                  const active = evictionPolicies.includes(pol);
                  return (
                    <button
                      key={pol}
                      type="button"
                      className="kv-chip"
                      aria-pressed={active}
                      onClick={() =>
                        setEvictionPolicies(prev =>
                          active ? (prev.length > 1 ? prev.filter(x => x !== pol) : prev) : [...prev, pol],
                        )
                      }
                    >
                      {POLICY_LABEL[pol]}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="kv-controls-row">
              <span className="field-caption">容量点（GB）：</span>
              <div className="kv-chip-group" role="group" aria-label="选择容量GB点">
                {normalizeCapacityList([...DEFAULT_CAPACITIES_GB, ...evictionCaps]).map(gb => {
                  const active = evictionCaps.includes(gb);
                  return (
                    <button
                      key={gb}
                      type="button"
                      className="kv-chip"
                      aria-pressed={active}
                      onClick={() =>
                        setEvictionCaps(prev =>
                          active ? (prev.length > 1 ? prev.filter(x => x !== gb) : prev) : normalizeCapacityList([...prev, gb]),
                        )
                      }
                    >
                      {formatCapacityGb(gb)}
                    </button>
                  );
                })}
              </div>
              <span className="kv-chip-group">
                <input
                  type="text"
                  inputMode="decimal"
                  aria-label="驱逐自定义容量 GB"
                  placeholder="自定义 GB (如 16/96)"
                  value={evictionCustomGb}
                  onChange={e => setEvictionCustomGb(e.target.value)}
                  style={{ width: 138, padding: '5px 8px', fontSize: 12 }}
                />
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    const parsed = parseCustomCapacityGb(evictionCustomGb);
                    if (!parsed) return;
                    setEvictionCaps(prev => (prev.length >= 16 ? prev : normalizeCapacityList([...prev, parsed])));
                    setEvictionCustomGb('');
                  }}
                >
                  添加
                </button>
              </span>
              <button
                type="button"
                className="primary"
                disabled={evictionBusy || dataView.layout_status === 'unavailable'}
                onClick={() =>
                  void runComparison(
                    'eviction',
                    {
                      precisions: [precision],
                      capacities_gb: evictionCaps,
                      policies: evictionPolicies,
                    },
                    setEvictionBusy,
                    setEvictionResults,
                  )
                }
              >
                {evictionBusy ? '仿真计算中…' : evictionResults ? '按当前参数重新仿真' : '运行驱逐与容量仿真'}
              </button>
            </div>
          </div>

          {evictionResults ? (
            <>
              <div className="kv-card">
                <div className="kv-card-head">
                  <div>
                    <h3>
                      容量（GB）× 命中率曲线（{(evictionResults.points[0]?.precision ?? precision).toUpperCase()}）
                    </h3>
                    <div className="kv-card-sub">
                      已展示持久化仿真结果；调整上方精度、策略或容量点后点击“按当前参数重新仿真”即可做自定义推演
                    </div>
                  </div>
                  <span className="kv-pill blue">共 {evictionResults.points.length} 个仿真点</span>
                </div>
                <CapacityCurveChart
                  points={evictionResults.points}
                  idealHitRate={evictionResults.infinite_reference_hit_rate}
                  seriesLabel={p => POLICY_LABEL[p.policy_id] ?? p.policy_id}
                  workingSetHotGb={evictionResults.working_set_gb_hot ?? dataView.working_set_gb_hot}
                  workingSetFullGb={evictionResults.working_set_gb_full ?? dataView.working_set_gb_full}
                />
              </div>
              <div className="kv-card">
                <h3>仿真明细表</h3>
                <div className="kv-table-wrap">
                  <table className="kv-table">
                    <thead>
                      <tr>
                        <th>策略</th>
                        <th>容量</th>
                        <th>有效块上限</th>
                        <th>命中率</th>
                        <th>距无限上限</th>
                        <th>驱逐块数（次/请求）</th>
                        <th>命中 Token</th>
                      </tr>
                    </thead>
                    <tbody>
                      {evictionResults.points.map((pt, i) => {
                        const gapPp =
                          pt.hit_rate !== null && evictionResults.infinite_reference_hit_rate !== null
                            ? (evictionResults.infinite_reference_hit_rate - pt.hit_rate) * 100
                            : null;
                        return (
                          <tr key={i}>
                            <td>{POLICY_LABEL[pt.policy_id] ?? pt.policy_id}</td>
                            <td>
                              {formatCapacityGb(pt.capacity_gb)}{' '}
                              {pt.saturated_at_capacity && <span className="kv-pill teal">已饱和</span>}
                            </td>
                            <td>{fmtInt(pt.charged_block_capacity)}</td>
                            <td><strong>{formatPct(pt.hit_rate)}</strong></td>
                            <td>{gapPp !== null ? `${gapPp.toFixed(2)} pp` : '—'}</td>
                            <td>
                              {pt.evicted_blocks !== undefined && pt.evicted_blocks !== null
                                ? `${fmtInt(pt.evicted_blocks)}${
                                    pt.evictions_per_request !== undefined && pt.evictions_per_request !== null
                                      ? ` (${pt.evictions_per_request.toFixed(2)}/req)`
                                      : ''
                                  }`
                                : '—'}
                            </td>
                            <td>{fmtInt(pt.hit_tokens)}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          ) : (
            <div className="kv-chart-empty">
              <strong>当前尚未加载驱逐对比曲线</strong>
              <p>
                {dataView.layout_status === 'unavailable'
                  ? '当前模型缺失本地 KV 布局配置，无法执行容量 GB 映射仿真。'
                  : '默认基线可能仍在后台预计算中，或点击上方“运行驱逐与容量仿真”按钮立即按当前参数生成折线图。'}
              </p>
            </div>
          )}
        </section>
      ) : page === 'ma/kv-retention' ? (
        /* ==================== PAGE 3: RETENTION STRATEGY ==================== */
        <section aria-label="KV 驻留策略">
          <div className="kv-mode-tabs" role="tablist" aria-label="驻留策略模式">
            <button
              type="button"
              role="tab"
              className="kv-mode-tab"
              aria-selected={retTab === 'auto'}
              onClick={() => setRetTab('auto')}
            >
              <span className="kv-mode-tag">模式 ① · 推荐默认</span>
              <strong>自动抗扫描保护</strong>
              <span>基线 LRU vs S3-FIFO vs 频次准入，无需手工维护白名单即可抵抗一次性冷流量冲刷。</span>
            </button>
            <button
              type="button"
              role="tab"
              className="kv-mode-tab"
              aria-selected={retTab === 'appid'}
              onClick={() => setRetTab('appid')}
            >
              <span className="kv-mode-tag">模式 ② · 精细运营</span>
              <strong>按 APPID 差异化保护</strong>
              <span>借鉴 TensorRT-LLM：高优先级保护期到期自动降级、冷业务 Bypass、总保护配额上限与分 APPID 挤占明细。</span>
            </button>
            <button
              type="button"
              role="tab"
              className="kv-mode-tab"
              aria-selected={retTab === 'ttl'}
              onClick={() => setRetTab('ttl')}
            >
              <span className="kv-mode-tag">模式 ③ · 辅助成本评估</span>
              <strong>硬 TTL 回收成本对照</strong>
              <span>量化外部显式 TTL（滑动/固定到期）强制逐出造成的命中损失，不作为默认提命中手段。</span>
            </button>
          </div>

          <div className="kv-card">
            <div className="kv-controls-row">
              <span className="field-caption">精度：</span>
              <div className="kv-chip-group">
                {(['fp16', 'fp8', 'int8', 'int4'] as Precision[]).map(p => (
                  <button
                    key={p}
                    type="button"
                    className="kv-chip"
                    aria-pressed={precision === p}
                    onClick={() => setPrecision(p)}
                  >
                    {p.toUpperCase()}
                  </button>
                ))}
              </div>
              <span className="field-caption">容量点（GB）：</span>
              <div className="kv-chip-group">
                {normalizeCapacityList([...DEFAULT_CAPACITIES_GB, ...retCaps]).map(gb => {
                  const active = retCaps.includes(gb);
                  return (
                    <button
                      key={gb}
                      type="button"
                      className="kv-chip"
                      aria-pressed={active}
                      onClick={() =>
                        setRetCaps(prev =>
                          active ? (prev.length > 1 ? prev.filter(x => x !== gb) : prev) : normalizeCapacityList([...prev, gb]),
                        )
                      }
                    >
                      {formatCapacityGb(gb)}
                    </button>
                  );
                })}
              </div>
              <span className="kv-chip-group">
                <input
                  type="text"
                  inputMode="decimal"
                  aria-label="驻留自定义容量 GB"
                  placeholder="自定义 GB (如 16/96)"
                  value={retCustomGb}
                  onChange={e => setRetCustomGb(e.target.value)}
                  style={{ width: 138, padding: '5px 8px', fontSize: 12 }}
                />
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    const parsed = parseCustomCapacityGb(retCustomGb);
                    if (!parsed) return;
                    setRetCaps(prev => (prev.length >= 16 ? prev : normalizeCapacityList([...prev, parsed])));
                    setRetCustomGb('');
                  }}
                >
                  添加
                </button>
              </span>
            </div>

            {retTab === 'auto' && (
              <div>
                <p className="muted">
                  <KvTerm termKey="s3_fifo">自动抗扫描保护</KvTerm> 将同口径对比 <code>lru_leaf_v1</code>、
                  <code>s3fifo_prefix_v1</code> 与 <code>freq_admit_lru_v1</code>。
                </p>
                <button
                  type="button"
                  className="primary"
                  disabled={retBusy || dataView.layout_status === 'unavailable'}
                  onClick={() =>
                    void runComparison(
                      'retention_auto',
                      {
                        precisions: [precision],
                        capacities_gb: retCaps,
                        policies: ['lru_leaf_v1', 's3fifo_prefix_v1', 'freq_admit_lru_v1'],
                      },
                      setRetBusy,
                      setRetResultsForTab('auto'),
                    )
                  }
                >
                  {retBusy ? '仿真计算中…' : retResultsByTab.auto ? '按当前参数重新仿真' : '运行自动抗扫描保护对比'}
                </button>
              </div>
            )}

            {retTab === 'appid' && (
              <div>
                <div className="kv-controls-row">
                  <label>
                    <KvTerm termKey="appid_priority">保护配额上限</KvTerm>（{Math.round(retCapRatio * 100)}%）：
                    <input
                      type="range"
                      min="0.1"
                      max="0.8"
                      step="0.1"
                      value={retCapRatio}
                      onChange={e => setRetCapRatio(Number(e.target.value))}
                    />
                  </label>
                  <label>
                    评估模式：
                    <select value={retValMode} onChange={e => setRetValMode(e.target.value as ValidationMode)}>
                      <option value="full_2h_offline">完整 2h 离线对比（规则直接生效）</option>
                      <option value="split_h1_to_h2_online">前 1h 自动发现 → 后 1h 严格评估（零未来泄漏）</option>
                    </select>
                  </label>
                </div>

                {retValMode === 'full_2h_offline' && appidRules.length > 0 && (
                  <div className="kv-table-wrap" style={{ marginBottom: 12 }}>
                    <table className="kv-table">
                      <thead>
                        <tr>
                          <th>APPID</th>
                          <th>保护等级</th>
                          <th>保护期限（到期自动降级为普通）</th>
                        </tr>
                      </thead>
                      <tbody>
                        {appidRules.map((rule, idx) => (
                          <tr key={rule.appid}>
                            <td><code>{rule.appid}</code></td>
                            <td>
                              <select
                                aria-label={`${rule.appid} 保护等级`}
                                value={rule.tier}
                                onChange={e => {
                                  const next = [...appidRules];
                                  const nextTier = e.target.value as AppidRetentionRule['tier'];
                                  next[idx] = {
                                    ...rule,
                                    tier: nextTier,
                                    protection_duration_ns: nextTier === 'high' ? (rule.protection_duration_ns === '0' ? '900000000000' : rule.protection_duration_ns) : '0',
                                  };
                                  setAppidRules(next);
                                }}
                              >
                                <option value="high">高优先级保护 (high)</option>
                                <option value="normal">普通竞争 (normal)</option>
                                <option value="bypass">冷流量绕过不缓存 (bypass)</option>
                              </select>
                            </td>
                            <td>
                              <select
                                aria-label={`${rule.appid} 保护期限`}
                                value={rule.protection_duration_ns}
                                disabled={rule.tier !== 'high'}
                                onChange={e => {
                                  const next = [...appidRules];
                                  next[idx] = { ...rule, protection_duration_ns: e.target.value };
                                  setAppidRules(next);
                                }}
                              >
                                <option value="0">不设保护期</option>
                                <option value="300000000000">5 分钟</option>
                                <option value="900000000000">15 分钟</option>
                                <option value="1800000000000">30 分钟</option>
                                <option value="3600000000000">60 分钟</option>
                              </select>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                <button
                  type="button"
                  className="primary"
                  disabled={retBusy || dataView.layout_status === 'unavailable'}
                  onClick={() =>
                    void runComparison(
                      'retention_appid_priority',
                      {
                        precisions: [precision],
                        capacities_gb: retCaps,
                        validation_mode: retValMode,
                        protection_cap_ratio: retCapRatio,
                        appid_rules: retValMode === 'full_2h_offline' ? appidRules : [],
                      },
                      setRetBusy,
                      setRetResultsForTab('appid'),
                    )
                  }
                >
                  {retBusy ? '仿真计算中…' : retResultsByTab.appid ? '按当前参数重新仿真' : '运行分 APPID 差异化保护仿真'}
                </button>
              </div>
            )}

            {retTab === 'ttl' && (
              <div>
                <div className="kv-callout-warn">
                  <KvTerm termKey="hard_ttl">硬 TTL 回收说明</KvTerm>：在固定容量 LRU 模型中，缩短统一硬 TTL 通常只能提前释放或降低命中率，不会无中生有提升命中；此模式仅用于量化合规清理或外部内存回收的成本。
                </div>
                <div className="kv-controls-row">
                  <label>
                    计时方式：
                    <select value={ttlMode} onChange={e => setTtlMode(e.target.value as 'sliding' | 'fixed')}>
                      <option value="sliding">滑动续期 (sliding · 命中刷新)</option>
                      <option value="fixed">固定写入到期 (fixed · 父块过期级联)</option>
                    </select>
                  </label>
                  <div className="kv-chip-group">
                    {[
                      ['300', '5 min'],
                      ['900', '15 min'],
                      ['1800', '30 min'],
                      ['3600', '60 min'],
                    ].map(([sec, lbl]) => {
                      const active = ttlDurationsSec.includes(sec!);
                      return (
                        <button
                          key={sec}
                          type="button"
                          className="kv-chip"
                          aria-pressed={active}
                          onClick={() =>
                            setTtlDurationsSec(prev =>
                              active ? (prev.length > 1 ? prev.filter(x => x !== sec) : prev) : [...prev, sec!],
                            )
                          }
                        >
                          {lbl}
                        </button>
                      );
                    })}
                  </div>
                  <button
                    type="button"
                    className="primary"
                    disabled={retBusy || dataView.layout_status === 'unavailable'}
                    onClick={() =>
                      void runComparison(
                        'retention_hard_ttl',
                        {
                          precisions: [precision],
                          capacities_gb: retCaps,
                          hard_ttl_mode: ttlMode,
                          hard_ttl_durations_ns: ttlDurationsSec.map(s => `${Number(s) * 1_000_000_000}`),
                        },
                        setRetBusy,
                        setRetResultsForTab('ttl'),
                      )
                    }
                  >
                    {retBusy ? '仿真计算中…' : retResultsByTab.ttl ? '按当前参数重新仿真' : '运行硬 TTL 成本对照'}
                  </button>
                </div>
              </div>
            )}
          </div>

          {retResults ? (
            <>
              <div className="kv-card">
                <div className="kv-card-head">
                  <div>
                    <h3>
                      驻留策略对比曲线（{(retResults.points[0]?.precision ?? precision).toUpperCase()}）
                    </h3>
                    <div className="kv-card-sub">
                      已展示持久化仿真结果；调整上方精度、容量或策略参数后点击“按当前参数重新仿真”即可做自定义推演
                    </div>
                  </div>
                  <a className="btn" href={client.exportComparisonUrl(retResults.comparison_id)} download>
                    导出 JSON 结果
                  </a>
                </div>
                <CapacityCurveChart
                  points={retResults.points}
                  idealHitRate={retResults.infinite_reference_hit_rate}
                  seriesLabel={p => {
                    const ttlNs = p.retention_parameters?.hard_ttl_ns;
                    if (typeof ttlNs === 'string' && ttlNs !== '0') {
                      return `${POLICY_LABEL[p.policy_id] ?? p.policy_id} · TTL ${formatDurationNs(ttlNs)}`;
                    }
                    return POLICY_LABEL[p.policy_id] ?? p.policy_id;
                  }}
                  workingSetHotGb={retResults.working_set_gb_hot ?? dataView.working_set_gb_hot}
                  workingSetFullGb={retResults.working_set_gb_full ?? dataView.working_set_gb_full}
                />
              </div>

              {(() => {
                const bdPoints = retResults.points.filter(p => p.appid_breakdown && p.appid_breakdown.length > 0);
                if (!bdPoints.length) return null;
                const bestDefault =
                  bdPoints.find(p => (p.appid_breakdown ?? []).some(r => r.delta_pp !== null && Math.abs(r.delta_pp) > 0.01)) ??
                  bdPoints[0]!;
                const selectedPt = bdPoints.find(p => p.capacity_gb === breakdownCapGb) ?? bestDefault;
                return (
                  <div className="kv-card">
                    <div className="kv-card-head">
                      <h3>分 APPID 收益与挤占明细（容量点：{selectedPt.capacity_gb} GB）</h3>
                      <div className="kv-chip-group" role="group" aria-label="选择明细容量点">
                        {bdPoints.map(pt => (
                          <button
                            key={pt.capacity_gb}
                            type="button"
                            className="kv-chip"
                            aria-pressed={selectedPt.capacity_gb === pt.capacity_gb}
                            onClick={() => setBreakdownCapGb(pt.capacity_gb)}
                          >
                            {pt.capacity_gb} GB
                          </button>
                        ))}
                      </div>
                    </div>
                    <div className="kv-table-wrap">
                      <table className="kv-table">
                        <thead>
                          <tr>
                            <th>APPID</th>
                            <th>策略档位</th>
                            <th>输入 Token</th>
                            <th>基线 LRU 命中率</th>
                            <th>差异化保护命中率</th>
                            <th>净变化 (Δpp)</th>
                          </tr>
                        </thead>
                        <tbody>
                          {(selectedPt.appid_breakdown ?? []).map(row => (
                            <tr key={row.appid}>
                              <td><code>{row.appid}</code></td>
                              <td><span className={`kv-pill ${row.tier === 'high' ? 'teal' : row.tier === 'bypass' ? 'amber' : 'gray'}`}>{row.tier}</span></td>
                              <td>{fmtInt(row.input_tokens)}</td>
                              <td>{formatPct(row.baseline_hit_rate)}</td>
                              <td><strong>{formatPct(row.candidate_hit_rate)}</strong></td>
                              <td className={row.delta_pp && row.delta_pp > 0 ? 'kv-delta-pos' : row.delta_pp && row.delta_pp < 0 ? 'kv-delta-neg' : 'kv-delta-zero'}>
                                {row.delta_pp !== null ? `${row.delta_pp >= 0 ? '+' : ''}${row.delta_pp.toFixed(2)} pp` : '—'}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                );
              })()}
            </>
          ) : (
            <div className="kv-chart-empty">
              <strong>当前模式下暂无已保存的驻留对比曲线</strong>
              <p>
                {dataView.layout_status === 'unavailable'
                  ? '当前模型缺失本地 KV 布局配置，无法执行容量 GB 映射仿真。'
                  : retTab === 'ttl'
                    ? '硬 TTL 成本对照为按需辅助评估模式：请在上方选好滑动/固定模式与超时档位后，点击“运行硬 TTL 成本对照”生成折线图。'
                    : '默认基线可能仍在后台预计算中，或点击上方按钮按当前参数立即生成折线图。'}
              </p>
            </div>
          )}

          <div className="kv-roadmap-note">
            <strong>演进路线说明（V5 → V6）：</strong>当前 V5 聚焦单层逻辑显存容量下的精确前缀命中与差异化驻留策略（接口已预留 <code>tier_budgets</code> 与 <code>write_policy</code> 字段，传入多层预算将返回 <code>422 V6_TIERED_NOT_ENABLED</code>）。下一阶段（V6）将扩展至 L1 HBM / L2 DRAM / L3 SSD 三级容量配比与落位规划。
          </div>
        </section>
      ) : (
        /* ==================== PAGE 1: KV DATA ANALYSIS ==================== */
        <section aria-label="KV 数据分析">
          <div className="kv-metrics">
            <article className="kv-metric-card hit">
              <div className="kv-metric-name"><KvTerm termKey="ideal_hit">理想命中率 · 无限容量</KvTerm></div>
              <div className="kv-metric-val">{formatPct(dataView.ideal_hit_rate)}</div>
              <div className="kv-metric-foot">
                理想命中 {fmtInt(dataView.ideal_hit_tokens)} / {fmtInt(dataView.total_local_input_tokens)} Token
              </div>
            </article>
            <article className="kv-metric-card">
              <div className="kv-metric-name"><KvTerm termKey="real_hit">现场观测命中率</KvTerm></div>
              <div className="kv-metric-val">{formatPct(dataView.real_hit_rate)}</div>
              <div className="kv-metric-foot">MA 真实配对 Σ cached_tokens / Σ prompt_tokens</div>
            </article>
            <article className="kv-metric-card">
              <div className="kv-metric-name">完整 2 小时有效请求</div>
              <div className="kv-metric-val">
                {fmtInt(dataView.request_count_e)}
                <span className="unit">条</span>
              </div>
              <div className="kv-metric-foot">
                平均输入 {dataView.mean_local_input_tokens !== null ? Math.round(dataView.mean_local_input_tokens).toLocaleString() : '—'} Token · 输出 {fmtInt(dataView.total_output_tokens)}
              </div>
            </article>
            <article className="kv-metric-card">
              <div className="kv-metric-name"><KvTerm termKey="one_shot">单次冷块占比</KvTerm></div>
              <div className="kv-metric-val">{formatPct(dataView.one_shot_block_ratio)}</div>
              <div className="kv-metric-foot">
                唯一块 {fmtInt(dataView.unique_block_count)} · 单次块 {fmtInt(dataView.one_shot_block_count)}
                {dataView.working_set_gb_hot && dataView.working_set_gb_full
                  ? ` · FP16 热/全 ≈ ${formatCapacityGb(dataView.working_set_gb_hot)} / ${formatCapacityGb(dataView.working_set_gb_full)}`
                  : ''}
              </div>
            </article>
            <article className="kv-metric-card">
              <div className="kv-metric-name">复用间隔 P50 / P90</div>
              <div className="kv-metric-val">
                {formatDurationNs(dataView.reuse_interval_cdf.p50_ns)}
                <span className="unit">/ {formatDurationNs(dataView.reuse_interval_cdf.p90_ns)}</span>
              </div>
              <div className="kv-metric-foot">P90 可直接参考作为热点保护期下界</div>
            </article>
            <article className="kv-metric-card">
              <div className="kv-metric-name">观测活跃跨度 P50 / P90</div>
              <div className="kv-metric-val">
                {formatDurationNs(dataView.active_span_cdf.p50_ns)}
                <span className="unit">/ {formatDurationNs(dataView.active_span_cdf.p90_ns)}</span>
              </div>
              <div className="kv-metric-foot">受 2 小时观测窗天然截断约束</div>
            </article>
          </div>

          <div className="kv-two-col">
            <div className="kv-card">
              <div className="kv-card-head">
                <div>
                  <h3><KvTerm termKey="reuse_cdf">复用间隔 CDF</KvTerm></h3>
                  <div className="kv-card-sub">同一前缀块相邻两次命中等待时长分布（决定保护期留多久）</div>
                </div>
              </div>
              <CdfChart cdf={dataView.reuse_interval_cdf} color="#2b62e8" />
            </div>
            <div className="kv-card">
              <div className="kv-card-head">
                <div>
                  <h3><KvTerm termKey="active_span_cdf">观测活跃跨度 CDF</KvTerm></h3>
                  <div className="kv-card-sub">前缀块在 2h 窗内首次到末次命中总跨度（区分常驻模板 vs 短会话）</div>
                </div>
              </div>
              <CdfChart cdf={dataView.active_span_cdf} color="#0e7a69" />
            </div>
          </div>

          <div className="kv-cdf-method-wrap">
            <span>
              <strong>图例导读：</strong>左图「复用间隔」看相邻两次命中等待时长，右图「观测活跃跨度」看块在 2h 内的总生命周期与一次性冷块占比（横轴均按数据最大值自适应对数缩放）。
            </span>
            <button
              type="button"
              className="kv-method-btn"
              aria-expanded={cdfMethodOpen}
              aria-controls="kv-cdf-method-popover"
              onClick={() => setCdfMethodOpen(open => !open)}
            >
              分析方法 {cdfMethodOpen ? '▲' : '▼'}
            </button>
            {cdfMethodOpen && (
              <div
                id="kv-cdf-method-popover"
                className="kv-method-popover"
                role="region"
                aria-label="复用间隔与观测活跃跨度交叉分析方法"
              >
                <div className="kv-method-popover-head">
                  <h4>分析方法：复用间隔（快/慢）× 观测活跃跨度（短/长）四象限诊断</h4>
                  <button type="button" className="btn" onClick={() => setCdfMethodOpen(false)}>
                    关闭 ✕
                  </button>
                </div>
                <p className="kv-method-note">
                  即使在 HBM 无限时，两张图也因「多次复用累加（总跨度 = Σ 相邻间隔）」与「一次性块仅计入活跃跨度 0 ms」而形态不同。联合对比两张图可直接区分 Agentic 与 Chatbot 流量并确定优化方向：
                </p>
                <div className="kv-table-wrap">
                  <table className="kv-table">
                    <thead>
                      <tr>
                        <th>复用间隔</th>
                        <th>观测活跃跨度</th>
                        <th>典型业务形态</th>
                        <th>结论与工程优化方向</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr>
                        <td><strong>短</strong>（秒 ~ 2 min）</td>
                        <td><strong>长</strong>（30 min ~ 2 h）</td>
                        <td>Agentic 共享 System / Tools 前缀、高频固定模板</td>
                        <td><strong>高价值常驻骨架</strong>：L1 HBM 高优先级保护或预热驻留；切忌用固定（Fixed）TTL 周期性误逐出。</td>
                      </tr>
                      <tr>
                        <td><strong>短</strong>（秒 ~ 2 min）</td>
                        <td><strong>短</strong>（1 ~ 10 min）</td>
                        <td>Agentic 单任务密集多轮、突发短会话</td>
                        <td><strong>快热快冷工作集</strong>：优先配置<strong>滑动保护期（Sliding）</strong>（参考复用间隔 P80~P90），会话结束自动降级释放显存。</td>
                      </tr>
                      <tr>
                        <td><strong>长</strong>（10 ~ 60 min）</td>
                        <td><strong>长</strong>（1 ~ 2 h）</td>
                        <td>低频周期任务、跨小时回访长上下文会话</td>
                        <td><strong>低密度长尾复用</strong>：单层 HBM 需设保护配额上限避免长期占坑；未来多层架构（V6）优先下沉 L2 DRAM / L3 SSD。</td>
                      </tr>
                      <tr>
                        <td>样本稀少</td>
                        <td><strong>0 ms 极高</strong>（&gt; 60%）</td>
                        <td>纯单轮 Chatbot、一次性批量抽取/清洗</td>
                        <td><strong>扫描型冷流量</strong>：对对应 APPID 直接配置 <strong>Bypass</strong> 或启用 <strong>S3-FIFO / 频次准入</strong>，防止一次性块冲刷热缓存。</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>

          <div className="kv-card">
            <div className="kv-card-head">
              <div>
                <h3>分 APPID 流量与热点画像（点击行下钻筛选下方热点链）</h3>
                <div className="kv-card-sub">共 {appids.length} 个 APPID · 自动识别流量画像与默认保护档位建议</div>
              </div>
              {hotspotFilterAppid && (
                <button type="button" className="btn" onClick={() => setHotspotFilterAppid('')}>
                  清除筛选：{hotspotFilterAppid} ✕
                </button>
              )}
            </div>
            <div className="kv-table-wrap">
              <table className="kv-table">
                <thead>
                  <tr>
                    <th>APPID</th>
                    <th>流量画像</th>
                    <th>请求数</th>
                    <th>理想命中率</th>
                    <th>单次冷块比</th>
                    <th>复用间隔 P50 / P90</th>
                    <th>热点链数</th>
                    <th>建议档位</th>
                  </tr>
                </thead>
                <tbody>
                  {appids.map(ap => {
                    const arch = ARCHETYPE_LABEL[ap.traffic_archetype] ?? { label: ap.traffic_archetype, tone: 'gray' };
                    const defRule = defaultRuleForAppid(ap);
                    const active = hotspotFilterAppid === ap.appid;
                    return (
                      <tr
                        key={ap.appid}
                        className={`is-clickable ${active ? 'is-active' : ''}`}
                        onClick={() => setHotspotFilterAppid(active ? '' : ap.appid)}
                      >
                        <td><code>{ap.appid}</code></td>
                        <td><span className={`kv-pill ${arch.tone}`}>{arch.label}</span></td>
                        <td>{fmtInt(ap.request_count)}</td>
                        <td><strong>{formatPct(ap.ideal_hit_rate)}</strong></td>
                        <td>{formatPct(ap.one_shot_block_ratio)}</td>
                        <td>{formatDurationNs(ap.reuse_interval_p50_ns)} / {formatDurationNs(ap.reuse_interval_p90_ns)}</td>
                        <td>{fmtInt(ap.hotspot_chain_count)}</td>
                        <td>
                          <span className={`kv-pill ${defRule.tier === 'high' ? 'teal' : defRule.tier === 'bypass' ? 'amber' : 'gray'}`}>
                            {defRule.tier}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          <div className="kv-card">
            <div className="kv-card-head">
              <div>
                <h3><KvTerm termKey="hotspot_chain">热点 KV 前缀链明细</KvTerm></h3>
                <div className="kv-card-sub">
                  互斥归因（总和 {fmtInt(totalCreditedAll)} Token 严格等于实例理想命中 Token）；点击任意行查看代表原文节选与 2h 趋势
                </div>
              </div>
              <label>
                排序：
                <select value={hotspotSort} onChange={e => setHotspotSort(e.target.value as typeof hotspotSort)}>
                  <option value="credited_tokens">按互斥命中 Token 贡献</option>
                  <option value="reuse">按复用次数</option>
                  <option value="tokens">按前缀长度</option>
                </select>
              </label>
            </div>
            <div className="kv-table-wrap">
              <table className="kv-table">
                <thead>
                  <tr>
                    <th>热点链 ID</th>
                    <th>归属 APPID</th>
                    <th>完整前缀长度</th>
                    <th>复用次数</th>
                    <th>互斥命中贡献</th>
                    <th>占总理想命中</th>
                    <th>复用间隔 P90</th>
                    <th>标签 / 预览</th>
                  </tr>
                </thead>
                <tbody>
                  {hotspots.map(h => {
                    const share = Number(h.ideal_credited_tokens) / totalCreditedNum;
                    return (
                      <tr key={h.hotspot_id} className="is-clickable" onClick={() => void openHotspot(h)}>
                        <td><code>{h.hotspot_id}</code></td>
                        <td><code>{h.primary_appid}</code></td>
                        <td>{fmtInt(h.full_prefix_blocks)} 块（{fmtInt(h.full_prefix_tokens)} Tok）</td>
                        <td>{fmtInt(h.reuse_count)}</td>
                        <td><strong>{fmtInt(h.ideal_credited_tokens)}</strong></td>
                        <td>{formatPct(share)}</td>
                        <td>{formatDurationNs(h.reuse_interval_p90_ns)}</td>
                        <td style={{ maxWidth: 260, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          {h.label || '—'}
                        </td>
                      </tr>
                    );
                  })}
                  {hotspots.length === 0 && (
                    <tr>
                      <td colSpan={8} className="muted">当前筛选条件下无复用热点前缀链。</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </section>
      )}

      {hotspotDetail && (
        <Modal title={`热点前缀链详情 · ${hotspotDetail.hotspot.hotspot_id}`} close={() => setHotspotDetail(null)}>
          <p>
            <strong>归属 APPID：</strong><code>{hotspotDetail.hotspot.primary_appid}</code> ·{' '}
            <strong>完整前缀：</strong>{fmtInt(hotspotDetail.hotspot.full_prefix_blocks)} 块（{fmtInt(hotspotDetail.hotspot.full_prefix_tokens)} Token） ·{' '}
            <strong>互斥命中贡献：</strong>{fmtInt(hotspotDetail.hotspot.ideal_credited_tokens)} Token
          </p>
          <p className="muted">
            代表请求 hash_id：<code>{hotspotDetail.hotspot.example_hash_id}</code>（{hotspotDetail.hotspot.example_source_role} #{hotspotDetail.hotspot.example_source_record_index}）
            {hotspotDetail.raw_request_truncated ? ' · 原文已按 256 KiB 安全上限截断' : ''}
          </p>
          <h4>完整 2 小时命中趋势（12 分箱）</h4>
          <div style={{ display: 'flex', alignItems: 'flex-end', gap: 6, height: 70, margin: '8px 0 14px' }}>
            {(() => {
              const maxHits = Math.max(1, ...hotspotDetail.trend_bins.map(b => Number(b.access_count)));
              return hotspotDetail.trend_bins.map(b => (
                <div
                  key={b.bin_index}
                  title={`第 ${b.bin_index + 1} 段 · 访问 ${b.access_count} 次 · 复用 ${b.reuse_count} 次`}
                  style={{
                    flex: 1,
                    height: `${Math.max(6, (Number(b.access_count) / maxHits) * 100)}%`,
                    background: '#2b62e8',
                    borderRadius: '3px 3px 0 0',
                  }}
                />
              ));
            })()}
          </div>
          <h4>代表请求原文节选</h4>
          <pre className="kv-pre">{hotspotDetail.raw_request_excerpt || '（无原文片段）'}</pre>
        </Modal>
      )}

      {newModalOpen && (
        <Modal title="新建完整 2 小时 KV 分析" close={() => !jobBusy && setNewModalOpen(false)}>
          <form className="v2-form" onSubmit={e => void handleRunNewAnalysis(e)}>
            <label>
              数据来源模式
              <select value={sourceKind} onChange={e => setSourceKind(e.target.value as typeof sourceKind)}>
                <option value="ma_run_full_2h">复用已完成 MA 运行（合并 pre + now 完整 2h）</option>
                <option value="ma_file_2h">直接读取受控目录单份 2h MA CSV</option>
              </select>
            </label>
            {sourceKind === 'ma_run_full_2h' ? (
              <label>
                已完成 MA 运行 ID
                {maRuns.length > 0 ? (
                  <select value={maRunIdInput} onChange={e => setMaRunIdInput(e.target.value)} required>
                    {maRuns.map(m => (
                      <option key={m.ma_run_id} value={m.ma_run_id}>
                        {m.model_standard_name} · {m.ma_run_id} ({m.instance_uuids.length} UUID)
                      </option>
                    ))}
                  </select>
                ) : (
                  <input value={maRunIdInput} onChange={e => setMaRunIdInput(e.target.value)} placeholder="如 ma-..." required />
                )}
              </label>
            ) : (
              <>
                <label>
                  2h CSV 相对路径（受控 input_root 内）
                  <input value={fileRefInput} onChange={e => setFileRefInput(e.target.value)} placeholder="ma_2h.csv" required />
                </label>
                <label>
                  模型 ID
                  <select value={modelIdInput} onChange={e => setModelIdInput(e.target.value)}>
                    {layouts.map(l => (
                      <option key={l.model_id} value={l.model_id}>
                        {l.model_id} ({l.status})
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  模型规格名称 (model_standard_name)
                  <input value={specInput} onChange={e => setSpecInput(e.target.value)} placeholder="GLM-V5.3-MA" required />
                </label>
                <label>
                  窗口开始 UTC (ISO 8601, Z)
                  <input value={winStartInput} onChange={e => setWinStartInput(e.target.value)} required />
                </label>
                <label>
                  窗口结束 UTC (ISO 8601, Z)
                  <input value={winEndInput} onChange={e => setWinEndInput(e.target.value)} required />
                </label>
              </>
            )}
            <label>
              随机选样种子 (selection_seed)
              <input value={seedInput} onChange={e => setSeedInput(e.target.value)} required />
            </label>
            {jobStatusText && <p role="status">{jobStatusText}</p>}
            <button type="submit" className="primary" disabled={jobBusy}>
              {jobBusy ? '执行中…' : '开始 2h 范围规划与前缀分析'}
            </button>
          </form>
        </Modal>
      )}
    </div>
  );
}
