import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, it, vi } from 'vitest';
import { Overview } from '../../src/features/overview/Overview';
import { Ranking } from '../../src/features/v2/Ranking';
import { LowHitLaunchModal } from '../../src/features/v2/LowHitLaunchModal';
import { isLongLowRecommended } from '../../src/features/v2/numbers';
import { V2Client } from '../../src/api/v2/client';
import { assertUserContract } from '../../src/api/v2/user-contract';
import { validateDto } from '../../src/api/validate';
import hv2Contract from '../../src/api/v2/generated/user/hv2.openapi.json';
import type { GlobalRankingPage } from '../../src/api/v2/v22-contracts';

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });

const baseSnapshot = (name = 'snapshot-normal') =>
  validateDto(
    'ViewSnapshot',
    JSON.parse(
      readFileSync(
        resolve(process.cwd(), '../../docs/contracts/examples/monitoring-view-s0', name + '.json'),
        'utf8',
      ),
    ),
  );

const sampleGlobalPage: GlobalRankingPage = {
  service_instance_id: 'svc-v5',
  contract_version: '2.2.0',
  catalog_revision: '7',
  default_policy: 'latest_registered_published_run_per_appid_model_service',
  bin_width: 5000,
  sort: 'mean_input_tokens',
  direction: 'desc',
  total: '2',
  next_offset: null,
  coverage: {
    status: 'complete',
    published_user_runs: '3',
    default_group_count: '2',
    unbound_base_runs_count: '0',
    corrupted_or_pending_runs_count: '0',
    available_services: [
      { common_name: 'GLM-V5.2', model_id: 'GLM-5.2', default_group_count: '1' },
      { common_name: 'Qwen-V3.6', model_id: 'Qwen3.6-27B', default_group_count: '1' },
    ],
  },
  rows: [
    {
      source: {
        user_run_id: 'uv2.run-glm',
        base_run_id: 'run-glm',
        model_id: 'GLM-5.2',
        common_name: 'GLM-V5.2',
        index_revision: 'a'.repeat(64),
        input_sha256: 'b'.repeat(64),
        manifest_sha256: 'c'.repeat(64),
        settings_sha256: 'd'.repeat(64),
        encoder_identity: 'GLM-5.2@rev1',
        asset_identity: 'asset-1',
        file_observed_time_range_utc: ['2026-11-25T08:00:00Z', '2026-11-25T09:00:00Z'],
      },
      appid: 'aidevenv',
      registration_order: '2',
      is_default: true,
      history_run_count: '2',
      request_count: '2',
      total_prompt_tokens: '30000',
      total_ideal_cached_tokens: '6000',
      total_ideal_compute_tokens: '24000',
      mean_input_tokens: { numerator: '30000', denominator: '2' },
      ideal_hit_rate: 0.2,
      ideal_hit_rate_exact: { numerator: '6000', denominator: '30000' },
      prompt_p90: '16000',
      typical_compute_tokens: { numerator: '12000', denominator: '1' },
      representative_bin: {
        lower: '10000',
        upper: '15000',
        count: '2',
        sum_compute_tokens: '24000',
        share: 1,
        mean: { numerator: '24000', denominator: '2' },
      },
      tie_count: '1',
      long_low_recommendation: {
        recommended: true,
        rule_version: 'long-low-v1',
        mean_gt_10000: true,
        hit_lt_50pct: true,
        sample_count: '2',
        small_sample_notice: true,
      },
    },
    {
      source: {
        user_run_id: 'uv2.run-qwen',
        base_run_id: 'run-qwen',
        model_id: 'Qwen3.6-27B',
        common_name: 'Qwen-V3.6',
        index_revision: 'e'.repeat(64),
        input_sha256: 'f'.repeat(64),
        manifest_sha256: '1'.repeat(64),
        settings_sha256: '2'.repeat(64),
        encoder_identity: 'Qwen3.6-27B@rev1',
        asset_identity: 'asset-2',
        file_observed_time_range_utc: ['2026-11-25T08:00:00Z', '2026-11-25T09:00:00Z'],
      },
      appid: 'healthy-app',
      registration_order: '3',
      is_default: true,
      history_run_count: '1',
      request_count: '10',
      total_prompt_tokens: '20000',
      total_ideal_cached_tokens: '15000',
      total_ideal_compute_tokens: '5000',
      mean_input_tokens: { numerator: '20000', denominator: '10' },
      ideal_hit_rate: 0.75,
      ideal_hit_rate_exact: { numerator: '15000', denominator: '20000' },
      prompt_p90: '2500',
      typical_compute_tokens: { numerator: '500', denominator: '1' },
      representative_bin: {
        lower: '0',
        upper: '5000',
        count: '10',
        sum_compute_tokens: '5000',
        share: 1,
        mean: { numerator: '5000', denominator: '10' },
      },
      tie_count: '1',
      long_low_recommendation: {
        recommended: false,
        rule_version: 'long-low-v1',
        mean_gt_10000: false,
        hit_lt_50pct: false,
        sample_count: '10',
        small_sample_notice: true,
      },
    },
  ],
};

