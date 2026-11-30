import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { beforeEach, expect, test, vi } from 'vitest';
import { V2Client, validateV2 } from '../../src/api/v2/client';
import { UserMonitor } from '../../src/features/v2/UserMonitor';
import examples from '../../../../docs/contracts/user-monitoring-v2/2.1.0/examples.json';
import oldExamples from '../../../../docs/contracts/user-monitoring-v2/2.0.0/examples.json';

const mocks = vi.hoisted(() => ({ snapshot: vi.fn() }));
vi.mock('../../src/api/client', async importOriginal => ({
  ...(await importOriginal<object>()),
  getJson: mocks.snapshot,
}));
vi.mock('../../src/features/overview/Overview', () => ({ Overview: () => null }));
vi.mock('../../src/features/distributions/Distributions', () => ({ Distributions: () => null }));
vi.mock('../../src/features/requests/Requests', () => ({ Requests: () => null }));
vi.mock('../../src/features/exports/Exports', () => ({ Exports: () => null }));
vi.mock('../../src/features/signals/Signals', () => ({ Signals: () => null }));
vi.mock('../../src/features/v2/Ranking', () => ({ Ranking: () => null }));
vi.mock('../../src/features/v2/TTFT', () => ({
  TTFT: ({ receipt, appid }: { receipt: { user_run_id: string }; appid: string }) => (
    <p data-testid="shown">{receipt.user_run_id}/{appid}</p>
  ),
}));

const discoveryPage = validateV2(
  'user',
  'DiscoveryPage',
  examples.find(e => e.model === 'DiscoveryPage')!.value,
);
const ranking = validateV2(
  'user',
  'Ranking',
  oldExamples.find(e => e.model === 'Ranking' && e.valid)!.value,
);
const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });

