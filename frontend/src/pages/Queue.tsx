import React, { useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Megaphone, Play, CheckCheck, UserX, XCircle, Ticket, Clock } from 'lucide-react';
import { patch, post } from '../lib/api';
import { useLoad, useToast, words } from '../lib/hooks';
import { can } from '../lib/perms';
import { Badge, Button, Card, Counter, Drawer, Empty, ErrorNote, Field, PageHeader, PatientSelect, Select, SkeletonRows } from '../lib/ui';

const tok = (q: any) => `${(q.department || 'GEN').replace(/[^A-Za-z]/g, '').slice(0, 3).toUpperCase()}-${String(q.token).padStart(3, '0')}`;
const depts = ['General Medicine', 'Cardiology', 'Neurology', 'Orthopedics', 'Pulmonology', 'Gastroenterology'];
const palette = ['#C91C54', '#F0628C', '#D48908', '#8E4FC4', '#14946C', '#D93025'];

export default function Queue({ user }: any) {
  const toast = useToast();
  const { data: rows, loading, error, reload } = useLoad<any[]>('/queue', { poll: 10000 });
  const { data: patients } = useLoad<any[]>(can(user.role, 'patients:read') ? '/patients' : null);
  const [dlg, setDlg] = useState(false);
  const [f, setF] = useState({ patient_id: '', patient_name: '', department: 'General Medicine', priority: 'routine' });
  const canWrite = can(user.role, 'queue:write');
  const list = rows || [];
  const serving = list.filter((q) => q.status === 'called' || q.status === 'in_consultation');
  const waiting = list.filter((q) => q.status === 'waiting');
  const now = serving[0];
  const byDept = useMemo(() => depts.map((d, i) => ({ d, n: list.filter((q) => q.department === d).length, c: palette[i] })).filter((x) => x.n > 0), [list]);
  const total = byDept.reduce((a, b) => a + b.n, 0);
  const maxWait = waiting.reduce((m, q) => Math.max(m, q.estimated_wait_minutes || 0), 0);

  async function checkIn() {
    if (!f.patient_id) { toast('Select a registered patient to check in.', 'warn'); return; }
    try { const d = await post('/queue', f); toast(`Token ${tok(d)} issued`); setDlg(false); setF({ ...f, patient_id: '', patient_name: '' }); reload(); } catch (e: any) { toast(e.message, 'error'); }
  }
  async function set(q: any, status: string) { try { await patch(`/queue/${q.id}`, { status }); reload(); } catch (e: any) { toast(e.message, 'error'); } }
  const next = (q: any): [string, string, any][] => q.status === 'waiting' ? [['called', 'Call', Megaphone]] : q.status === 'called' ? [['in_consultation', 'Start', Play], ['no_show', 'No-show', UserX]] : [['completed', 'Complete', CheckCheck]];

  return (
    <>
      <PageHeader title="OPD queue" sub="Live tokens by department. Priority must come from a clinician's assessment; the queue never triages." actions={canWrite ? <Button onClick={() => setDlg(true)}><Ticket size={15} />Check in patient</Button> : undefined} />
      {error && <div className="mb-4"><ErrorNote retry={reload}>{error}</ErrorNote></div>}
      <div className="relative overflow-hidden rounded-3xl bg-ink p-6 text-white shadow-pop sm:p-8" style={{ background: 'radial-gradient(800px 360px at 90% 0%, rgb(240 98 140 / .22), transparent 60%), rgb(40 9 22)' }}>
        <div className="grid gap-8 lg:grid-cols-[1.1fr_1.4fr]">
          <div>
            <p className="flex items-center gap-2 text-sm font-semibold text-signal"><Megaphone size={16} />Now serving</p>
            <AnimatePresence mode="wait">
              <motion.div key={now?.id || 'none'} initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -14 }} transition={{ duration: .3 }}>
                {now ? <><div className="num mt-3 font-display text-[84px] font-extrabold leading-none tracking-tight sm:text-[104px]">{tok(now)}</div>
                  <p className="mt-3 text-lg text-white/80">{now.department}</p><p className="text-sm text-white/50">{now.patient_name} · {words(now.status)}</p></>
                  : <div className="mt-3"><div className="font-display text-5xl font-bold text-white/25">No one called</div><p className="mt-2 text-sm text-white/50">Call the next token from the list below.</p></div>}
              </motion.div>
            </AnimatePresence>
          </div>
          <div>
            <p className="mb-3 text-sm font-semibold text-white/60">Up next</p>
            <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
              {waiting.slice(0, 9).map((q) => (
                <div key={q.id} className="rounded-xl border border-white/10 bg-white/5 px-3.5 py-3"><div className="num font-display text-xl font-bold">{tok(q)}</div><div className="truncate text-xs text-white/50">{q.department}</div>
                  <div className="num mt-1 flex items-center gap-1 text-[11px] text-signal"><Clock size={11} />~{q.estimated_wait_minutes} min</div></div>))}
              {!waiting.length && <p className="col-span-full text-sm text-white/45">No one is waiting.</p>}
            </div>
          </div>
        </div>
        <div className="mt-7 grid grid-cols-3 gap-4 border-t border-white/10 pt-5 text-center sm:text-left">
          {[['Waiting', waiting.length], ['With a clinician', serving.length], ['Longest estimated wait (min)', maxWait]].map(([l, v]) => <div key={l as string}><div className="font-display text-3xl font-bold"><Counter value={v} /></div><div className="text-xs text-white/50">{l}</div></div>)}
        </div>
      </div>
      <p className="mb-5 mt-2 text-xs text-faint">Wait times are a simple estimate (position × minutes per patient). They are not a validated scheduling model.</p>

      <div className="grid gap-5 xl:grid-cols-[1fr_320px]">
        <Card title="Active tokens" sub="Ordered by department, then priority, then token" pad={false}>
          {loading && !rows ? <SkeletonRows n={5} /> : !list.length ? <Empty title="The queue is empty" hint="Check in a patient to issue a token." /> :
            <ul className="divide-y divide-line/70">
              <AnimatePresence initial={false}>
                {list.map((q) => (
                  <motion.li layout key={q.id} initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0, x: 20 }} className="flex flex-wrap items-center gap-4 px-5 py-3.5">
                    <div className="num grid h-12 w-[78px] shrink-0 place-items-center rounded-xl bg-brand/10 font-display text-[15px] font-bold text-brand">{tok(q)}</div>
                    <div className="min-w-[160px] flex-1"><p className="text-[14px] font-semibold">{q.patient_name}</p><p className="text-xs text-sub">{q.department}</p></div>
                    {q.priority !== 'routine' && <Badge tone={q.priority === 'urgent_clinician_assessed' ? 'alert' : 'warn'}>{q.priority === 'urgent_clinician_assessed' ? 'Urgent (clinician assessed)' : 'Authorised priority'}</Badge>}
                    <Badge tone={q.status === 'waiting' ? 'warn' : 'ok'} dot>{words(q.status)}</Badge>
                    {canWrite && <div className="ml-auto flex gap-1.5">
                      {next(q).map(([s, l, I]) => <Button key={s} size="sm" variant={s === 'no_show' ? 'ghost' : 'secondary'} onClick={() => set(q, s)}><I size={13} />{l}</Button>)}
                      <Button size="sm" variant="ghost" onClick={() => set(q, 'cancelled')} aria-label="Cancel token"><XCircle size={14} /></Button></div>}
                  </motion.li>))}
              </AnimatePresence>
            </ul>}
        </Card>
        <Card title="By department" sub="Active tokens">
          {!total ? <p className="py-6 text-center text-sm text-faint">No data yet</p> : (
            <>
              <Donut data={byDept} total={total} />
              <ul className="mt-4 space-y-2">{byDept.map((x) => <li key={x.d} className="flex items-center gap-2.5 text-[13px]"><span className="h-2.5 w-2.5 rounded-full" style={{ background: x.c }} /><span className="flex-1">{x.d}</span><span className="num font-semibold">{x.n}</span></li>)}</ul>
            </>)}
        </Card>
      </div>

      <Drawer open={dlg} onClose={() => setDlg(false)} title="Check in patient" sub="Issues a department token." width={480} footer={<><Button variant="secondary" onClick={() => setDlg(false)}>Cancel</Button><Button onClick={checkIn}>Issue token</Button></>}>
        <div className="space-y-4">
          <PatientSelect patients={patients} value={f.patient_id} onChange={(v: string, p: any) => setF({ ...f, patient_id: v, patient_name: p ? `${p.first_name} ${p.last_name}`.trim() : '' })} />
          <Field label="Department"><Select value={f.department} onChange={(e: any) => setF({ ...f, department: e.target.value })} options={depts} /></Field>
          <Field label="Priority" hint="Anything above routine must reflect an authorised clinical assessment."><Select value={f.priority} onChange={(e: any) => setF({ ...f, priority: e.target.value })} options={[['routine', 'Routine'], ['authorized_priority', 'Authorised priority'], ['urgent_clinician_assessed', 'Urgent, clinician assessed']]} /></Field>
        </div>
      </Drawer>
    </>
  );
}

function Donut({ data, total }: { data: { d: string; n: number; c: string }[]; total: number }) {
  const r = 52, c = 2 * Math.PI * r; let off = 0;
  return (
    <div className="relative mx-auto h-[150px] w-[150px]">
      <svg viewBox="0 0 140 140" className="-rotate-90">
        <circle cx="70" cy="70" r={r} fill="none" stroke="rgb(var(--sunken))" strokeWidth="18" />
        {data.map((x) => { const len = (x.n / total) * c; const el = <motion.circle key={x.d} cx="70" cy="70" r={r} fill="none" stroke={x.c} strokeWidth="18" strokeDasharray={`${Math.max(0, len - 2)} ${c}`} strokeDashoffset={-off} initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: .6 }} />; off += len; return el; })}
      </svg>
      <div className="absolute inset-0 grid place-items-center text-center"><div><div className="num font-display text-3xl font-bold leading-none">{total}</div><div className="text-[11px] text-sub">active</div></div></div>
    </div>
  );
}