beforeEach(() => {
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };
});

it('Overview replaces card 3 with exact BigInt mean input tokens while retaining json_tokens in exact-values', () => {
  const s = baseSnapshot('snapshot-normal');
  s.metrics.request_count = '3';
  s.metrics.totals.prompt_tokens = '30001';
  const { container } = render(<Overview snapshot={s} />);
  const cards = container.querySelectorAll('.metric');
  expect(cards).toHaveLength(6);
  expect(cards[2]).toHaveTextContent('请求平均输入长度');
  expect(cards[2]).toHaveTextContent('10,000.33Token');
  expect(container.querySelector('.exact-values')).toHaveTextContent('原始 JSON Token');

  const zeroPrompt = baseSnapshot('snapshot-null-rate');
  zeroPrompt.metrics.request_count = '0';
  zeroPrompt.metrics.totals.prompt_tokens = '0';
  const r2 = render(<Overview snapshot={zeroPrompt} />);
  expect(r2.container.querySelectorAll('.metric')[2]).toHaveTextContent('—');
});

it('exact BigInt long-low recommendation threshold enforces strict inequalities', () => {
  expect(isLongLowRecommended('1', '10000', '0')).toBe(false);
  expect(isLongLowRecommended('1', '10001', '5001')).toBe(false);
  expect(isLongLowRecommended('2', '20002', '10001')).toBe(false);
  expect(isLongLowRecommended('2', '20002', '10000')).toBe(true);
  expect(isLongLowRecommended('0', '0', '0')).toBe(false);
});

it('assertUserContract accepts 2.2.0 additive operations and rejects drift', () => {
  const doc22 = structuredClone(hv2Contract) as {
    paths: Record<string, Record<string, unknown>>;
    components: { schemas: Record<string, unknown> };
  };
  doc22.paths['/monitoring/user-v2/global-rankings'] = {
    get: {
      'x-user-contract-version': '2.2.0',
      parameters: [{ name: 'X-TokenScope-Instance-Id', in: 'header', required: true }],
    },
  };
  doc22.paths['/monitoring/user-v2/runs/{user_run_id}/quality-provenance'] = {
    get: {
      'x-user-contract-version': '2.2.0',
      parameters: [{ name: 'X-TokenScope-Instance-Id', in: 'header', required: true }],
    },
  };
  expect(() => assertUserContract(doc22)).not.toThrow();

  const drift = structuredClone(doc22);
  (drift.paths['/monitoring/user-v2/global-rankings']!.get as Record<string, unknown>)['x-user-contract-version'] = '2.1.0';
  expect(() => assertUserContract(drift)).toThrow();

  const partial = structuredClone(doc22);
  delete partial.paths['/monitoring/user-v2/runs/{user_run_id}/quality-provenance'];
  expect(() => assertUserContract(partial)).toThrow();
});