function mountUserMonitor(mode: 'v2' | 'legacy_v1_compat') {
  const entry = structuredClone(discoveryPage.entries[0]!);
  entry.source.user_run_id = 'ur-prov-test';
  entry.source.base_run_id = 'base-prov-test';
  entry.source.model_id = 'GLM-5.2';
  entry.source.common_name = 'GLM-V5.2';
  entry.appid = 'app_glm_repair';
  entry.is_default = true;

  mocks.snapshot.mockResolvedValue({
    identity: { run_id: entry.source.base_run_id, appid: entry.appid, model_id: entry.source.model_id },
    metrics: {
      request_count: '4',
      ideal_hit_rate: 0.75,
      totals: {
        json_tokens: '1000',
        prompt_tokens: '800',
        ideal_cached_input_tokens: '600',
        ideal_compute_input_tokens: '200',
        completion_tokens: '50',
      },
    },
    provenance: {
      settings: { model_id: entry.source.model_id, block_size: '128', cp_world_size: '1', mtp: true },
      data_range_utc: { start: '2026-11-30T07:00:00.000000000Z', end: '2026-11-30T08:00:00.000000000Z' },
      runtime: {},
    },
    quality: { file_quality: { skipped_rows: '1' }, group_quality: { valid_requests: '4' } },
  });

  const provenanceUrls: URL[] = [];
  const fetcher = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    expect(init?.method).toBe('GET');
    const url = new URL(String(input), 'http://localhost');
    const path = url.pathname;
    if (path === '/monitoring/user-v2/runs') {
      return json({ ...discoveryPage, entries: [entry], total: '1', next_offset: null });
    }
    if (path === `/monitoring/user-v2/runs/${entry.source.user_run_id}`) {
      return json({
        service_instance_id: discoveryPage.service_instance_id,
        user_run_id: entry.source.user_run_id,
        base_run_id: entry.source.base_run_id,
        model_id: entry.source.model_id,
        common_name: entry.source.common_name,
        index_revision: entry.source.index_revision,
        state: entry.state,
        error_code: null,
      });
    }
    if (path === `/monitoring/user-v2/runs/${entry.source.user_run_id}/rankings`) {
      return json({
        ...ranking,
        service_instance_id: discoveryPage.service_instance_id,
        user_run_id: entry.source.user_run_id,
        common_name: entry.source.common_name,
        index_revision: entry.source.index_revision,
        rows: ranking.rows.map(r => ({ ...r, appid: entry.appid })),
      });
    }
    if (path === `/monitoring/user-v2/runs/${entry.source.user_run_id}/quality-provenance`) {
      provenanceUrls.push(url);
      const scope = url.searchParams.get('scope') ?? 'file';
      const appid = url.searchParams.get('appid');
      // Mirror backend strict validation in src/tokenscope/monitoring/views.py
      if (scope === 'file' && appid !== null) {
        return json(
          { error: { code: 'INVALID_ARGUMENT', message: 'appid must be omitted when scope=file' } },
          422,
        );
      }
      if (scope === 'appid' && !appid) {
        return json(
          { error: { code: 'INVALID_ARGUMENT', message: 'appid is required when scope=appid' } },
          422,
        );
      }
      if (scope === 'file') {
        if (mode === 'legacy_v1_compat') {
          return json({
            service_instance_id: discoveryPage.service_instance_id,
            provenance_version: 'legacy_v1_compat',
            scope: 'file',
            base_run_id: entry.source.base_run_id,
            user_run_id: entry.source.user_run_id,
            index_revision: entry.source.index_revision,
            appid: null,
            records_read: '10',
            encoded_valid: '9',
            skipped_rows: '1',
            duplicate_hash_id_rows: '0',
            unattributed_file_skips_in_file_scope: false,
            rejected_by_stage: { csv: null, syntax: null, schema: null, encoding: '0' },
            normalization: {
              rule_version: null,
              repaired_fields: [],
              syntax_repaired_leading_zero: null,
              repaired_and_encoded: null,
              repaired_then_rejected_schema: null,
              repaired_then_rejected_encoding: null,
            },
          });
        }
        return json({
          service_instance_id: discoveryPage.service_instance_id,
          provenance_version: 'quality-provenance-2',
          scope: 'file',
          base_run_id: entry.source.base_run_id,
          user_run_id: entry.source.user_run_id,
          index_revision: entry.source.index_revision,
          appid: null,
          records_read: '10',
          encoded_valid: '9',
          skipped_rows: '1',
          duplicate_hash_id_rows: '0',
          unattributed_file_skips_in_file_scope: false,
          rejected_by_stage: { csv: '0', syntax: '1', schema: '0', encoding: '0' },
          normalization: {
            rule_version: 'leading-zero-v1',
            repaired_fields: ['temperature', 'top_p'],
            syntax_repaired_leading_zero: '2',
            repaired_and_encoded: '2',
            repaired_then_rejected_schema: '0',
            repaired_then_rejected_encoding: '0',
          },
        });
      }
      if (mode === 'legacy_v1_compat') {
        return json({
          service_instance_id: discoveryPage.service_instance_id,
          provenance_version: 'legacy_v1_compat',
          scope: 'appid',
          base_run_id: entry.source.base_run_id,
          user_run_id: entry.source.user_run_id,
          index_revision: entry.source.index_revision,
          appid,
          records_read: null,
          encoded_valid: '4',
          skipped_rows: null,
          duplicate_hash_id_rows: '0',
          unattributed_file_skips_in_file_scope: true,
          rejected_by_stage: { csv: null, syntax: null, schema: null, encoding: '0' },
          normalization: {
            rule_version: null,
            repaired_fields: [],
            syntax_repaired_leading_zero: null,
            repaired_and_encoded: null,
            repaired_then_rejected_schema: null,
            repaired_then_rejected_encoding: null,
          },
        });
      }
      return json({
        service_instance_id: discoveryPage.service_instance_id,
        provenance_version: 'quality-provenance-2',
        scope: 'appid',
        base_run_id: entry.source.base_run_id,
        user_run_id: entry.source.user_run_id,
        index_revision: entry.source.index_revision,
        appid,
        records_read: null,
        encoded_valid: '4',
        skipped_rows: null,
        duplicate_hash_id_rows: '0',
        unattributed_file_skips_in_file_scope: true,
        rejected_by_stage: { csv: null, syntax: null, schema: null, encoding: '0' },
        normalization: {
          rule_version: 'leading-zero-v1',
          repaired_fields: ['temperature', 'top_p'],
          syntax_repaired_leading_zero: '2',
          repaired_and_encoded: '2',
          repaired_then_rejected_schema: null,
          repaired_then_rejected_encoding: '0',
        },
      });
    }
    return json({ error: { code: 'RESOURCE_NOT_FOUND', message: `Unexpected ${path}` } }, 404);
  });

  const view = render(
    <UserMonitor api={new V2Client(discoveryPage.service_instance_id, fetcher)} page="users" />,
  );
  return { ...view, provenanceUrls };
}

