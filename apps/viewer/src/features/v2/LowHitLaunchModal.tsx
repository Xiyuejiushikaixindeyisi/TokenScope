import { useState } from 'react';
import { SampleClient3, type CoordinatedLaunchReceipt } from '../../api/analysis/sample-v3';
import { formatInteger } from '../../domain/integer';
import { Modal, errorText } from './common';

export interface LowHitLaunchTarget {
  user_run_id: string;
  base_run_id: string;
  appid: string;
  common_name: string;
  model_id: string;
  index_revision: string;
  request_count: string;
  prompt_tokens: string;
  cached_tokens: string;
}

function exactMeanText(promptTokens: string, requestCount: string): string {
  const n = BigInt(requestCount);
  const p = BigInt(promptTokens);
  if (n <= 0n) return '—';
  const scaled = (p * 100n + n / 2n) / n;
  return `${(scaled / 100n).toLocaleString('zh-CN')}.${(scaled % 100n).toString().padStart(2, '0')} Token`;
}

function exactHitRateText(cachedTokens: string, promptTokens: string): string {
  const p = BigInt(promptTokens);
  const h = BigInt(cachedTokens);
  if (p <= 0n) return '—';
  const scaled = (h * 10000n + p / 2n) / p;
  return `${(scaled / 100n).toString()}.${(scaled % 100n).toString().padStart(2, '0')}%`;
}

const launchStatusText: Record<CoordinatedLaunchReceipt['launch_status'], string> = {
  created: '已创建新低命中分析任务',
  reused_active: '已复用进行中的同源低命中分析任务',
  reused_completed: '已复用已完成的同源低命中分析结果',
  existing_terminal: '发现同源历史终态任务（未自动重跑）',
};

const overallStateText: Record<CoordinatedLaunchReceipt['overall_state'], string> = {
  queued: '排队中',
  preparing: '准备样本中',
  diagnosing: '自动诊断中',
  completed: '已完成',
  stopped: '已受控停止',
  failed: '失败',
  interrupted: '已中断',
};

export function LowHitLaunchModal({
  instance,
  target,
  fetcher,
  close,
}: {
  instance: string;
  target: LowHitLaunchTarget;
  fetcher?: typeof fetch;
  close(): void;
}) {
  const [receipt, setReceipt] = useState<CoordinatedLaunchReceipt | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const client = new SampleClient3(instance, fetcher);
  const smallSample = BigInt(target.request_count) < 30n;

  async function submitLaunch(mode: 'reuse_or_create' | 'retry') {
    setBusy(true);
    setError('');
    try {
      const result = await client.coordinatedLaunch({
        submission_key: crypto.randomUUID(),
        source: {
          source_kind: 'user_v2',
          user_run_id: target.user_run_id,
          appid: target.appid,
          expected_index_revision: target.index_revision,
          window: null,
        },
        direction: 'low_hit',
        discovery_mode: 'automatic',
        mode,
        ...(mode === 'retry' && receipt ? { previous_attempt_id: receipt.launch_id } : {}),
      });
      setReceipt(result);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  async function refreshLaunch() {
    if (!receipt) return;
    setBusy(true);
    setError('');
    try {
      setReceipt(await client.getCoordinatedLaunch(receipt.launch_id));
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Modal title="确认低命中分析" close={close}>
      <p className="notice">
        严格满足平均输入 &gt;10,000 Token（当前 {exactMeanText(target.prompt_tokens, target.request_count)}）且理想命中率 &lt;50%（当前 {exactHitRateText(target.cached_tokens, target.prompt_tokens)}）。
      </p>
      {smallSample && (
        <p className="muted">
          小样本提示：当前有效请求仅 {formatInteger(target.request_count)} 条（&lt;30 条），结论请结合实际样本范围判断。
        </p>
      )}
      <dl>
        <div><dt>租户 APPID</dt><dd>{target.appid}</dd></div>
        <div><dt>模型服务</dt><dd>{target.common_name} · {target.model_id}</dd></div>
        <div><dt>固定来源</dt><dd>{target.user_run_id} · 索引 {target.index_revision.slice(0, 12)}…</dd></div>
        <div><dt>分析范围</dt><dd>当前固定运行内完整 APPID 有效集（window: null）</dd></div>
      </dl>

      {!receipt ? (
        <div className="actions">
          <button onClick={close} disabled={busy}>取消</button>
          <button className="primary" disabled={busy} onClick={() => void submitLaunch('reuse_or_create')}>
            {busy ? '正在协调提交…' : '确认提交低命中分析'}
          </button>
        </div>
      ) : (
        <div className="v2-pad">
          <p><strong>{launchStatusText[receipt.launch_status]}</strong></p>
          <p>
            状态：{overallStateText[receipt.overall_state]} · 协调单 {receipt.launch_id} · 第 {receipt.attempt_number} 次尝试
          </p>
          <p className="muted">
            准备任务 {receipt.preparation_id}（{receipt.preparation_state}）
            {receipt.task_id ? ` · 诊断任务 ${receipt.task_id}（${receipt.diagnosis_state ?? 'queued'}）` : ''}
          </p>
          {receipt.reason_code && <p role="alert">原因码：{receipt.reason_code}</p>}
          {receipt.stop_diagnostics && (
            <details>
              <summary>查看结构化停止诊断（不含请求原文）</summary>
              <pre>{JSON.stringify(receipt.stop_diagnostics, null, 2)}</pre>
            </details>
          )}
          <div className="actions">
            <button disabled={busy} onClick={() => void refreshLaunch()}>刷新任务状态</button>
            {(receipt.report_ready || receipt.task_id) && (
              <a className="btn primary" href={`#/analysis${receipt.task_id ? `?task=${encodeURIComponent(receipt.task_id)}` : ''}`} onClick={close}>
                打开异常分析结果 →
              </a>
            )}
            {receipt.retry_allowed && (
              <button disabled={busy} onClick={() => void submitLaunch('retry')}>
                显式重试分析
              </button>
            )}
            <button onClick={close}>关闭</button>
          </div>
        </div>
      )}
      {error && <p role="alert">{error}</p>}
    </Modal>
  );
}
