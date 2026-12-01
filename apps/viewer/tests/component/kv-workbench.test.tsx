import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { KvWorkbench } from '../../src/features/kv/KvWorkbench';
import type { V2Client } from '../../src/api/v2/client';

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

function mockKvFetch() {
  const responses: Record<string, unknown> = {
    '/monitoring/kv-workbench/layouts': {
      schema_version: 'kv-workbench-1.0.0',
      service_instance_id: 'svc-kv-1',
      capacity_unit: 'decimal_gb_1e9_bytes',
      charge_scope: 'single_logical_instance_reusable_payload',
      layouts: [
        {
          layout_id: 'glm53-mla-core-v1',
          model_id: 'GLM-5.3',
          status: 'verified_payload',
          reason_code: null,
          default_block_size: 128,
          model_revision: 'main',
          config_path: 'models/GLM-5.3/config.json',
          config_sha256: 'a'.repeat(64),
          architecture: 'GlmMoeDsaForCausalLM',
          layout_kind: 'mla_dsa',
          components: [
            {
              name: 'mla_kv_latent_and_kpe',
              scope: 'per_token',
              layers: 78,
              quantizable: true,
              elements_per_token_per_layer: 576,
              bytes_per_checkpoint_fixed: null,
              fixed_dtype: null,
              formula: '78 * (512 + 64) * bytes(dtype)',
              note: null,
            },
          ],
          include_draft_components: false,
          first_batch_target: true,
          caveat: null,
        },
      ],
    },
    '/monitoring/kv-workbench/catalog': {
      schema_version: 'kv-workbench-1.0.0',
      service_instance_id: 'svc-kv-1',
      catalog_revision: '1',
      total: '1',
      next_offset: null,
      entries: [
        {
          analysis_id: 'kva-demo1',
          plan_id: 'kvp-demo1',
          model_id: 'GLM-5.3',
          model_standard_name: 'GLM-V5.3-MA',
          window_coverage: 'full_2h',
          window_start_utc: '2025-11-24T10:00:00Z',
          window_end_utc: '2025-11-24T12:00:00Z',
          selected_uuids: ['u-rep'],
          facts_digest: 'b'.repeat(64),
          manifest_sha256: 'c'.repeat(64),
        },
      ],
    },
    '/monitoring/kv-workbench/analyses/kva-demo1/instances/u-rep/data': {
      schema_version: 'kv-workbench-1.0.0',
      service_instance_id: 'svc-kv-1',
      analysis_id: 'kva-demo1',
      facts_digest: 'b'.repeat(64),
      instance_uuid: 'u-rep',
      model_id: 'GLM-5.3',
      model_standard_name: 'GLM-V5.3-MA',
      window_coverage: 'full_2h',
      window_start_utc: '2025-11-24T10:00:00Z',
      window_end_utc: '2025-11-24T12:00:00Z',
      window_seconds: '7200',
      effective_block_size: '128',
      mtp: false,
      layout_id: 'glm53-mla-core-v1',
      layout_status: 'verified_payload',
      request_count_e: '12',
      total_local_input_tokens: '3840',
      total_output_tokens: '240',
      mean_local_input_tokens: 320,
      ideal_hit_tokens: '2048',
      ideal_hit_rate: 0.5333,
      real_hit_tokens: '1500',
      real_input_tokens: '3840',
      real_hit_rate: 0.3906,
      paired_real_hit_rate: 0.3906,
      paired_ideal_hit_rate: 0.5333,
      unique_block_count: '14',
      one_shot_block_count: '7',
      one_shot_block_ratio: 0.5,
      reuse_interval_cdf: {
        kind: 'reuse_interval',
        total_count: '12',
        zero_count: '0',
        one_shot_excluded_count: '7',
        p50_ns: '30000000000',
        p90_ns: '120000000000',
        p95_ns: '180000000000',
        display_downsampled: false,
        points: [
          { x_ns: '10000000000', cumulative_count: '4', total_count: '12', cumulative_ratio: 0.33 },
          { x_ns: '120000000000', cumulative_count: '12', total_count: '12', cumulative_ratio: 1.0 },
        ],
      },
      active_span_cdf: {
        kind: 'active_span',
        total_count: '7',
        zero_count: '0',
        one_shot_excluded_count: '7',
        p50_ns: '1800000000000',
        p90_ns: '3600000000000',
        p95_ns: '3600000000000',
        display_downsampled: false,
        points: [
          { x_ns: '1800000000000', cumulative_count: '4', total_count: '7', cumulative_ratio: 0.57 },
          { x_ns: '3600000000000', cumulative_count: '7', total_count: '7', cumulative_ratio: 1.0 },
        ],
      },
    },
    '/monitoring/kv-workbench/analyses/kva-demo1/instances/u-rep/appids': {
      schema_version: 'kv-workbench-1.0.0',
      service_instance_id: 'svc-kv-1',
      analysis_id: 'kva-demo1',
      instance_uuid: 'u-rep',
      total_requests: '12',
      total_input_tokens: '3840',
      rows: [
        {
          appid: 'agent-hot',
          request_count: '8',
          request_share: 0.67,
          input_tokens: '2560',
          ideal_hit_tokens: '2048',
          ideal_hit_rate: 0.8,
          unique_block_count: '10',
          one_shot_block_count: '1',
          one_shot_block_ratio: 0.1,
          hotspot_chain_count: '1',
          hotspot_working_set_blocks: '2',
          reuse_interval_p50_ns: '30000000000',
          reuse_interval_p90_ns: '120000000000',
          active_span_p50_ns: '3600000000000',
          active_span_p90_ns: '3600000000000',
          traffic_archetype: 'high_freq_short_interval',
        },
        {
          appid: 'scan-cold',
          request_count: '4',
          request_share: 0.33,
          input_tokens: '1280',
          ideal_hit_tokens: '0',
          ideal_hit_rate: 0,
          unique_block_count: '4',
          one_shot_block_count: '4',
          one_shot_block_ratio: 1.0,
          hotspot_chain_count: '0',
          hotspot_working_set_blocks: '0',
          reuse_interval_p50_ns: null,
          reuse_interval_p90_ns: null,
          active_span_p50_ns: null,
          active_span_p90_ns: null,
          traffic_archetype: 'high_one_shot_cold',
        },
      ],
    },
    '/monitoring/kv-workbench/analyses/kva-demo1/instances/u-rep/hotspots': {
      schema_version: 'kv-workbench-1.0.0',
      service_instance_id: 'svc-kv-1',
      analysis_id: 'kva-demo1',
      instance_uuid: 'u-rep',
      appid_filter: null,
      sort: 'credited_tokens',
      total: '1',
      next_offset: null,
      total_credited_tokens_all_chains: '2048',
      rows: [
        {
          hotspot_id: 'hs-1',
          prefix_digest: 'd'.repeat(64),
          primary_appid: 'agent-hot',
          appid_counts: { 'agent-hot': '8' },
          full_prefix_blocks: '2',
          full_prefix_tokens: '256',
          incremental_blocks: '2',
          request_access_count: '8',
          reuse_count: '7',
          ideal_credited_tokens: '2048',
          reuse_interval_p90_ns: '120000000000',
          label: 'HOT_AGENT_TOOLS',
          example_source_role: 'pre',
          example_source_record_index: '1',
          example_hash_id: 'h-1',
        },
      ],
    },
  };

  vi.stubGlobal(
    'fetch',
    vi.fn(async (input: RequestInfo | URL) => {
      const url = String(input);
      const pathOnly = url.split('?')[0]!;
      const body = responses[pathOnly];
      if (!body) {
        return new Response(JSON.stringify({ error: { code: 'NOT_FOUND', message: pathOnly } }), {
          status: 404,
          headers: { 'Content-Type': 'application/json' },
        });
      }
      return new Response(JSON.stringify(body), {
        status: 200,
        headers: { 'Content-Type': 'application/json' },
      });
    }),
  );
}

