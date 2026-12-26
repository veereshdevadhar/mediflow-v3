import React from 'react';
import { motion } from 'framer-motion';
import { ArrowRight, BedDouble, CheckCircle2, FlaskConical, HeartPulse, Siren, Ticket, UserPlus, Users, Database, Cpu, AlertTriangle } from 'lucide-react';
import { useLoad, timeAgo, words } from '../lib/hooks';
import { legacy } from '../lib/api';
import { Badge, Card, Counter, Empty, PageHeader, Ring, Skeleton, Button, Notice } from '../lib/ui';
import { can } from '../lib/perms';

const target: Record<string, string> = { triage_escalation: 'triage', clinical_note: 'notes', critical_lab_result: 'labs', admission_request: 'beds', vital_alert: 'monitoring', queue_waiting: 'queue', rx_verification: 'pharmacy', rx_dispense: 'pharmacy', inventory_alert: 'pharmacy' };

export default function Overview({ user, go }: any) {
  const { data: sum, loading: l1 } = useLoad<any>('/workbench/summary', { poll: 30000 });
  const { data: tasks, loading: l2 } = useLoad<any[]>('/workbench/tasks', { poll: 20000 });
  const { data: beds } = useLoad<any[]>(can(user.role, 'beds:read') ? '/beds' : null, { poll: 30000 });
  const { data: ops } = useLoad<any>(can(user.role, 'ops:read') ? '/operations/copilot' : null, { poll: 60000 });
  const { data: health } = useLoad<any>(null);
  const [h, setH] = React.useState<any>(null);
  React.useEffect(() => { legacy('/health').then(setH).catch(() => setH({ status: 'down' })); }, []);
  const m = sum?.metrics || {};
  const hour = new Date().getHours();
  const hello = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening';
  const first = /^mediflow/i.test(user.name || '') ? '' : (user.name || '').replace(/^(Dr\.?|Nurse)\s+/i, '').split(' ')[0];
  const occupied = (beds || []).filter((b) => b.status === 'occupied').length;
  const cleaning = (beds || []).filter((b) => b.status === 'cleaning').length;
  const wards = Array.from(new Set((beds || []).map((b) => b.ward)));
  const kpis: [string, any, any, string][] = [
    ['Registered patients', m.patients, Users, 'text-brand'], ['OPD waiting', m.queue_waiting, Ticket, 'text-brand'], ['Open triage cases', m.triage_open, Siren, 'text-alert'],
    ['Lab orders pending', m.labs_pending, FlaskConical, 'text-warn'], ['Beds available', m.beds_available, BedDouble, 'text-ok'], ['Unacknowledged vital alerts', m.critical_alerts, HeartPulse, 'text-alert'],
  ];
  const quick = [
    can(user.role, 'patients:write') && ['Register patient', UserPlus, () => go('patients', 'new')],
    can(user.role, 'triage:write') && ['Start triage', Siren, () => go('triage')],
    can(user.role, 'queue:write') && ['Check in patient', Ticket, () => go('queue')],
    can(user.role, 'labs:write') && ['Order a test', FlaskConical, () => go('labs')],
  ].filter(Boolean) as any[];

  return (
    <>
      <PageHeader title={first ? `${hello}, ${first}` : hello} sub={new Date().toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' }) + ' · Here is what needs people right now.'}
        actions={quick.map(([label, I, fn]: any) => <Button key={label} variant="secondary" onClick={fn}><I size={15} />{label}</Button>)} />

      <div className="grid gap-5 xl:grid-cols-[1.6fr_1fr]">
        <Card title="Needs attention" sub="Urgent items first. Each opens in its own module." action={tasks?.length ? <Badge tone={tasks.some((t) => t.severity === 'urgent') ? 'alert' : 'neutral'} dot>{tasks.length} open</Badge> : null} pad={false}>
          {l2 && !tasks ? <div className="space-y-2 p-5"><Skeleton className="h-14" /><Skeleton className="h-14" /><Skeleton className="h-14" /></div>
            : !tasks?.length ? <Empty title="Nothing waiting on you" hint="Escalations, critical results and admissions that need action will appear here." />
            : <ul className="divide-y divide-line/70 px-2 pb-2 pt-3">
                {tasks.slice(0, 7).map((t, i) => (
                  <motion.li key={t.id} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * .04 }}>
                    <button onClick={() => go(target[t.type] || 'overview')} className="row-hover group flex w-full items-center gap-4 rounded-xl px-3 py-3 text-left">
                      <span className={`relative grid h-9 w-9 shrink-0 place-items-center rounded-xl ${t.severity === 'urgent' ? 'bg-alert/12 text-alert' : 'bg-sunken text-sub'}`}>
                        {t.severity === 'urgent' ? <Siren size={17} /> : <CheckCircle2 size={17} />}
                      </span>
                      <span className="min-w-0 flex-1"><span className="block truncate text-[13.5px] font-semibold">{t.title}</span><span className="text-xs text-sub">{words(t.type)} · {timeAgo(t.created_at)}</span></span>
                      <ArrowRight size={15} className="text-faint transition-transform group-hover:translate-x-1 group-hover:text-brand" />
                    </button>
                  </motion.li>
                ))}
              </ul>}
        </Card>

        <div className="space-y-5">
          {beds && (
            <Card title="Bed occupancy" sub={`${beds.length} beds across ${wards.length} wards`} action={<button className="text-xs font-semibold text-brand hover:underline" onClick={() => go('beds')}>Open board</button>}>
              <div className="flex items-center gap-5">
                <Ring value={occupied} max={beds.length || 1} size={108} stroke={11} color="rgb(var(--brand))">
                  <div><div className="font-display text-2xl font-bold num leading-none">{beds.length ? Math.round((occupied / beds.length) * 100) : 0}%</div><div className="text-[10px] text-sub">occupied</div></div>
                </Ring>
                <div className="flex-1 space-y-2.5">
                  {wards.map((w) => { const wb = beds.filter((b) => b.ward === w); const o = wb.filter((b) => b.status === 'occupied').length; return (
                    <div key={w}><div className="mb-1 flex justify-between text-xs"><span className="font-medium">{w}</span><span className="num text-sub">{o}/{wb.length}</span></div>
                      <div className="h-1.5 rounded-full bg-sunken"><div className="bar-in h-full rounded-full bg-brand" style={{ width: `${(o / wb.length) * 100}%` }} /></div></div>); })}
                  <p className="pt-1 text-xs text-sub"><span className="num font-semibold text-ok">{m.beds_available ?? '—'}</span> available{cleaning ? <> · <span className="num font-semibold text-warn">{cleaning}</span> being cleaned</> : null}</p>
                </div>
              </div>
            </Card>
          )}
          <Card title="System status" sub="Live from the backend">
            <ul className="space-y-3 text-[13px]">
              <li className="flex items-center gap-3"><Database size={16} className="text-sub" /><span className="flex-1">Database</span>{h ? <Badge tone={h.database === 'connected' ? 'ok' : 'alert'} dot>{h.database || 'unreachable'}</Badge> : <Skeleton className="h-5 w-20" />}</li>
              <li className="flex items-center gap-3"><Cpu size={16} className="text-sub" /><span className="flex-1">Local AI model</span>{h ? <Badge tone={String(h.ollama).startsWith('connected') ? 'ok' : 'warn'} dot>{String(h.ollama).startsWith('connected') ? 'connected' : 'rule-based fallback'}</Badge> : <Skeleton className="h-5 w-24" />}</li>
            </ul>
          </Card>
        </div>
      </div>

      <div className="card mt-5 grid grid-cols-2 divide-line sm:grid-cols-3 sm:divide-x xl:grid-cols-6">
        {kpis.map(([label, v, I, c], i) => (
          <div key={label} className={`p-5 ${i >= 2 ? 'border-t border-line sm:border-t-0' : ''} ${i >= 3 ? 'sm:border-t' : ''} ${i >= 6 ? '' : 'xl:border-t-0'}`}>
            <div className="flex items-center gap-2 text-xs font-medium text-sub"><I size={14} className={c} />{label}</div>
            <div className="mt-2 font-display text-[34px] font-bold leading-none">{l1 && !sum ? <Skeleton className="h-8 w-12" /> : <Counter value={v ?? 0} />}</div>
          </div>
        ))}
      </div>

      {ops?.insights?.length > 0 && (
        <div className="mt-5 grid gap-3 md:grid-cols-3">
          {ops.insights.map((x: any, i: number) => (
            <Notice key={i} tone={x.severity === 'urgent' ? 'alert' : 'warn'} icon={<AlertTriangle size={16} />}>{x.message}</Notice>
          ))}
        </div>
      )}
      <p className="mt-6 text-xs text-faint">AI in MediFlow organises information. Triage, diagnosis, prescribing, escalation and discharge decisions stay with authorised clinical staff.</p>
    </>
  );
}
