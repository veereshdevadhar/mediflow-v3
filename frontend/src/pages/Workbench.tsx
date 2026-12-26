import React from 'react';
import { ArrowRight, ClipboardCheck, ShieldCheck } from 'lucide-react';
import { useLoad, timeAgo, words } from '../lib/hooks';
import { Badge, Card, Counter, Empty, ErrorNote, PageHeader, Skeleton } from '../lib/ui';
import { roleLabel } from '../lib/perms';

const target: Record<string, string> = { triage_escalation: 'triage', clinical_note: 'notes', critical_lab_result: 'labs', admission_request: 'beds', vital_alert: 'monitoring', queue_waiting: 'queue', rx_verification: 'pharmacy', rx_dispense: 'pharmacy', inventory_alert: 'pharmacy' };
const labels: Record<string, string> = { patients: 'Registered patients', triage_open: 'Open triage cases', queue_waiting: 'Waiting in OPD', labs_pending: 'Lab orders pending', beds_available: 'Beds available', critical_alerts: 'Unacknowledged vital alerts' };

export default function Workbench({ user, go }: any) {
  const { data, error, loading, reload } = useLoad<any>('/workbench/summary', { poll: 30000 });
  const { data: tasks, loading: lt } = useLoad<any[]>('/workbench/tasks', { poll: 20000 });
  const groups = ['urgent', 'normal'].map((s) => [s, (tasks || []).filter((t) => t.severity === s)] as const).filter(([, l]) => l.length);
  return (
    <>
      <PageHeader title={`${roleLabel(user.role)} workbench`} sub="Your work queue and the numbers that matter for your role." />
      {error && <ErrorNote retry={reload}>{error}</ErrorNote>}
      <div className="card mb-5 grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6">
        {Object.entries(data?.metrics || {}).map(([k, v]: any, i) => (
          <div key={k} className="border-line p-5 xl:border-l xl:first:border-l-0"><p className="text-xs font-medium text-sub">{labels[k] || words(k)}</p><p className="mt-2 font-display text-3xl font-bold"><Counter value={v} /></p></div>))}
        {loading && !data && Array.from({ length: 6 }).map((_, i) => <div key={i} className="p-5"><Skeleton className="h-12" /></div>)}
      </div>
      <Card title="Work queue" sub="Items you can act on with your role" pad={false}>
        {lt && !tasks ? <div className="space-y-2 p-5"><Skeleton className="h-14" /><Skeleton className="h-14" /></div> : !tasks?.length ? <Empty title="No pending tasks" hint="You are clear. New escalations and reviews show up here automatically." /> :
          groups.map(([s, l]) => (
            <div key={s}><p className={`border-b border-line bg-sunken/60 px-5 py-2 text-xs font-semibold ${s === 'urgent' ? 'text-alert' : 'text-sub'}`}>{s === 'urgent' ? 'Urgent' : 'Routine'} · {l.length}</p>
              <ul className="divide-y divide-line/60">{l.map((t) => (
                <li key={t.id}><button onClick={() => go(target[t.type] || 'overview')} className="row-hover group flex w-full items-center gap-4 px-5 py-3.5 text-left">
                  <ClipboardCheck size={17} className={s === 'urgent' ? 'text-alert' : 'text-faint'} /><span className="min-w-0 flex-1"><span className="block truncate text-[13.5px] font-semibold">{t.title}</span><span className="text-xs text-sub">{words(t.type)} · {timeAgo(t.created_at)}</span></span>
                  <Badge tone={s === 'urgent' ? 'alert' : 'neutral'}>{s}</Badge><ArrowRight size={15} className="text-faint transition-transform group-hover:translate-x-1" /></button></li>))}</ul></div>))}
      </Card>
      <p className="mt-4 flex items-center gap-2 text-xs text-faint"><ShieldCheck size={13} />This workbench only shows actions your role can perform. Shift rosters can be connected to your HR system later.</p>
    </>
  );
}
