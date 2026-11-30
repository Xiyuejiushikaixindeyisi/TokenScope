import { useEffect, useRef, useState } from 'react';
import type { V2Client } from '../../api/v2/client';
import { segment } from '../../api/v2/client';
import { ApiError } from '../../api/client';
import type { Receipt, Ranking as RankingDto, Modes } from '../../api/v2/generated/user';
import type { DiscoveryEntry } from './user-discovery';
import type { GlobalRankingPage, GlobalRankRow } from '../../api/v2/v22-contracts';
import { formatInteger } from '../../domain/integer';
import { sortNames, fractionText, rangeQuery } from './numbers';
import { Modal, errorText, percent } from './common';

const legacySortNames = {
    request_count: sortNames.request_count,
    ideal_hit_rate: sortNames.ideal_hit_rate,
    total_ideal_compute_tokens: sortNames.total_ideal_compute_tokens,
    typical_ideal_compute_tokens: sortNames.typical_ideal_compute_tokens,
} as const;

export function Ranking({
    api,
    receipt,
    active,
    select,
    globalMode = false,
    selectGlobal,
    onConfirmLowHit,
}: {
    api: V2Client;
    receipt?: Receipt;
    active: boolean;
    select?: (appid: string) => void;
    globalMode?: boolean;
    selectGlobal?: (row: GlobalRankRow) => void;
    onConfirmLowHit?: (row: GlobalRankRow) => void;
}) {
    if (globalMode || !receipt) {
        return (
            <GlobalRankingView
                api={api}
                active={active}
                selectGlobal={selectGlobal ?? (row => select?.(row.appid))}
                onConfirmLowHit={onConfirmLowHit}
            />
        );
    }
    return <SingleRunRankingView api={api} receipt={receipt} active={active} select={select ?? (() => { })} />;
}

