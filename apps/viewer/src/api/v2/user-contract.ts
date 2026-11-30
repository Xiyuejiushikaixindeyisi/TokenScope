import contract from './generated/user/hv2.openapi.json';
import legacy from './generated/user/legacy.openapi.json';
import { resolvedOperationSignature } from './openapi-equivalence';
import { ProtocolError } from '../validate';
type Document = { paths?: Record<string, Record<string, unknown>>; components?: { schemas?: Record<string, unknown> } };
const V22_ADDITIVE_PATHS = new Set([
    '/monitoring/user-v2/global-rankings',
    '/monitoring/user-v2/runs/{user_run_id}/quality-provenance',
]);
export function assertUserContract(document: Document) {
    const operations = (d: Document) => Object.entries(d.paths ?? {}).filter(([p]) => p.startsWith('/monitoring/user-v2/')).flatMap(([p, methods]) => Object.entries(methods).filter(([m]) => ['get', 'post'].includes(m)).map(([m, o]) => ({ p, m, o })));
    const actualOps = operations(document);
    const v22Ops = actualOps.filter(({ p, m }) => m === 'get' && V22_ADDITIVE_PATHS.has(p));
    const baseOps = actualOps.filter(({ p, m }) => !(m === 'get' && V22_ADDITIVE_PATHS.has(p)));
    if (baseOps.length !== 14) throw new ProtocolError('用户2.1.0接口操作不完整');
    if (v22Ops.length !== 0 && v22Ops.length !== 2) throw new ProtocolError('用户2.2.0扩展接口操作不完整');
    for (const { p, o } of v22Ops) {
        const op = o as { 'x-user-contract-version'?: string; parameters?: Array<{ name?: string; required?: boolean }> };
        if (op['x-user-contract-version'] !== '2.2.0') throw new ProtocolError(`用户2.2.0版本标记失配 ${p}`);
        if (!op.parameters?.some(param => param.name === 'X-TokenScope-Instance-Id' && param.required)) {
            throw new ProtocolError(`用户2.2.0缺少实例头 ${p}`);
        }
    }
    for (const { p, m, o } of operations(contract)) {
        const actual = document.paths?.[p]?.[m];
        if (resolvedOperationSignature(actual, document.components?.schemas ?? {}) !== resolvedOperationSignature(o, contract.components.schemas)) throw new ProtocolError(`用户2.1.0契约失配 ${m} ${p}`);
    }
    // The version marker alone changes on the original nine operations.
    const oldOperations = operations(legacy);
    if (oldOperations.length !== 9) throw new ProtocolError('旧用户契约不完整');
    for (const { p, m, o } of oldOperations) {
        const upgraded = { ...(o as object), 'x-user-contract-version': '2.1.0' };
        if (resolvedOperationSignature(document.paths?.[p]?.[m], document.components?.schemas ?? {}) !== resolvedOperationSignature(upgraded, legacy.components.schemas)) throw new ProtocolError(`用户旧操作不兼容 ${m} ${p}`);
    }
}
