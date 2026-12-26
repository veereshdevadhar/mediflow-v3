import React, { useEffect, useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import { Activity, BedDouble, CalendarDays, CheckCircle2, Clock3, FileText, FlaskConical, HeartPulse, Pill, RefreshCw, ShieldCheck, Siren, Users } from 'lucide-react';
import { useLoad, fmtDT, words, fullName } from '../lib/hooks';
import { Badge, Button, Card, Counter, Empty, ErrorNote, Notice, PageHeader, PatientSelect, SkeletonRows, statusTone } from '../lib/ui';

const meta: Record<string, [string, any, string]> = {
  registration: ['Registration', Users, 'brand'], visit: ['Visit', CalendarDays, 'brand'], triage: ['Triage', Siren, 'alert'], triage_reassessment: ['Reassessment', Activity, 'alert'],
  queue: ['OPD queue', Clock3, 'brand'], clinical_note: ['Clinical note', FileText, 'brand'], lab_order: ['Lab order', FlaskConical, 'warn'], lab_result: ['Lab result', FlaskConical, 'warn'],
  prescription: ['Medication', Pill, 'ok'], admission: ['Admission', BedDouble, 'brand'], discharge: ['Discharge', CheckCircle2, 'ok'], monitoring: ['Monitoring', HeartPulse, 'alert'],
};
const col: any = { brand: 'bg-brand/12 text-brand', alert: 'bg-alert/12 text-alert', warn: 'bg-warn/15 text-warn', ok: 'bg-ok/12 text-ok' };

export default function Journey({ routeId }: any) {
  const { data: patients } = useLoad<any[]>('/patients');
  const [id, setId] = useState(routeId || '');
  useEffect(() => { if (routeId) setId(routeId); }, [routeId]);
  const { data: j, loading, error, reload } = useLoad<any>(id ? `/patients/${id}/journey` : null);
  const [filter, setFilter] = useState('all');
  const events = useMemo(() => (j?.events || []).slice().reverse().filter((e: any) => filter === 'all' || e.type.startsWith(filter)), [j, filter]);
  const kinds = useMemo(() => Array.from(new Set<string>((j?.events || []).map((e: any) => e.type.replace('_reassessment', '').replace('_order', '').replace('_result', '')))), [j]);
  const stats: [string, any][] = j ? [['Timeline events', j.summary.timeline_events], ['Visits', j.summary.visits], ['Open triage', j.summary.open_triage], ['Pending labs', j.summary.pending_labs], ['Active admissions', j.summary.active_admissions]] : [];
  return (
    <>
      <PageHeader title="Patient journey" sub="Everything recorded for one MRN across registration, triage, diagnostics, medication, beds and monitoring, in time order." />
      <div className="mb-5 max-w-md"><PatientSelect patients={patients} value={id} onChange={setId} label="Choose a patient" /></div>
      {!id && <Card><Empty title="Pick a patient to see their journey" hint="You will see only the record types your role is allowed to view." /></Card>}
      {error && <ErrorNote retry={reload}>{error}</ErrorNote>}
      {id && loading && !j && <Card pad={false}><SkeletonRows n={5} /></Card>}
      {j && (
        <>
          <div className="card mb-5 flex flex-wrap items-center gap-x-10 gap-y-4 p-5">
            <div><p className="text-xs font-semibold text-sub">Patient</p><p className="font-display text-xl font-bold">{j.patient.name}</p></div>
            <div><p className="text-xs font-semibold text-sub">Master record number</p><p className="num mt-0.5 inline-block rounded-md bg-brand/10 px-2.5 py-1 text-sm font-bold text-brand">{j.patient.mrn}</p></div>
            <div className="ml-auto flex flex-wrap gap-x-8 gap-y-3">{stats.map(([l, v]) => <div key={l}><p className="text-xs text-sub">{l}</p><p className="font-display text-2xl font-bold leading-tight"><Counter value={v} /></p></div>)}</div>
          </div>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-1.5">
              {['all', ...kinds].map((k) => <button key={k} onClick={() => setFilter(k)} className={`rounded-full border px-3 py-1 text-xs font-semibold transition-colors ${filter === k ? 'border-brand bg-brand text-white' : 'border-line text-sub hover:border-brand/50'}`}>{k === 'all' ? 'All' : (meta[k]?.[0] || words(k))}</button>)}
            </div>
            <Button variant="secondary" size="sm" onClick={reload}><RefreshCw size={13} />Refresh</Button>
          </div>
          <ol className="relative ml-4 space-y-0 border-l-2 border-line pl-8">
            {events.map((e: any, i: number) => {
              const [label, Icon, tone] = meta[e.type] || [words(e.type), Activity, 'brand'];
              return (
                <motion.li key={`${e.type}-${e.source_id}`} className="relative pb-5" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: Math.min(i, 10) * .035 }}>
                  <span className={`absolute -left-[3.05rem] top-1 grid h-9 w-9 place-items-center rounded-xl ring-4 ring-bg ${col[tone]}`}><Icon size={16} /></span>
                  <div className="card p-4">
                    <div className="flex flex-wrap items-start justify-between gap-2"><h3 className="text-[14.5px] font-semibold">{e.title}</h3><Badge tone={statusTone(e.status)}>{words(String(e.status || 'recorded'))}</Badge></div>
                    <p className="mt-1 text-xs text-sub"><span className="font-semibold text-text/70">{label}</span> · <span className="num">{fmtDT(e.occurred_at)}</span> · <span className="num">{e.source_id}</span></p>
                    {e.detail && <p className="mt-2 text-[13px] leading-relaxed text-sub">{e.detail}</p>}
                  </div>
                </motion.li>);
            })}
          </ol>
          {!events.length && <Card><Empty title="No linked events yet" hint="Records appear here as soon as triage, labs, orders or admissions are created for this MRN." /></Card>}
          <div className="mt-4"><Notice tone="neutral" icon={<ShieldCheck size={16} />}>{j.notice}</Notice></div>
        </>
      )}
    </>
  );
}