function GlobalRankingView({
    api,
    active,
    selectGlobal,
    onConfirmLowHit,
}: {
    api: V2Client;
    active: boolean;
    selectGlobal: (row: GlobalRankRow) => void;
    onConfirmLowHit?: ((row: GlobalRankRow) => void) | undefined;
}) {
    const [search, setSearch] = useState('');
    const [querySearch, setQuerySearch] = useState('');
    const [service, setService] = useState('');
    const [sort, setSort] = useState<keyof typeof sortNames>('mean_input_tokens');
    const [direction, setDirection] = useState<'desc' | 'asc'>('desc');
    const [width, setWidth] = useState('5000');
    const [longLowOnly, setLongLowOnly] = useState(false);
    const [draft, setDraft] = useState<Record<string, string>>({});
    const [applied, setApplied] = useState<Record<string, string>>({});
    const [offset, setOffset] = useState('0');
    const [data, setData] = useState<GlobalRankingPage | null>(null);
    const [error, setError] = useState('');
    const [rangeError, setRangeError] = useState('');
    const [busy, setBusy] = useState(false);
    const [refresh, setRefresh] = useState(0);
    const catalogRevision = useRef<string | undefined>(undefined);
    const revisionRetries = useRef(0);

    const [modeTarget, setModeTarget] = useState<{ user_run_id: string; index_revision: string; appid: string } | null>(null);
    const [modes, setModes] = useState<Modes | null>(null);
    const [modeOffset, setModeOffset] = useState('0');
    const [modeError, setModeError] = useState('');

    const [historyTarget, setHistoryTarget] = useState<GlobalRankRow | null>(null);
    const [historyEntries, setHistoryEntries] = useState<DiscoveryEntry[] | null>(null);
    const [historyError, setHistoryError] = useState('');

    useEffect(() => {
        if (search === querySearch) return;
        const t = setTimeout(() => { setQuerySearch(search); setOffset('0'); }, 300);
        return () => clearTimeout(t);
    }, [search, querySearch]);

    useEffect(() => {
        if (!active) return;
        const controller = new AbortController();
        let live = true;
        setBusy(true);
        setError('');
        const [selectedModel, selectedCommon] = service ? service.split('\0') : ['', ''];
        const query: Record<string, string | number | undefined> = {
            bin_width: width,
            sort,
            direction,
            offset,
            limit: 20,
            ...(querySearch ? { appid_contains: querySearch } : {}),
            ...(selectedCommon ? { common_name: selectedCommon } : {}),
            ...(selectedModel ? { model_id: selectedModel } : {}),
            ...(longLowOnly ? { long_low_recommended_only: 'true' } : {}),
            ...(offset !== '0' && catalogRevision.current ? { catalog_revision: catalogRevision.current } : {}),
            ...applied,
        };
        void api
            .request('user', 'GlobalRankingPage', '/global-rankings', { signal: controller.signal, query })
            .then(value => {
                if (!live) return;
                catalogRevision.current = value.catalog_revision;
                revisionRetries.current = 0;
                setData(value);
            })
            .catch(e => {
                if (!live) return;
                if (e instanceof ApiError && e.code === 'CATALOG_REVISION_CONFLICT' && revisionRetries.current++ < 1) {
                    catalogRevision.current = undefined;
                    setOffset('0');
                    setRefresh(n => n + 1);
                    setError('全局排行目录已更新，正从首屏重新读取');
                } else {
                    setError(errorText(e));
                }
            })
            .finally(() => {
                if (live) setBusy(false);
            });
        return () => { live = false; controller.abort(); };
    }, [api, active, querySearch, service, sort, direction, width, longLowOnly, offset, applied, refresh]);

    useEffect(() => {
        if (!modeTarget) return;
        let live = true;
        const c = new AbortController();
        setModes(null);
        setModeError('');
        void api
            .request('user', 'Modes', `/runs/${segment(modeTarget.user_run_id)}/modes`, {
                signal: c.signal,
                query: { appid: modeTarget.appid, bin_width: width, index_revision: modeTarget.index_revision, offset: modeOffset, limit: 20 },
            })
            .then(v => {
                if (live) {
                    if (v.user_run_id !== modeTarget.user_run_id || v.appid !== modeTarget.appid || v.index_revision !== modeTarget.index_revision) {
                        throw Error('Mode scope mismatch');
                    }
                    setModes(v);
                }
            })
            .catch(e => { if (live) setModeError(errorText(e)); });
        return () => { live = false; c.abort(); };
    }, [api, modeTarget, modeOffset, width]);

    useEffect(() => {
        if (!historyTarget) return;
        let live = true;
        const c = new AbortController();
        setHistoryEntries(null);
        setHistoryError('');
        void api
            .request('user', 'DiscoveryPage', '/runs', {
                signal: c.signal,
                query: {
                    appid: historyTarget.appid,
                    model_id: historyTarget.source.model_id,
                    common_name: historyTarget.source.common_name,
                    limit: 100,
                },
            })
            .then(page => { if (live) setHistoryEntries(page.entries); })
            .catch(e => { if (live) setHistoryError(errorText(e)); });
        return () => { live = false; c.abort(); };
    }, [api, historyTarget]);

    const change = <T extends string>(setter: (s: T) => void) => (value: T) => { setter(value); setOffset('0'); };
    const formatRange = (range: [string | null, string | null]) =>
        range[0] || range[1] ? `${range[0] ?? '—'} — ${range[1] ?? '—'}` : '—';

    return (
        <section hidden={!active}>
            <div className="page-head">
                <div>
                    <h1>搜索与排行</h1>
                    <p>全服务默认最新已完成对象（APPID × 模型服务），支持按平均输入长度与低命中条件筛选</p>
                </div>
                <a className="btn" href="#/users">返回用户监控</a>
            </div>
            <section className="panel">
                <div className="v2-rank-controls">
                    <label>
                        搜索 APPID
                        <input
                            aria-label="搜索APPID"
                            value={search}
                            onChange={e => setSearch(e.target.value)}
                            onKeyDown={e => {
                                if (e.key === 'Enter' && search !== querySearch) {
                                    setQuerySearch(search);
                                    setOffset('0');
                                }
                            }}
                            placeholder="区分大小写 · 字面子串"
                            maxLength={4096}
                        />
                    </label>
                    <label>
                        模型服务
                        <select
                            aria-label="排行模型服务"
                            value={service}
                            onChange={e => { setService(e.target.value); setOffset('0'); }}
                        >
                            <option value="">全部已发布服务</option>
                            {(data?.coverage.available_services ?? []).map(svc => {
                                const val = `${svc.model_id}\0${svc.common_name}`;
                                return (
                                    <option key={val} value={val}>
                                        {svc.common_name} · {svc.model_id} ({svc.default_group_count})
                                    </option>
                                );
                            })}
                        </select>
                    </label>
                    <label>
                        排序指标
                        <select
                            aria-label="排行排序"
                            value={sort}
                            onChange={e => { setSort(e.target.value as keyof typeof sortNames); setOffset('0'); }}
                        >
                            {Object.entries(sortNames).map(([k, v]) => (
                                <option key={k} value={k}>{v}</option>
                            ))}
                        </select>
                    </label>
                    <label>
                        顺序
                        <select
                            aria-label="排行顺序"
                            value={direction}
                            onChange={e => { setDirection(e.target.value as 'asc' | 'desc'); setOffset('0'); }}
                        >
                            <option value="desc">从高到低</option>
                            <option value="asc">从低到高</option>
                        </select>
                    </label>
                </div>
                <div className="toolbar">
                    <label>
                        众数箱宽
                        <select aria-label="众数箱宽" value={width} onChange={e => change(setWidth)(e.target.value)}>
                            {['5000', '2000', '1000'].map(w => (
                                <option key={w} value={w}>{Number(w) / 1000}K Token</option>
                            ))}
                        </select>
                    </label>
                    <label>
                        <input
                            type="checkbox"
                            checked={longLowOnly}
                            onChange={e => { setLongLowOnly(e.target.checked); setOffset('0'); }}
                        />{' '}
                        仅看推荐低命中分析（平均输入 &gt;10,000 且 命中率 &lt;50%）
                    </label>
                    <span className="muted">理想重算 C · 超过 200K 仍等宽分箱</span>
                </div>
                <details className="v2-pad">
                    <summary>数值条件 · {Object.keys(applied).length}个边界生效</summary>
                    <div className="v2-ranges">
                        {Object.entries(sortNames).map(([k, label]) => (
                            <label key={k}>
                                {label}{k === 'ideal_hit_rate' ? '（%）' : ''}
                                <div>
                                    {['min', 'max'].map(side => (
                                        <input
                                            key={side}
                                            aria-label={`${label}${side === 'min' ? '下限' : '上限'}`}
                                            inputMode="decimal"
                                            value={draft[k + '_' + side] ?? ''}
                                            placeholder={side === 'min' ? '下限' : '上限'}
                                            onChange={e => setDraft({ ...draft, [k + '_' + side]: e.target.value })}
                                        />
                                    ))}
                                </div>
                            </label>
                        ))}
                    </div>
                    <button
                        onClick={() => {
                            try {
                                setApplied(rangeQuery(draft));
                                setOffset('0');
                                setRangeError('');
                            } catch (e) {
                                setRangeError(errorText(e));
                            }
                        }}
                    >
                        应用条件
                    </button>
                    <button onClick={() => { setDraft({}); setApplied({}); setOffset('0'); setRangeError(''); }}>
                        清空数值条件
                    </button>
                    {rangeError && <p role="alert">{rangeError}</p>}
                </details>
                <div className="filter-meta">
                    <span>
                        {data
                            ? `全局目录 v${data.catalog_revision} · 已发布运行 ${data.coverage.published_user_runs} · 默认对象 ${data.coverage.default_group_count}${data.coverage.unbound_base_runs_count !== '0' ? ` · 未绑定基础运行 ${data.coverage.unbound_base_runs_count}` : ''}`
                            : '全局默认对象排行'}
                    </span>
                    <button disabled={busy} onClick={() => { catalogRevision.current = undefined; setRefresh(n => n + 1); }}>
                        刷新排行
                    </button>
                </div>
                {error && <p role="alert" className="v2-pad">{error}</p>}
                {busy && <p role="status" className="v2-pad">正在查询排行…</p>}
                {data && (
                    <>
                        <div className="table-wrap">
                            <table className="v2-rank-table">
                                <thead>
                                    <tr>
                                        <th>APPID</th>
                                        <th>模型服务</th>
                                        <th>平均输入长度</th>
                                        <th>请求数</th>
                                        <th>理想命中率</th>
                                        <th>模板后输入</th>
                                        <th>理想重算总量</th>
                                        <th>典型重算长度<br />众数区间均值</th>
                                        <th>来源观察范围 (UTC)</th>
                                        <th />
                                    </tr>
                                </thead>
                                <tbody>
                                    {data.rows.map(row => {
                                        const key = `${row.source.user_run_id}|${row.appid}|${row.source.model_id}|${row.source.common_name}`;
                                        return (
                                            <tr key={key}>
                                                <td className="v2-id">
                                                    {row.appid}
                                                    {row.long_low_recommendation.recommended && (
                                                        <div>
                                                            <span className="badge">推荐低命中分析</span>
                                                        </div>
                                                    )}
                                                </td>
                                                <td>
                                                    {row.source.common_name}
                                                    <small className="v2-sub">{row.source.model_id}</small>
                                                </td>
                                                <td>{row.mean_input_tokens ? `${fractionText(row.mean_input_tokens)} Token` : '—'}</td>
                                                <td>{formatInteger(row.request_count)}</td>
                                                <td>{percent(row.ideal_hit_rate)}</td>
                                                <td>{formatInteger(row.total_prompt_tokens)}</td>
                                                <td>{formatInteger(row.total_ideal_compute_tokens)}</td>
                                                <td>
                                                    {fractionText(row.typical_compute_tokens)} Token
                                                    <small className="v2-sub">
                                                        [{formatInteger(row.representative_bin.lower)}, {formatInteger(row.representative_bin.upper)}) · {percent(row.representative_bin.share)}
                                                    </small>
                                                    <button
                                                        className="linkbutton"
                                                        onClick={() => {
                                                            setModeTarget({
                                                                user_run_id: row.source.user_run_id,
                                                                index_revision: row.source.index_revision,
                                                                appid: row.appid,
                                                            });
                                                            setModeOffset('0');
                                                        }}
                                                    >
                                                        查看 {row.tie_count} 个众数区间
                                                    </button>
                                                </td>
                                                <td>
                                                    <small>{formatRange(row.source.file_observed_time_range_utc)}</small>
                                                    <small className="v2-sub">{row.source.user_run_id}</small>
                                                </td>
                                                <td>
                                                    <button onClick={() => selectGlobal(row)}>查看监控 →</button>
                                                    <button className="linkbutton" onClick={() => setHistoryTarget(row)}>
                                                        历史 ({row.history_run_count})
                                                    </button>
                                                    {row.long_low_recommendation.recommended && onConfirmLowHit && (
                                                        <button className="linkbutton" onClick={() => onConfirmLowHit(row)}>
                                                            确认低命中分析
                                                        </button>
                                                    )}
                                                </td>
                                            </tr>
                                        );
                                    })}
                                </tbody>
                            </table>
                        </div>
                        {data.rows.length === 0 && (
                            <p className="v2-pad">没有匹配的已完成对象，请调整搜索或筛选条件。</p>
                        )}
                        <div className="v2-pagination">
                            <span>
                                {data.total} 个匹配 · 每页20条 · 第{(BigInt(offset) / 20n + 1n).toString()}页
                            </span>
                            <button
                                disabled={offset === '0' || busy}
                                onClick={() => setOffset((BigInt(offset) > 20n ? BigInt(offset) - 20n : 0n).toString())}
                            >
                                上一页
                            </button>
                            <button
                                disabled={!data.next_offset || busy}
                                onClick={() => data.next_offset && setOffset(data.next_offset)}
                            >
                                下一页
                            </button>
                        </div>
                    </>
                )}
            </section>
            <p className="muted v2-pad">
                全局排行仅展示各 APPID × 模型服务最新已发布默认结果；文件观察时间范围不是租户裁剪窗口；点击历史或查看监控严格只读不重算。
            </p>
            {modeTarget && (
                <Modal title={`${modeTarget.appid} · 众数区间`} close={() => setModeTarget(null)}>
                    {modeError ? (
                        <p role="alert">
                            {modeError}
                            <button onClick={() => { setModeTarget(null); setRefresh(n => n + 1); }}>关闭并刷新排行</button>
                        </p>
                    ) : modes ? (
                        <>
                            <p>全部并列峰共 {modes.total} 个，按起点排序；当前显示本页。</p>
                            <div className="table-wrap">
                                <table>
                                    <thead><tr><th>区间</th><th>请求数</th><th>占比</th><th>箱内均值</th></tr></thead>
                                    <tbody>
                                        {modes.bins.map(b => (
                                            <tr key={b.lower}>
                                                <td>[{b.lower}, {b.upper})</td>
                                                <td>{b.count}</td>
                                                <td>{percent(b.share)}</td>
                                                <td>{fractionText(b.mean)}</td>
                                            </tr>
                                        ))}
                                    </tbody>
                                </table>
                            </div>
                            <button disabled={modeOffset === '0'} onClick={() => setModeOffset((BigInt(modeOffset) > 20n ? BigInt(modeOffset) - 20n : 0n).toString())}>上一页</button>
                            <button disabled={!modes.next_offset} onClick={() => modes.next_offset && setModeOffset(modes.next_offset)}>下一页</button>
                        </>
                    ) : (
                        <p role="status">读取众数…</p>
                    )}
                </Modal>
            )}
            {historyTarget && (
                <Modal title={`${historyTarget.appid} · ${historyTarget.source.common_name} 历史结果`} close={() => setHistoryTarget(null)}>
                    {historyError ? (
                        <p role="alert">{historyError}</p>
                    ) : historyEntries ? (
                        <>
                            <p className="muted">点击任意已发布历史结果将在监控页固定打开对应运行与索引版本，不会触发重算。</p>
                            {historyEntries.map(entry => (
                                <button
                                    key={`${entry.source.user_run_id}|${entry.source.index_revision}`}
                                    className="v2-record"
                                    onClick={() => {
                                        const row: GlobalRankRow = {
                                            ...historyTarget,
                                            source: entry.source,
                                            appid: entry.appid ?? historyTarget.appid,
                                        };
                                        setHistoryTarget(null);
                                        selectGlobal(row);
                                    }}
                                >
                                    {entry.source.user_run_id} · {entry.is_default ? '默认' : '历史'} · {entry.request_count} 条 · {formatRange(entry.source.file_observed_time_range_utc)}
                                </button>
                            ))}
                        </>
                    ) : (
                        <p role="status">读取历史列表…</p>
                    )}
                </Modal>
            )}
        </section>
    );
}