beforeEach(() => {
  localStorage.clear();
  history.replaceState(null, '', '#/users');
  HTMLDialogElement.prototype.showModal = function () { this.open = true; };
  HTMLDialogElement.prototype.close = function () { this.open = false; };
});

test('expanding 数据质量与版本 sends valid scope=file (no appid) and scope=appid queries and renders quality-provenance-2', async () => {
  const { provenanceUrls } = mountUserMonitor('v2');
  await screen.findByText('ur-prov-test/app_glm_repair');
  expect(provenanceUrls).toHaveLength(0);

  const summary = screen.getByText('数据质量与版本');
  const details = summary.closest('details') as HTMLDetailsElement;
  details.open = true;
  fireEvent(details, new Event('toggle'));

  await screen.findByText(/质量来源版本：quality-provenance-2 · 范围：整文件（file）/);
  await waitFor(() => expect(provenanceUrls).toHaveLength(2));

  const fileUrl = provenanceUrls.find(u => u.searchParams.get('scope') === 'file');
  const appUrl = provenanceUrls.find(u => u.searchParams.get('scope') === 'appid');
  expect(fileUrl).toBeDefined();
  expect(fileUrl!.searchParams.has('appid')).toBe(false);
  expect(appUrl).toBeDefined();
  expect(appUrl!.searchParams.get('appid')).toBe('app_glm_repair');

  expect(screen.getByText('整文件总读取：10 · 成功编码：9 · 跳过行：1')).toBeVisible();
  expect(
    screen.getByText('整文件分阶段拒收 — CSV：0 · 语法：1 · Schema：0 · 编码：0'),
  ).toBeVisible();
  expect(
    screen.getByText(
      '整文件定向补零（leading-zero-v1，仅 temperature/top_p）：共纠正 2 条（成功编码 2 · 纠正后 Schema 拒收 0 · 纠正后编码拒收 0）',
    ),
  ).toBeVisible();
  expect(
    screen.getByText(
      /当前 APPID（app_glm_repair）口径：成功编码 4 · 编码阶段拒收 0 · 重复 hash_id 行 0/,
    ),
  ).toBeVisible();
  expect(
    screen.getByText(
      '当前 APPID 定向补零（leading-zero-v1）：共纠正 2 条（成功编码 2 · 纠正后编码拒收 0）',
    ),
  ).toBeVisible();
  expect(screen.queryByText(/分阶段质量来源暂不可用/)).not.toBeInTheDocument();
});

test('expanding 数据质量与版本 renders legacy_v1_compat cleanly without 422 or invented zeros', async () => {
  const { provenanceUrls } = mountUserMonitor('legacy_v1_compat');
  await screen.findByText('ur-prov-test/app_glm_repair');

  const details = screen.getByText('数据质量与版本').closest('details') as HTMLDetailsElement;
  details.open = true;
  fireEvent(details, new Event('toggle'));

  await screen.findByText(
    /历史运行兼容口径（未记录定向补零与细粒度阶段拆分） · 范围：整文件（file）/,
  );
  expect(provenanceUrls).toHaveLength(2);
  expect(provenanceUrls.every(u => u.searchParams.has('scope'))).toBe(true);
  expect(
    screen.getByText('整文件分阶段拒收 — CSV：— · 语法：— · Schema：— · 编码：0'),
  ).toBeVisible();
  expect(screen.queryByText(/定向补零（/)).not.toBeInTheDocument();
  expect(screen.queryByText(/分阶段质量来源暂不可用/)).not.toBeInTheDocument();
});