describe('KvWorkbench V5 R2', () => {
  it('renders onboarding guide, term tooltips, Page 1 CDFs, APPID table, and hotspots', async () => {
    mockKvFetch();
    const fakeApi = { instance: 'svc-kv-1', request: vi.fn().mockResolvedValue({ entries: [] }) } as unknown as V2Client;
    render(<KvWorkbench api={fakeApi} page="ma/kv-data" />);

    expect(screen.getByText(/1 分钟读懂 KV 同事工作台/)).toBeVisible();
    await waitFor(() => {
      expect(screen.getByText('53.33%')).toBeVisible();
    });
    expect(screen.getAllByText('agent-hot').length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText('scan-cold')).toBeVisible();
    expect(screen.getByText('hs-1')).toBeVisible();

    const termBtn = screen.getByRole('button', { name: /复用间隔 CDF.*解释/ });
    fireEvent.click(termBtn);
    expect(screen.getByRole('tooltip')).toHaveTextContent(/通俗含义/);
  });

  it('renders Page 2 layout FP16 bytes/block accurately from components', async () => {
    mockKvFetch();
    const fakeApi = { instance: 'svc-kv-1', request: vi.fn().mockResolvedValue({ entries: [] }) } as unknown as V2Client;
    render(<KvWorkbench api={fakeApi} page="ma/kv-eviction" />);

    await waitFor(() => {
      expect(screen.getByText(/11,501,568 B/)).toBeVisible();
    });
    expect(screen.getAllByText(/Block 128/).length).toBeGreaterThanOrEqual(2);
    // V5.1 presets cover 32 GB to 2 TB plus custom GB input
    expect(screen.getByRole('button', { name: '32 GB' })).toBeVisible();
    expect(screen.getByRole('button', { name: '1 TB' })).toBeVisible();
    expect(screen.getByRole('button', { name: '2 TB' })).toBeVisible();
    const customInput = screen.getByLabelText('驱逐自定义容量 GB');
    fireEvent.change(customInput, { target: { value: '96' } });
    fireEvent.click(screen.getByRole('button', { name: '添加' }));
    expect(screen.getByRole('button', { name: '96 GB' })).toBeVisible();
  });

  it('renders Page 3 three-mode retention strategy tabs and V6 roadmap note', async () => {
    mockKvFetch();
    const fakeApi = { instance: 'svc-kv-1', request: vi.fn().mockResolvedValue({ entries: [] }) } as unknown as V2Client;
    render(<KvWorkbench api={fakeApi} page="ma/kv-retention" />);

    await waitFor(() => {
      expect(screen.getByRole('tab', { name: /自动抗扫描保护/ })).toBeVisible();
    });
    expect(screen.getByRole('tab', { name: /按 APPID 差异化保护/ })).toBeVisible();
    expect(screen.getByRole('tab', { name: /硬 TTL 回收成本对照/ })).toBeVisible();

    fireEvent.click(screen.getByRole('tab', { name: /按 APPID 差异化保护/ }));
    expect(screen.getByRole('button', { name: /运行分 APPID 差异化保护仿真/ })).toBeVisible();
    expect(screen.getByText(/V6_TIERED_NOT_ENABLED/)).toBeVisible();
  });
});
