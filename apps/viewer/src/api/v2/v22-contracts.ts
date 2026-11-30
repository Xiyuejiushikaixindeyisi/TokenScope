import type { TraceSource } from './generated/user/HV2DiscoveryPage';
import type { Fraction, ModeBin } from './generated/user';

export type GlobalSort =
  | 'mean_input_tokens'
  | 'request_count'
  | 'ideal_hit_rate'
  | 'total_ideal_compute_tokens'
  | 'typical_ideal_compute_tokens';

export interface LongLowRecommendation {
  recommended: boolean;
  rule_version: 'long-low-v1';
  mean_gt_10000: boolean;
  hit_lt_50pct: boolean;
  sample_count: string;
  small_sample_notice: boolean;
}

export interface GlobalRankRow {
  source: TraceSource;
  appid: string;
  registration_order: string;
  is_default: true;
  history_run_count: string;
  request_count: string;
  total_prompt_tokens: string;
  total_ideal_cached_tokens: string;
  total_ideal_compute_tokens: string;
  mean_input_tokens: Fraction | null;
  ideal_hit_rate: number | null;
  ideal_hit_rate_exact: Fraction | null;
  prompt_p90: string;
  typical_compute_tokens: Fraction;
  representative_bin: ModeBin;
  tie_count: string;
  long_low_recommendation: LongLowRecommendation;
}

export interface ServiceCoverageSummary {
  common_name: string;
  model_id: string;
  default_group_count: string;
}

export interface GlobalCatalogCoverage {
  status: 'complete' | 'partial_degraded';
  published_user_runs: string;
  default_group_count: string;
  unbound_base_runs_count: string;
  corrupted_or_pending_runs_count: string;
  available_services: ServiceCoverageSummary[];
}

export interface GlobalRankingPage {
  service_instance_id: string;
  contract_version: '2.2.0';
  catalog_revision: string;
  default_policy: 'latest_registered_published_run_per_appid_model_service';
  bin_width: 1000 | 2000 | 5000;
  sort: GlobalSort;
  direction: 'asc' | 'desc';
  total: string;
  next_offset: string | null;
  coverage: GlobalCatalogCoverage;
  rows: GlobalRankRow[];
}

export interface QualityProvenanceV2 {
  service_instance_id: string;
  provenance_version: 'quality-provenance-2' | 'legacy_v1_compat';
  scope: 'file' | 'appid';
  base_run_id: string;
  user_run_id: string | null;
  index_revision: string | null;
  appid: string | null;
  records_read: string | null;
  encoded_valid: string;
  skipped_rows: string | null;
  duplicate_hash_id_rows: string;
  unattributed_file_skips_in_file_scope: boolean;
  rejected_by_stage: {
    csv: string | null;
    syntax: string | null;
    schema: string | null;
    encoding: string;
  };
  normalization: {
    rule_version: 'leading-zero-v1' | null;
    repaired_fields: Array<'temperature' | 'top_p'>;
    syntax_repaired_leading_zero: string | null;
    repaired_and_encoded: string | null;
    repaired_then_rejected_schema: string | null;
    repaired_then_rejected_encoding: string | null;
  };
}

const uint = { type: 'string', pattern: '^(0|[1-9][0-9]*)$' };
const posInt = { type: 'string', pattern: '^[1-9][0-9]*$' };
const uintOrNull = { anyOf: [uint, { type: 'null' }] };
const nonEmpty = { type: 'string', minLength: 1 };
const fraction = {
  type: 'object',
  additionalProperties: false,
  required: ['numerator', 'denominator'],
  properties: { numerator: uint, denominator: posInt },
};
const modeBin = {
  type: 'object',
  additionalProperties: false,
  required: ['lower', 'upper', 'count', 'sum_compute_tokens', 'share', 'mean'],
  properties: {
    lower: uint,
    upper: posInt,
    count: posInt,
    sum_compute_tokens: uint,
    share: { type: 'number', minimum: 0, maximum: 1 },
    mean: fraction,
  },
};