function SingleRunRankingView({ api, receipt, active, select }: {
    api: V2Client;
    receipt: Receipt;
    active: boolean;
    select(appid: string): void;
}) {
    const [search, setSearch] = useState(''), [querySearch, setQuerySearch] = useState(''), [sort, setSort] = useState('request_count'), [direction, setDirection] = useState('desc'), [width, setWidth] = useState('5000');
    const [draft, setDraft] = useState<Record<string, string>>({}), [applied, setApplied] = useState<Record<string, string>>({}), [offset, setOffset] = useState('0');
    const [data, setData] = useState<RankingDto | null>(null), [error, setError] = useState(''), [rangeError, setRangeError] = useState(''), [busy, setBusy] = useState(false), [refresh, setRefresh] = useState(0);
    const revisionRetries = useRef(0);
    const revision = useRef<string | undefined>(receipt.index_revision ?? undefined);
    const [modeApp, setModeApp] = useState<string | null>(null), [modes, setModes] = useState<Modes | null>(null), [modeOffset, setModeOffset] = useState('0'), [modeError, setModeError] = useState('');
    useEffect(() => {
        if (search === querySearch) return;
        const t = setTimeout(() => { setQuerySearch(search); setOffset('0'); }, 300);
        return () => clearTimeout(t);
    }, [search, querySearch]);
    useEffect(() => {
        if (!active || receipt.state !== 'ready')
            return;
        const controller = new AbortController();
        let live = true;
        setBusy(true);
        setError('');
        setData(null);
        void api.request('user', 'Ranking', `/runs/${segment(receipt.user_run_id)}/rankings`, { signal: controller.signal, query: { appid_contains: querySearch, sort, direction, bin_width: width, offset, limit: 20, index_revision: revision.current, ...applied } }).then(value => { if (live) {
            if (value.user_run_id !== receipt.user_run_id || value.common_name !== receipt.common_name || (receipt.index_revision && value.index_revision !== receipt.index_revision))
                throw Error('排行范围不一致');
            revision.current = value.index_revision;
            revisionRetries.current = 0;
            setData(value);
        } }).catch(e => { if (!live)
            return; if (e instanceof ApiError && e.code === 'INDEX_REVISION_CONFLICT' && revisionRetries.current++ < 1) {
            revision.current = receipt.index_revision ?? undefined;
            setOffset('0');
            setRefresh(n => n + 1);
            setError('索引版本冲突，正按固定版本重读首屏');
        }
        else
            setError(errorText(e)); }).finally(() => { if (live)
            setBusy(false); });
        return () => { live = false; controller.abort(); };
    }, [api, receipt, active, querySearch, sort, direction, width, offset, applied, refresh]);
    useEffect(() => {
        if (!modeApp)
            return;
        let live = true;
        const c = new AbortController();
        setModes(null);
        setModeError('');
        void api.request('user', 'Modes', `/runs/${segment(receipt.user_run_id)}/modes`, { signal: c.signal, query: { appid: modeApp, bin_width: width, index_revision: revision.current, offset: modeOffset, limit: 20 } }).then(v => { if (live) {if(v.user_run_id!==receipt.user_run_id||v.appid!==modeApp||v.index_revision!==revision.current)throw Error('Mode scope mismatch');setModes(v);} }).catch(e => { if (live)
            setModeError(errorText(e)); });
        return () => { live = false; c.abort(); };
    }, [api, receipt.user_run_id, modeApp, modeOffset, width]);
    const change = (setter: (s: string) => void) => (value: string) => { setter(value); setOffset('0'); };
    return <section hidden={!active}><div className="page-head"><div><h1>搜索与排行</h1><p>{receipt.common_name} · 同一运行内比较APPID</p></div><a className="btn" href="#/users">返回当前监控</a></div><section className="panel"><div className="v2-rank-controls"><label>搜索 APPID<input aria-label="搜索APPID" value={search} onChange={e => setSearch(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') {
        if (search !== querySearch) { setQuerySearch(search); setOffset('0'); }
    } }} placeholder="区分大小写 · 字面子串" maxLength={4096}/></label><label>模型服务<input readOnly value={receipt.common_name}/></label><label>排序指标<select aria-label="排行排序" value={sort} onChange={e => change(setSort)(e.target.value)}>{Object.entries(legacySortNames).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label><label>顺序<select aria-label="排行顺序" value={direction} onChange={e => change(setDirection)(e.target.value)}><option value="desc">从高到低</option><option value="asc">从低到高</option></select></label></div>
 <div className="toolbar"><label>众数箱宽<select aria-label="众数箱宽" value={width} onChange={e => change(setWidth)(e.target.value)}>{['5000', '2000', '1000'].map(w => <option key={w} value={w}>{Number(w) / 1000}K Token</option>)}</select></label><span className="muted">理想重算C · 超过200K仍等宽分箱</span></div>
 <details className="v2-pad"><summary>数值条件 · {Object.keys(applied).length}个边界生效</summary><div className="v2-ranges">{Object.entries(legacySortNames).map(([k, label]) => <label key={k}>{label}{k === 'ideal_hit_rate' ? '（%）' : ''}<div>{['min', 'max'].map(side => <input key={side} aria-label={`${label}${side === 'min' ? '下限' : '上限'}`} inputMode="decimal" value={draft[k + '_' + side] ?? ''} placeholder={side === 'min' ? '下限' : '上限'} onChange={e => setDraft({ ...draft, [k + '_' + side]: e.target.value })}/>)}</div></label>)}</div><button onClick={() => { try {
        setApplied(rangeQuery(draft));
        setOffset('0');
        setRangeError('');
    }
    catch (e) {
        setRangeError(errorText(e));
    } }}>应用条件</button><button onClick={() => { setDraft({}); setApplied({}); setOffset('0'); setRangeError(''); }}>清空数值条件</button>{rangeError && <p role="alert">{rangeError}</p>}</details>
 <div className="filter-meta"><span>运行 {receipt.user_run_id}</span><button disabled={busy} onClick={() => setRefresh(n => n + 1)}>刷新排行</button></div>{error && <p role="alert" className="v2-pad">{error}</p>}{busy && <p role="status" className="v2-pad">正在查询排行…</p>}
 {receipt.state !== 'ready' ? <p className="v2-pad">{receipt.state === 'indexing' ? '索引准备中，基础监控仍可查看' : '本次运行无可用排行'}</p> : data && <><div className="table-wrap"><table className="v2-rank-table"><thead><tr><th>APPID</th><th>模型服务</th><th>请求数</th><th>理想命中率</th><th>模板后输入</th><th>理想重算总量</th><th>典型重算长度<br />众数区间均值</th><th>{legacySortNames[sort as keyof typeof legacySortNames]}</th><th /></tr></thead><tbody>{data.rows.map(row => <tr key={row.appid}><td className="v2-id">{row.appid}</td><td>{receipt.common_name}</td><td>{formatInteger(row.request_count)}</td><td>{percent(row.ideal_hit_rate)}</td><td>{formatInteger(row.total_prompt_tokens)}</td><td>{formatInteger(row.total_ideal_compute_tokens)}</td><td>{fractionText(row.typical_compute_tokens)} Token<small className="v2-sub">[{formatInteger(row.representative_bin.lower)}, {formatInteger(row.representative_bin.upper)}) · {percent(row.representative_bin.share)}</small><button className="linkbutton" onClick={() => { setModeApp(row.appid); setModeOffset('0'); }}>查看 {row.tie_count} 个众数区间</button></td><td>{sort === 'ideal_hit_rate' ? percent(row.ideal_hit_rate) : sort === 'typical_ideal_compute_tokens' ? fractionText(row.typical_compute_tokens) : formatInteger(sort === 'request_count' ? row.request_count : row.total_ideal_compute_tokens)}</td><td><button onClick={() => select(row.appid)}>查看监控 →</button></td></tr>)}</tbody></table></div>{data.rows.length === 0 && <p className="v2-pad">没有匹配的APPID，当前运行保持不变。</p>}<div className="v2-pagination"><span>{data.total} 个匹配 · 每页20条 · 第{(BigInt(offset) / 20n + 1n).toString()}页</span><button disabled={offset === '0' || busy} onClick={() => setOffset((BigInt(offset) > 20n ? BigInt(offset) - 20n : 0n).toString())}>上一页</button><button disabled={!data.next_offset || busy} onClick={() => data.next_offset && setOffset(data.next_offset)}>下一页</button></div></>}
 </section><p className="muted v2-pad">代表值取最低起点众数箱内均值，保留全部并列峰；不是整体平均。单服务单运行比较。</p>
 {modeApp && <Modal title={`${modeApp} · 众数区间`} close={() => setModeApp(null)}>{modeError ? <p role="alert">{modeError}<button onClick={() => { setModeApp(null); revision.current = receipt.index_revision ?? undefined; setOffset('0'); setRefresh(n => n + 1); }}>关闭并刷新排行</button></p> : modes ? <><p>全部并列峰共 {modes.total} 个，按起点排序；当前显示本页。</p><div className="table-wrap"><table><thead><tr><th>区间</th><th>请求数</th><th>占比</th><th>箱内均值</th></tr></thead><tbody>{modes.bins.map(b => <tr key={b.lower}><td>[{b.lower}, {b.upper})</td><td>{b.count}</td><td>{percent(b.share)}</td><td>{fractionText(b.mean)}</td></tr>)}</tbody></table></div><button disabled={modeOffset === '0'} onClick={() => setModeOffset((BigInt(modeOffset) > 20n ? BigInt(modeOffset) - 20n : 0n).toString())}>上一页</button><button disabled={!modes.next_offset} onClick={() => modes.next_offset && setModeOffset(modes.next_offset)}>下一页</button></> : <p role="status">读取众数…</p>}</Modal>}
 </section>;
}
