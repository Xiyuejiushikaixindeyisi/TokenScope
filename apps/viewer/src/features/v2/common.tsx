import { useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { models, modelServices } from '../../api/generated/model-catalog';
import { useRead } from '../../components/useRead';
export { models };
export const serviceNames = Object.values(modelServices);
export function ModelFields({ instance, serviceField = 'common_name', initialModel = models[0] }: { instance: string; serviceField?: 'common_name' | 'model_standard_name'; initialModel?: typeof models[number] | undefined }) {
    const [selected, setSelected] = useState(initialModel);
    const [service, setService] = useState<string>(modelServices[initialModel]);
    const result = useRead('ModelSettingsResponse', `/monitoring/models/${encodeURIComponent(selected)}/settings`, {}, { service_instance_id: instance, view_schema_version: '1' }, false);
    const settings = result.data?.settings;
    return <><label>编码模型<select name="model_id" value={selected} onChange={e => {
        const next = e.target.value as typeof selected;
        if (!service || service === modelServices[selected]) setService(modelServices[next]);
        setSelected(next);
    }}>{models.map(model => <option key={model}>{model}</option>)}</select></label>
    <label>{serviceField === 'common_name' ? '模型服务 common_name' : '模型规格'}<input name={serviceField} value={service} onChange={e => setService(e.target.value)} required maxLength={4096}/></label>
    {result.error ? <p role="alert">设置读取失败，请重试。</p> : <p className="notice">{settings ? `当前设置：Block ${settings.block_size} · CP ${settings.cp_world_size} · MTP ${settings.mtp ? '开' : '关'}` : '正在读取模型设置…'}。任务开始处理时冻结设置，历史结果不变。</p>}</>;
}
export const errorText = (error: unknown) => error instanceof Error ? error.message : '操作失败，请重试';
export const percent = (value: number | null | undefined) => value == null ? '—' : `${(value * 100).toFixed(1)}%`;
export function Modal({ title, children, close }: {
    title: string;
    children: ReactNode;
    close(): void;
}) {
    const ref = useRef<HTMLDialogElement>(null);
    useEffect(() => { ref.current?.showModal(); }, []);
    return <dialog ref={ref} className="v2-dialog" onCancel={close}><div className="panel-head"><h2>{title}</h2><button aria-label="关闭弹窗" onClick={close}>×</button></div><div className="dialog-body">{children}</div></dialog>;
}
export function fields(form: HTMLFormElement): Record<string, string> { return Object.fromEntries([...new FormData(form)].map(([k, v]) => [k, String(v).trim()])); }
export function stateLabel(value: string) { return ({ accepted: '已受理', base_pending: '基础分析处理中', indexing: '索引准备中', ready: '已完成', empty: '无有效用户组', queued: '排队中', running: '处理中', completed: '已完成', failed: '失败', interrupted: '已中断' } as Record<string, string>)[value] ?? value; }
