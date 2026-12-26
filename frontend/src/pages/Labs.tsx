import React, { useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Check, FlaskConical, Plus, TestTube2, ClipboardCheck, Siren } from 'lucide-react';
import { patch, post } from '../lib/api';
import { useLoad, useToast, fmtDT, words } from '../lib/hooks';
import { can } from '../lib/perms';
import { Badge, Button, Card, Drawer, Empty, ErrorNote, Field, Input, Notice, PageHeader, PatientSelect, Select, SearchBox, SkeletonRows, Tabs, Textarea, statusTone } from '../lib/ui';

const steps = ['ordered', 'sample_collected', 'resulted'];
const tests = ['Hemoglobin', 'CBC', 'Blood glucose', 'Lipid profile', 'Liver function test', 'Kidney function test', 'Potassium', 'Urine routine', 'ECG', 'Radiology report'];

export default function Labs({ user }: any) {
  const toast = useToast();
  const { data: orders, loading, error, reload } = useLoad<any[]>('/labs/orders', { poll: 20000 });
  const { data: results, reload: reloadR } = useLoad<any[]>('/labs/results', { poll: 20000 });
  const { data: patients } = useLoad<any[]>('/patients');
  const [tab, setTab] = useState('all');
  const [q, setQ] = useState('');
  const [dlg, setDlg] = useState<'order' | 'result' | null>(null);
  const [o, setO] = useState({ patient_id: '', test_name: 'Hemoglobin', priority: 'routine' });
  const [r, setR] = useState<any>({ order_id: '', patient_id: '', result_value: '', unit: '', reference_range: '', critical: false, report_text: '' });
  const canWrite = can(user.role, 'labs:write');
  const byOrder = useMemo(() => Object.fromEntries((results || []).map((x) => [x.order_id, x])), [results]);
  const crit = (results || []).filter((x) => x.critical && !x.acknowledged_at);
  const shown = (orders || []).filter((x) => (tab === 'all' || x.status === tab) && `${x.id} ${x.patient_name} ${x.test_name}`.toLowerCase().includes(q.toLowerCase()));
  const count = (s: string) => (orders || []).filter((x) => x.status === s).length;

  async function makeOrder() {
    if (!o.patient_id) { toast('Select a patient for this order.', 'warn'); return; }
    try { await post('/labs/orders', { ...o, patient_name: '' }); toast('Lab order created.'); setDlg(null); reload(); } catch (e: any) { toast(e.message, 'error'); }
  }
  async function collect(id: string) { try { await patch(`/labs/orders/${id}/collect`, {}); toast('Sample collection registered.'); reload(); } catch (e: any) { toast(e.message, 'error'); } }
  function startResult(x: any) { setR({ order_id: x.id, patient_id: x.patient_id, result_value: '', unit: '', reference_range: '', critical: false, report_text: '' }); setDlg('result'); }
  async function saveResult() {
    if (!r.result_value.trim()) { toast('Enter the result value.', 'warn'); return; }
    try { const d = await post('/labs/results', r); toast(d.critical ? 'Critical result saved. The clinical team has been notified.' : `Result saved${d.flag && d.flag !== 'unreviewed' ? ` · flagged ${words(d.flag)}` : ''}.`, d.critical ? 'warn' : 'success'); setDlg(null); reload(); reloadR(); } catch (e: any) { toast(e.message, 'error'); }
  }
  async function ack(id: string) { try { await post(`/labs/results/${id}/acknowledge`, {}); toast('Critical result acknowledged.'); reloadR(); } catch (e: any) { toast(e.message, 'error'); } }

  return (
    <>
      <PageHeader title="Laboratory" sub="Order, collect, result and acknowledge. Every order is tied to a patient's MRN." actions={canWrite ? <Button onClick={() => setDlg('order')}><Plus size={15} />New order</Button> : undefined} />
      {crit.length > 0 && (
        <div className="alert-glow mb-5 rounded-2xl border border-alert/40 bg-alert/8 p-4">
          <p className="mb-2 flex items-center gap-2 font-display text-lg font-bold text-alert"><Siren size={18} />{crit.length} critical {crit.length > 1 ? 'results need' : 'result needs'} acknowledgement</p>
          <ul className="space-y-2">{crit.map((x) => { const od = (orders || []).find((y) => y.id === x.order_id); return (
            <li key={x.id} className="flex flex-wrap items-center gap-3 rounded-xl bg-surface p-3"><span className="flex-1 text-[13px]"><b>{od?.patient_name || x.patient_id}</b> · {od?.test_name} · <span className="num font-bold text-alert">{x.result_value} {x.unit}</span></span>
              {canWrite && <Button size="sm" variant="danger" onClick={() => ack(x.id)}>Acknowledge</Button>}</li>); })}</ul>
        </div>)}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <Tabs id="lab" value={tab} onChange={setTab} tabs={[['all', 'All', orders?.length], ['ordered', 'Ordered', count('ordered')], ['sample_collected', 'Sample collected', count('sample_collected')], ['resulted', 'Resulted', count('resulted')]]} />
        <SearchBox value={q} onChange={setQ} placeholder="Search order, patient or test" className="w-full sm:w-72" />
      </div>
      {error ? <ErrorNote retry={reload}>{error}</ErrorNote> : loading && !orders ? <Card pad={false}><SkeletonRows n={4} /></Card> : !shown.length ? <Card><Empty title="No orders match" hint="Create an order or change the filter." /></Card> : (
        <div className="space-y-3">
          <AnimatePresence initial={false}>{shown.map((x) => { const res = byOrder[x.id]; const idx = steps.indexOf(x.status); return (
            <motion.article layout key={x.id} initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="card p-5">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0"><div className="flex flex-wrap items-center gap-2"><span className="num text-[13px] font-bold text-brand">{x.id}</span><Badge tone={x.priority === 'stat' ? 'alert' : x.priority === 'urgent' ? 'warn' : 'neutral'}>{x.priority}</Badge>{res?.flag && res.flag !== 'unreviewed' && <Badge tone={statusTone(res.flag)}>{words(res.flag)}</Badge>}{res?.critical && <Badge tone="alert" dot>critical</Badge>}</div>
                  <h3 className="mt-1.5 text-[17px] font-semibold">{x.test_name}</h3><p className="text-[13px] text-sub">{x.patient_name} · ordered by {x.ordered_by} · <span className="num">{fmtDT(x.ordered_at)}</span></p></div>
                <div className="flex gap-2">
                  {x.status === 'ordered' && canWrite && <Button size="sm" variant="secondary" onClick={() => collect(x.id)}><TestTube2 size={14} />Register sample</Button>}
                  {x.status !== 'resulted' && canWrite && <Button size="sm" onClick={() => startResult(x)}><ClipboardCheck size={14} />Enter result</Button>}
                </div>
              </div>
              <ol className="mt-4 flex items-center">{steps.map((s, i) => (
                <li key={s} className="flex flex-1 items-center last:flex-none"><span className={`grid h-6 w-6 place-items-center rounded-full text-[11px] font-bold ${i <= idx ? 'bg-brand text-white' : 'bg-sunken text-faint'}`}>{i < idx || x.status === 'resulted' ? <Check size={13} /> : i + 1}</span>
                  <span className={`ml-2 text-xs font-medium ${i <= idx ? 'text-text' : 'text-faint'}`}>{words(s)}{s === 'sample_collected' && x.sample_id ? ` · ${x.sample_id}` : ''}</span>{i < 2 && <span className={`mx-3 h-0.5 flex-1 rounded ${i < idx ? 'bg-brand' : 'bg-line'}`} />}</li>))}</ol>
              {res && <div className="mt-4 flex flex-wrap items-center gap-x-8 gap-y-2 rounded-xl bg-sunken p-3.5 text-[13px]"><div><span className="text-xs text-sub">Result</span><p className="num font-display text-xl font-bold">{res.result_value} <span className="text-sm font-medium text-sub">{res.unit}</span></p></div><div><span className="text-xs text-sub">Reference range</span><p>{res.reference_range || <span className="text-faint">Not supplied</span>}</p></div>{res.report_text && <p className="min-w-[200px] flex-1 text-sub">{res.report_text}</p>}</div>}
            </motion.article>); })}</AnimatePresence>
        </div>)}

      <Drawer open={dlg === 'order'} onClose={() => setDlg(null)} title="New lab order" width={460} footer={<><Button variant="secondary" onClick={() => setDlg(null)}>Cancel</Button><Button onClick={makeOrder}>Create order</Button></>}>
        <div className="space-y-4"><PatientSelect patients={patients} value={o.patient_id} onChange={(v: string) => setO({ ...o, patient_id: v })} />
          <Field label="Test"><Select value={o.test_name} onChange={(e: any) => setO({ ...o, test_name: e.target.value })} options={tests} /></Field>
          <Field label="Priority"><Select value={o.priority} onChange={(e: any) => setO({ ...o, priority: e.target.value })} options={['routine', 'urgent', 'stat']} /></Field></div>
      </Drawer>
      <Drawer open={dlg === 'result'} onClose={() => setDlg(null)} title="Enter result" sub={r.order_id} width={480} footer={<><Button variant="secondary" onClick={() => setDlg(null)}>Cancel</Button><Button onClick={saveResult}>Save result</Button></>}>
        <div className="space-y-4">
          <div className="grid grid-cols-2 gap-3"><Field label="Value *"><Input value={r.result_value} onChange={(e: any) => setR({ ...r, result_value: e.target.value })} /></Field><Field label="Unit" hint="Must match the approved range's unit exactly (case sensitive)."><Input value={r.unit} onChange={(e: any) => setR({ ...r, unit: e.target.value })} placeholder="g/dL" /></Field></div>
          <Field label="Reference range" hint="Leave empty to use a doctor-approved hospital range when one matches."><Input value={r.reference_range} onChange={(e: any) => setR({ ...r, reference_range: e.target.value })} /></Field>
          <Field label="Report notes"><Textarea value={r.report_text} onChange={(e: any) => setR({ ...r, report_text: e.target.value })} /></Field>
          <label className="flex cursor-pointer items-center gap-3 rounded-lg border border-line p-3 text-[13px] has-[:checked]:border-alert/50 has-[:checked]:bg-alert/8"><input type="checkbox" className="h-4 w-4 accent-[rgb(var(--alert))]" checked={r.critical} onChange={(e) => setR({ ...r, critical: e.target.checked })} />This is a critical result. Notify the clinical team.</label>
          <Notice tone="neutral">Results are not flagged as critical automatically. You decide, using your laboratory's policy.</Notice>
        </div>
      </Drawer>
    </>
  );
}
