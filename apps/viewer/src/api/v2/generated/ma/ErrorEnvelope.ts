/* Generated from verified V4.1 eight-models-r2; do not edit. */

export type Code = string;
export type Message = string;

export interface ErrorEnvelope {
  error: Error;
}
export interface Error {
  code: Code;
  message: Message;
}