export const v22Schemas = {
  GlobalRankingPage: {
    type: 'object',
    additionalProperties: false,
    required: [
      'service_instance_id',
      'contract_version',
      'catalog_revision',
      'default_policy',
      'bin_width',
      'sort',
      'direction',
      'total',
      'next_offset',
      'coverage',
      'rows',
    ],
    properties: {
      service_instance_id: nonEmpty,
      contract_version: { const: '2.2.0' },
      catalog_revision: posInt,
      default_policy: { const: 'latest_registered_published_run_per_appid_model_service' },
      bin_width: { enum: [1000, 2000, 5000] },
      sort: {
        enum: [
          'mean_input_tokens',
          'request_count',
          'ideal_hit_rate',
          'total_ideal_compute_tokens',
          'typical_ideal_compute_tokens',
        ],
      },
      direction: { enum: ['asc', 'desc'] },
      total: uint,
      next_offset: uintOrNull,
      coverage: {
        type: 'object',
        additionalProperties: false,
        required: [
          'status',
          'published_user_runs',
          'default_group_count',
          'unbound_base_runs_count',
          'corrupted_or_pending_runs_count',
          'available_services',
        ],
        properties: {
          status: { enum: ['complete', 'partial_degraded'] },
          published_user_runs: uint,
          default_group_count: uint,
          unbound_base_runs_count: uint,
          corrupted_or_pending_runs_count: uint,
          available_services: {
            type: 'array',
            items: {
              type: 'object',
              additionalProperties: false,
              required: ['common_name', 'model_id', 'default_group_count'],
              properties: {
                common_name: nonEmpty,
                model_id: nonEmpty,
                default_group_count: uint,
              },
            },
          },
        },
      },
      rows: {
        type: 'array',
        items: {
          type: 'object',
          additionalProperties: false,
          required: [
            'source',
            'appid',
            'registration_order',
            'is_default',
            'history_run_count',
            'request_count',
            'total_prompt_tokens',
            'total_ideal_cached_tokens',
            'total_ideal_compute_tokens',
            'mean_input_tokens',
            'ideal_hit_rate',
            'ideal_hit_rate_exact',
            'prompt_p90',
            'typical_compute_tokens',
            'representative_bin',
            'tie_count',
            'long_low_recommendation',
          ],
          properties: {
            source: {
              type: 'object',
              additionalProperties: false,
              required: [
                'user_run_id',
                'base_run_id',
                'model_id',
                'common_name',
                'index_revision',
                'input_sha256',
                'manifest_sha256',
                'settings_sha256',
                'encoder_identity',
                'asset_identity',
                'file_observed_time_range_utc',
              ],
              properties: {
                dataset_kind: { const: 'trace' },
                source_kind: { const: 'user_v2' },
                range_kind: nonEmpty,
                user_run_id: nonEmpty,
                base_run_id: nonEmpty,
                model_id: nonEmpty,
                common_name: nonEmpty,
                index_revision: { type: 'string', pattern: '^[0-9a-f]{64}$' },
                input_sha256: { type: 'string', pattern: '^[0-9a-f]{64}$' },
                manifest_sha256: { type: 'string', pattern: '^[0-9a-f]{64}$' },
                settings_sha256: { type: 'string', pattern: '^[0-9a-f]{64}$' },
                encoder_identity: nonEmpty,
                asset_identity: nonEmpty,
                file_observed_time_range_utc: {
                  type: 'array',
                  minItems: 2,
                  maxItems: 2,
                  items: { anyOf: [nonEmpty, { type: 'null' }] },
                },
              },
            },
            appid: nonEmpty,
            registration_order: posInt,
            is_default: { const: true },
            history_run_count: posInt,
            request_count: posInt,
            total_prompt_tokens: uint,
            total_ideal_cached_tokens: uint,
            total_ideal_compute_tokens: uint,
            mean_input_tokens: { anyOf: [fraction, { type: 'null' }] },
            ideal_hit_rate: { anyOf: [{ type: 'number', minimum: 0, maximum: 1 }, { type: 'null' }] },
            ideal_hit_rate_exact: { anyOf: [fraction, { type: 'null' }] },
            prompt_p90: uint,
            typical_compute_tokens: fraction,
            representative_bin: modeBin,
            tie_count: posInt,
            long_low_recommendation: {
              type: 'object',
              additionalProperties: false,
              required: [
                'recommended',
                'rule_version',
                'mean_gt_10000',
                'hit_lt_50pct',
                'sample_count',
                'small_sample_notice',
              ],
              properties: {
                recommended: { type: 'boolean' },
                rule_version: { const: 'long-low-v1' },
                mean_gt_10000: { type: 'boolean' },
                hit_lt_50pct: { type: 'boolean' },
                sample_count: uint,
                small_sample_notice: { type: 'boolean' },
              },
            },
          },
        },
      },
    },
  },
  QualityProvenanceV2: {
    type: 'object',
    additionalProperties: false,
    required: [
      'service_instance_id',
      'provenance_version',
      'scope',
      'base_run_id',
      'user_run_id',
      'index_revision',
      'appid',
      'records_read',
      'encoded_valid',
      'skipped_rows',
      'duplicate_hash_id_rows',
      'unattributed_file_skips_in_file_scope',
      'rejected_by_stage',
      'normalization',
    ],
    properties: {
      service_instance_id: nonEmpty,
      provenance_version: { enum: ['quality-provenance-2', 'legacy_v1_compat'] },
      scope: { enum: ['file', 'appid'] },
      base_run_id: nonEmpty,
      user_run_id: { anyOf: [nonEmpty, { type: 'null' }] },
      index_revision: { anyOf: [{ type: 'string', pattern: '^[0-9a-f]{64}$' }, { type: 'null' }] },
      appid: { anyOf: [nonEmpty, { type: 'null' }] },
      records_read: uintOrNull,
      encoded_valid: uint,
      skipped_rows: uintOrNull,
      duplicate_hash_id_rows: uint,
      unattributed_file_skips_in_file_scope: { type: 'boolean' },
      rejected_by_stage: {
        type: 'object',
        additionalProperties: false,
        required: ['csv', 'syntax', 'schema', 'encoding'],
        properties: {
          csv: uintOrNull,
          syntax: uintOrNull,
          schema: uintOrNull,
          encoding: uint,
        },
      },
      normalization: {
        type: 'object',
        additionalProperties: false,
        required: [
          'rule_version',
          'repaired_fields',
          'syntax_repaired_leading_zero',
          'repaired_and_encoded',
          'repaired_then_rejected_schema',
          'repaired_then_rejected_encoding',
        ],
        properties: {
          rule_version: { anyOf: [{ const: 'leading-zero-v1' }, { type: 'null' }] },
          repaired_fields: {
            type: 'array',
            items: { enum: ['temperature', 'top_p'] },
          },
          syntax_repaired_leading_zero: uintOrNull,
          repaired_and_encoded: uintOrNull,
          repaired_then_rejected_schema: uintOrNull,
          repaired_then_rejected_encoding: uintOrNull,
        },
      },
    },
  },
} as const;
