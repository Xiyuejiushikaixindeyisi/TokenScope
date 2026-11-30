/* Generated from verified V4.1 eight-models-r2; do not edit. */

export type ModelId =
  | "GLM-5.2"
  | "Qwen3.6-27B"
  | "DeepSeek-V4-Flash-0731"
  | "DeepSeek-V4.1-Flash"
  | "GLM-5.3"
  | "GLM-5.3-Flash"
  | "Qwen3.8-27B"
  | "Qwen3.8-Flash-Next";
export type ModelStandardName = string;
export type NowEnd = string;
export type NowFileRef = string;
export type NowStart = string;
export type PreFileRef = string;
export type PreStart = string;
export type SourceTimezone = "UTC";
export type SubmissionKey = string;

export interface Submit {
  model_id: ModelId;
  model_standard_name: ModelStandardName;
  now_end: NowEnd;
  now_file_ref: NowFileRef;
  now_start: NowStart;
  pre_file_ref: PreFileRef;
  pre_start: PreStart;
  source_timezone?: SourceTimezone;
  submission_key: SubmissionKey;
}
