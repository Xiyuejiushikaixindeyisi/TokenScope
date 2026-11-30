import { useState } from 'react';

export interface TermEntry {
  title: string;
  meaning: string;
  simulation: string;
  usage: string;
}

export const KV_TERMS: Record<string, TermEntry> = {
  ideal_hit: {
    title: '理想命中率 · 无限容量',
    meaning: '在显存无限大、永不驱逐的理想状态下，完整 2 小时内可复用的完整 KV Block Token 占总输入 Token 的比例。',
    simulation: '按处理时间顺序重放完整 2 小时请求，对每个完整前缀链计算 SHA256，命中历史已出现的前缀块即记为理想命中。',
    usage: '衡量该实例的理论命中率天花板；若与现场观测命中率差距大，说明容量不足或驱逐/驻留策略有优化空间。',
  },
  real_hit: {
    title: '现场观测命中率',
    meaning: 'MA 日志中线上实际记录的 Σ cached_tokens / Σ prompt_tokens。',
    simulation: '直接汇总 2 小时窗口内带有效配对字段的真实日志，不经本地重放修改。',
    usage: '与无限容量理想上限对比，量化真实系统的容量/策略损失。',
  },
  cold_2h: {
    title: '完整 2 小时冷启动重放',
    meaning: '合并 MA 监控的 pre + now 完整 2 小时窗口，从空缓存（冷起点）逐条重放并全窗计量。',
    simulation: '按 (handle_ns, role_order, source_record_index) 严格排序，不依赖额外预热文件，消除截断偏差。',
    usage: '为所有驱逐与驻留策略提供一致、可复现的 2 小时公平基线。',
  },
  reuse_cdf: {
    title: '复用间隔 CDF（Reuse Interval）',
    meaning: '同一前缀块相邻两次命中之间等待的时长分布（仅统计发生 ≥2 次访问的复用事件）。',
    simulation: '对每个前缀链记录上一次访问时间 last_seen_ns，再次命中时累计 dt = handle_ns - last_seen_ns 并生成精确累计分布。',
    usage: 'P90 复用间隔直接决定“保护期至少要留多久”才能接住大部分重复请求。',
  },
  active_span_cdf: {
    title: '观测活跃跨度 CDF（Active Span）',
    meaning: '同一前缀块在 2 小时观测窗内从首次出现到末次命中的持续总跨度分布。',
    simulation: '对至少复用过一次的块计算 last_seen_ns - first_seen_ns；窗末仍活跃的块天然受 2 小时观测截断约束。',
    usage: '判断热点是“持续整窗的常驻系统提示/工具定义”还是“几分钟后即失效的短会话”。',
  },
  hotspot_chain: {
    title: '热点 KV 前缀链（互斥归因）',
    meaning: 'Radix 前缀树上经路径压缩的完整高频共享前缀链，而不是孤立单个 Block。',
    simulation: '按完整前缀链逐块互斥计量 credited_hit_tokens，严格满足 Σ credited_hit_tokens == 实例总理想命中 Token，杜绝父子重复统计。',
    usage: '定位具体是哪个 APPID 的哪段 System Prompt / 工具定义贡献了主要缓存收益，并直接支撑差异化保护配置。',
  },
  one_shot: {
    title: '单次冷块占比（One-Shot Ratio）',
    meaning: '整个 2 小时窗口内仅出现 1 次、从未被再次复用的唯一 KV Block 占比。',
    simulation: '统计 access_count == 1 的唯一前缀块数量除以总唯一块数。',
    usage: '占比越高说明扫描污染越重，越适合启用 S3-FIFO、频次准入或对冷 APPID 配置 Bypass 不入缓存。',
  },
  s3_fifo: {
    title: '自动抗扫描保护（S3-FIFO / 频次准入）',
    meaning: '无需人工逐 APPID 调参，通过小队列过滤 + Ghost 影子目录或频次门槛，自动挡住一次性冷请求冲刷热点。',
    simulation: 'S3-FIFO 划出 10% Small 队列与 Ghost 队列，仅二次命中块晋升 Main 队列；Freq-Admit 要求二次见块才写入缓存。',
    usage: '作为生产低运维成本的默认推荐防污染策略。',
  },
  appid_priority: {
    title: '按 APPID 差异化保护（借鉴 TensorRT-LLM）',
    meaning: '为高复用 APPID 赋予高优先级与保护期限（到期自动降级为普通优先级，而非硬删除），为冷流量 APPID 设 Bypass，同时设总保护配额上限。',
    simulation: '在统一逻辑容量下重放，支持全窗离线与前 1h 发现→后 1h 评估（零未来信息泄漏），并输出各 APPID 收益与被挤占明细（Δpp）。',
    usage: '既保住核心 Agent/长模板收益，又清晰看见对其他业务的挤占代价。',
  },
  hard_ttl: {
    title: '硬 TTL 回收成本对照（辅助评估）',
    meaning: '超过固定或滑动时长即强制逐出前缀块（父块到期时子块同步级联失效以保持前缀封闭性）。',
    simulation: '仅用于评估外部显式生命周期回收（如合规清缓存/降显存占用）带来的命中损失，不作为默认提命中手段。',
    usage: '在固定容量下量化不同 TTL 时长带来的命中率代价与淘汰释放量。',
  },
};

export function KvTerm({ termKey, children }: { termKey: keyof typeof KV_TERMS; children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const entry = KV_TERMS[termKey];
  if (!entry) return <>{children}</>;
  return (
    <span
      className="kv-term-wrap"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
    >
      <button
        type="button"
        className="kv-term"
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onClick={() => setOpen(prev => !prev)}
        aria-label={`${entry.title} 解释`}
      >
        {children}
        <span className="kv-term-q" aria-hidden="true">?</span>
      </button>
      {open && (
        <div className="kv-term-popover" role="tooltip">
          <h4>{entry.title}</h4>
          <dl>
            <dt>通俗含义</dt>
            <dd>{entry.meaning}</dd>
            <dt>仿真方式</dt>
            <dd>{entry.simulation}</dd>
            <dt>工程作用</dt>
            <dd>{entry.usage}</dd>
          </dl>
        </div>
      )}
    </span>
  );
}