it('Global Ranking queries /global-rankings by mean_input_tokens desc, retries catalog conflict, and triggers actions', async () => {
  const selectGlobal = vi.fn();
  const onConfirmLowHit = vi.fn();
  const fetcher = vi.fn()
    .mockResolvedValueOnce(json({ error: { code: 'CATALOG_REVISION_CONFLICT', message: 'stale' } }, 409))
    .mockResolvedValue(json(sampleGlobalPage));
  render(
    <Ranking
      api={new V2Client('svc-v5', fetcher)}
      globalMode
      active
      selectGlobal={selectGlobal}
      onConfirmLowHit={onConfirmLowHit}
    />,
  );
  await screen.findByText('aidevenv');
  expect(fetcher).toHaveBeenCalledTimes(2);
  expect(String(fetcher.mock.calls[0]?.[0])).toContain('/monitoring/user-v2/global-rankings');
  expect(String(fetcher.mock.calls[0]?.[0])).toContain('sort=mean_input_tokens');
  expect(String(fetcher.mock.calls[0]?.[0])).toContain('direction=desc');
  expect(screen.getByText('推荐低命中分析')).toBeVisible();
  expect(screen.getByText('15,000.00 Token')).toBeVisible();

  fireEvent.click(screen.getAllByText('查看监控 →')[0]!);
  expect(selectGlobal).toHaveBeenCalledWith(sampleGlobalPage.rows[0]);

  fireEvent.click(screen.getByText('确认低命中分析'));
  expect(onConfirmLowHit).toHaveBeenCalledWith(sampleGlobalPage.rows[0]);
});

it('LowHitLaunchModal coordinates launch reuse and explicit retry on existing_terminal', async () => {
  const fetcher = vi.fn()
    .mockResolvedValueOnce(
      json({
        version: 'diagnostics-launch-3.1',
        service_instance_id: 'svc-v5',
        launch_id: 'launch-' + '1'.repeat(32),
        reuse_key: 'reuse:' + 'a'.repeat(64),
        launch_status: 'existing_terminal',
        attempt_number: '1',
        parent_attempt_id: null,
        overall_state: 'stopped',
        preparation_id: 'prep-' + '2'.repeat(32),
        preparation_state: 'stopped',
        task_id: null,
        diagnosis_state: null,
        reason_code: 'NO_ADMISSIBLE_SAMPLE',
        report_ready: false,
        report_url: null,
        partial_results_readable: false,
        retry_allowed: true,
        stop_diagnostics: { target_kind: 'request_input', excluded_by_node_limit_count: '2' },
      }),
    )
    .mockResolvedValueOnce(
      json({
        version: 'diagnostics-launch-3.1',
        service_instance_id: 'svc-v5',
        launch_id: 'launch-' + '3'.repeat(32),
        reuse_key: 'reuse:' + 'a'.repeat(64),
        launch_status: 'created',
        attempt_number: '2',
        parent_attempt_id: 'launch-' + '1'.repeat(32),
        overall_state: 'queued',
        preparation_id: 'prep-' + '4'.repeat(32),
        preparation_state: 'queued',
        task_id: null,
        diagnosis_state: null,
        reason_code: null,
        report_ready: false,
        report_url: null,
        partial_results_readable: false,
        retry_allowed: false,
        stop_diagnostics: null,
      }, 202),
    );

  render(
    <LowHitLaunchModal
      instance="svc-v5"
      fetcher={fetcher}
      target={{
        user_run_id: 'uv2.run-glm',
        base_run_id: 'run-glm',
        appid: 'aidevenv',
        common_name: 'GLM-V5.2',
        model_id: 'GLM-5.2',
        index_revision: 'a'.repeat(64),
        request_count: '2',
        prompt_tokens: '30000',
        cached_tokens: '6000',
      }}
      close={() => {}}
    />,
  );
  expect(screen.getByText(/小样本提示/)).toBeVisible();
  fireEvent.click(screen.getByText('确认提交低命中分析'));
  await screen.findByText(/发现同源历史终态任务/);
  expect(screen.getByText(/NO_ADMISSIBLE_SAMPLE/)).toBeVisible();

  const firstBody = JSON.parse(String(fetcher.mock.calls[0]?.[1]?.body));
  expect(firstBody.source).toEqual({
    source_kind: 'user_v2',
    user_run_id: 'uv2.run-glm',
    appid: 'aidevenv',
    expected_index_revision: 'a'.repeat(64),
    window: null,
  });
  expect(firstBody.mode).toBe('reuse_or_create');

  fireEvent.click(screen.getByText('显式重试分析'));
  await waitFor(() => expect(screen.getByText(/已创建新低命中分析任务/)).toBeVisible());
  const retryBody = JSON.parse(String(fetcher.mock.calls[1]?.[1]?.body));
  expect(retryBody.mode).toBe('retry');
  expect(retryBody.previous_attempt_id).toBe('launch-' + '1'.repeat(32));
  await act(async () => {});
});
