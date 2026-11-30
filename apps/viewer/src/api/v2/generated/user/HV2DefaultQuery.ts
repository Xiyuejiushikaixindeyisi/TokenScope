/* Generated from verified V4.1 eight-models-r2; do not edit. */

export type CommonName = string | null;
export type ModelId =
  | (
      | "GLM-5.2"
      | "Qwen3.6-27B"
      | "DeepSeek-V4-Flash-0731"
      | "DeepSeek-V4.1-Flash"
      | "GLM-5.3"
      | "GLM-5.3-Flash"
      | "Qwen3.8-27B"
      | "Qwen3.8-Flash-Next"
    )
  | null;
export type Revision = string | null;

export interface DefaultQuery {
  common_name?: CommonName;
  model_id?: ModelId;
  revision?: Revision;
}
