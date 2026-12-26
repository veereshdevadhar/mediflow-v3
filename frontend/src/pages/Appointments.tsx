import React, { useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { CalendarClock, CalendarPlus, ChevronLeft, ChevronRight, Clock, LogIn, Stethoscope, UserRound, XCircle } from 'lucide-react';
import { post } from '../lib/api';
import { useLoad, useToast, fmtDT } from '../lib/hooks';
import { can } from '../lib/perms';
import { Badge, Button, Card, Counter, Drawer, Empty, ErrorNote, Field, Input, Notice, PageHeader, PatientSelect, Select, Skeleton, Textarea } from '../lib/ui';

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const addDays = (d: Date, n: number) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };
const tone: Record<string, any> = { scheduled: 'brand', checked_in: 'ok', completed: 'ok', cancelled: 'neutral', no_show: 'warn' };
const localInput = (d: Date) => `${iso(d)}T${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;

export default function Appointments({ user, go }: any) {
  const toast = useToast();
  const { data: all, loading, error, reload } = useLoad<any[]>('/appointments', { poll: 30000 });
  const { data: doctors } = useLoad<any[]>('/appointments/doctors');
  const { data: patients } = useLoad<any[]>('/patients');
  const [day, setDay] = useState(() => new Date());
  const [doc, setDoc] = useState('all');
  const [book, setBook] = useState(false);
  const [resch, setResch] = useState<any>(null);
  const [cancel, setCancel] = useState<any>(null);
  const empty = () => { const t = new Date(Date.now() + 3600e3); t.setMinutes(Math.ceil(t.getMinutes() / 15) * 15, 0, 0); return { patient_id: '', doctor_id: '', department: 'General Medicine', scheduled_at: localInput(t), duration_minutes: 15, reason: '' }; };
  const [f, setF] = useState<any>(empty());
  const [when, setWhen] = useState(''); const [reason, setReason] = useState(''); const [noShow, setNoShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const write = can(user.role, 'appointments:write');
  const dayKey = iso(day), todayKey = iso(new Date());
  const counts = useMemo(() => { const m: Record<string, number> = {}; (all || []).forEach((a) => { if (['scheduled', 'checked_in'].includes(a.status)) m[a.scheduled_at.slice(0, 10)] = (m[a.scheduled_at.slice(0, 10)] || 0) + 1; }); return m; }, [all]);
  const rows = (all || []).filter((a) => a.scheduled_at.startsWith(dayKey) && (doc === 'all' || a.doctor_id === doc));
  const stat = (s: string) => rows.filter((a) => a.status === s).length;
  const week = Array.from({ length: 7 }, (_, i) => addDays(day, i - 3));

  async function run(fn: () => Promise<any>, ok: string) { setBusy(true); try { await fn(); toast(ok); reload(); return true; } catch (e: any) { toast(e.message, 'error'); return false; } finally { setBusy(false); } }
  async function create() {
    if (!f.patient_id) { toast('Choose a registered patient.', 'warn'); return; }
    if (await run(() => post('/appointments', { ...f, doctor_id: f.doctor_id || null }), 'Appointment booked.')) { setBook(false); setDay(new Date(f.scheduled_at)); setF(empty()); }
  }

  return (
    <>
      <PageHeader title="Appointments" sub="Book, move and check in scheduled visits. Double-booking a doctor is blocked."
        actions={write ? <Button onClick={() => { setF(empty()); setBook(true); }}><CalendarPlus size={15} />Book appointment</Button> : undefined} />
      {error && <ErrorNote retry={reload}>{error}</ErrorNote>}

      <div className="card mb-5 flex flex-wrap items-center gap-3 p-3">
        <Button variant="ghost" size="sm" onClick={() => setDay(addDays(day, -1))} aria-label="Previous day"><ChevronLeft size={16} /></Button>
        <div className="flex flex-1 items-stretch gap-1.5 overflow-x-auto">
          {week.map((d, wi) => { const k = iso(d), sel = k === dayKey; return (
            <button key={k} onClick={() => setDay(d)} className={`relative min-w-[48px] flex-1 rounded-xl px-1 py-2 text-center transition-colors sm:min-w-[64px] sm:px-2 ${wi === 0 || wi === 6 ? 'hidden sm:block' : ''} ${sel ? 'text-white' : 'text-sub hover:bg-sunken'}`}>
              {sel && <motion.span layoutId="day-pill" className="absolute inset-0 rounded-xl" style={{ background: 'linear-gradient(160deg, rgb(var(--signal)), rgb(var(--brand)))', boxShadow: '0 10px 20px -10px rgb(var(--brand))' }} transition={{ type: 'spring', stiffness: 420, damping: 34 }} />}
              <span className="relative block text-[11px] font-semibold">{d.toLocaleDateString(undefined, { weekday: 'short' })}</span>
              <span className="num relative block font-display text-xl font-bold leading-tight">{d.getDate()}</span>
              <span className={`num relative mt-0.5 inline-block min-w-[18px] rounded-full px-1.5 text-[10px] font-bold ${counts[k] ? (sel ? 'bg-white/25' : 'bg-brand/12 text-brand') : 'opacity-0'}`}>{counts[k] || 0}</span>
              {k === todayKey && !sel && <span className="absolute right-2 top-2 h-1.5 w-1.5 rounded-full bg-brand" />}
            </button>); })}
        </div>
        <Button variant="ghost" size="sm" onClick={() => setDay(addDays(day, 1))} aria-label="Next day"><ChevronRight size={16} /></Button>
        <div className="flex items-center gap-2"><Button variant="secondary" size="sm" onClick={() => setDay(new Date())}>Today</Button>
          <div className="w-44"><Select value={doc} onChange={(e: any) => setDoc(e.target.value)} options={[['all', 'All doctors'], ...(doctors || []).map((d) => [d.id, d.name] as [string, string])]} /></div></div>
      </div>

      <div className="mb-5 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[['Scheduled', stat('scheduled'), 'text-brand'], ['Checked in', stat('checked_in'), 'text-ok'], ['Cancelled', stat('cancelled'), 'text-sub'], ['No-show', stat('no_show'), 'text-warn']].map(([l, v, c]) => (
          <div key={l as string} className="card card-lift p-4"><p className="text-xs font-medium text-sub">{l}</p><p className={`mt-1 font-display text-3xl font-bold leading-none ${c}`}><Counter value={v as number} /></p></div>))}
      </div>

      <Card title={day.toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' })} sub={`${rows.length} appointment${rows.length === 1 ? '' : 's'}`} pad={false}>
        {loading && !all ? <div className="space-y-3 p-5"><Skeleton className="h-16" /><Skeleton className="h-16" /></div> : !rows.length ? <Empty title="Nothing booked for this day" hint={write ? 'Use Book appointment to add a visit.' : undefined} /> :
          <ol className="relative px-5 py-4">
            <span className="absolute bottom-6 left-[88px] top-6 w-px bg-line" />
            <AnimatePresence initial={false}>
              {rows.map((a, i) => (
                <motion.li key={a.id} layout initial={{ opacity: 0, x: -14 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 14 }} transition={{ delay: Math.min(i, 10) * .04, type: 'spring', stiffness: 280, damping: 28 }} className="relative flex gap-5 py-2.5">
                  <div className="w-[64px] shrink-0 pt-3 text-right"><p className="num font-display text-[17px] font-bold leading-none">{a.scheduled_at.slice(11, 16)}</p><p className="num mt-1 text-[11px] text-faint">{a.duration_minutes} min</p></div>
                  <span className={`relative z-10 mt-4 h-3 w-3 shrink-0 rounded-full border-2 border-surface ${a.status === 'checked_in' ? 'bg-ok' : a.status === 'scheduled' ? 'bg-brand' : 'bg-faint'}`} style={{ boxShadow: '0 0 0 3px rgb(var(--surface))' }} />
                  <div className={`card card-lift min-w-0 flex-1 p-4 ${['cancelled', 'no_show'].includes(a.status) ? 'opacity-60' : ''}`}>
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0"><p className="flex items-center gap-2 text-[14.5px] font-semibold"><UserRound size={14} className="text-faint" />{a.patient_name}</p>
                        <p className="mt-0.5 flex flex-wrap items-center gap-x-3 text-xs text-sub"><span className="flex items-center gap-1"><Stethoscope size={12} />{a.doctor_name || 'Any available doctor'}</span><span>{a.department}</span>{a.reschedule_count > 0 && <span className="flex items-center gap-1 text-warn"><Clock size={12} />moved {a.reschedule_count}×</span>}</p></div>
                      <Badge tone={tone[a.status] || 'neutral'} dot>{a.status.replace('_', ' ')}</Badge>
                    </div>
                    {a.reason && <p className="mt-2 text-[13px] text-sub">{a.reason}</p>}
                    {a.cancel_reason && <p className="mt-2 text-xs text-faint">Reason: {a.cancel_reason}</p>}
                    {write && a.status === 'scheduled' && (
                      <div className="mt-3 flex flex-wrap gap-2">
                        {a.scheduled_at.startsWith(todayKey) && <Button size="sm" loading={busy} onClick={() => run(() => post(`/appointments/${a.id}/check-in`), 'Checked in. A queue token was issued.')}><LogIn size={13} />Check in</Button>}
                        <Button size="sm" variant="secondary" onClick={() => { setResch(a); setWhen(a.scheduled_at); }}><CalendarClock size={13} />Reschedule</Button>
                        <Button size="sm" variant="ghost" onClick={() => { setCancel(a); setReason(''); setNoShow(false); }}><XCircle size={13} />Cancel</Button>
                      </div>)}
                    {a.status === 'checked_in' && <button onClick={() => go('queue')} className="mt-3 text-xs font-semibold text-brand hover:underline">Open in OPD queue</button>}
                  </div>
                </motion.li>))}
            </AnimatePresence>
          </ol>}
      </Card>

      <Drawer open={book} onClose={() => setBook(false)} title="Book appointment" sub="Pick a registered patient and a free slot." width={500} footer={<><Button variant="secondary" onClick={() => setBook(false)}>Cancel</Button><Button onClick={create} loading={busy}><CalendarPlus size={15} />Book</Button></>}>
        <div className="space-y-4">
          <PatientSelect patients={patients} value={f.patient_id} onChange={(v: string) => setF({ ...f, patient_id: v })} />
          <Field label="Doctor" hint="Leave blank to book without a named doctor (no clash check)."><Select value={f.doctor_id} onChange={(e: any) => setF({ ...f, doctor_id: e.target.value })} options={[['', 'No named doctor'], ...(doctors || []).map((d) => [d.id, d.name] as [string, string])]} /></Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Date and time"><Input type="datetime-local" step={900} value={f.scheduled_at} onChange={(e: any) => setF({ ...f, scheduled_at: e.target.value })} /></Field>
            <Field label="Length"><Select value={String(f.duration_minutes)} onChange={(e: any) => setF({ ...f, duration_minutes: Number(e.target.value) })} options={[['10', '10 min'], ['15', '15 min'], ['20', '20 min'], ['30', '30 min'], ['45', '45 min'], ['60', '60 min']]} /></Field>
          </div>
          <Field label="Department"><Select value={f.department} onChange={(e: any) => setF({ ...f, department: e.target.value })} options={['General Medicine', 'Cardiology', 'Pediatrics', 'Orthopedics', 'Gynecology', 'Dermatology', 'ENT']} /></Field>
          <Field label="Reason for visit"><Textarea value={f.reason} onChange={(e: any) => setF({ ...f, reason: e.target.value })} /></Field>
        </div>
      </Drawer>
      <Drawer open={!!resch} onClose={() => setResch(null)} title="Reschedule" sub={resch ? `${resch.patient_name} · now ${fmtDT(resch.scheduled_at)}` : ''} width={440} footer={<><Button variant="secondary" onClick={() => setResch(null)}>Keep current time</Button><Button loading={busy} onClick={async () => { if (await run(() => post(`/appointments/${resch.id}/reschedule`, { scheduled_at: when }), 'Appointment moved.')) setResch(null); }}>Move appointment</Button></>}>
        <Field label="New date and time"><Input type="datetime-local" step={900} value={when} onChange={(e: any) => setWhen(e.target.value)} /></Field>
      </Drawer>
      <Drawer open={!!cancel} onClose={() => setCancel(null)} title="Cancel appointment" sub={cancel ? `${cancel.patient_name} · ${fmtDT(cancel.scheduled_at)}` : ''} width={440} footer={<><Button variant="secondary" onClick={() => setCancel(null)}>Keep appointment</Button><Button variant="danger" loading={busy} onClick={async () => { if (reason.trim().length < 3) { toast('Add a short reason.', 'warn'); return; } if (await run(() => post(`/appointments/${cancel.id}/cancel`, { reason, no_show: noShow }), noShow ? 'Marked as no-show.' : 'Appointment cancelled.')) setCancel(null); }}>Confirm</Button></>}>
        <div className="space-y-4"><Field label="Reason"><Textarea value={reason} onChange={(e: any) => setReason(e.target.value)} /></Field>
          <label className="flex cursor-pointer items-center gap-3 rounded-lg border border-line p-3 text-[13px]"><input type="checkbox" className="h-4 w-4 accent-[rgb(var(--brand))]" checked={noShow} onChange={(e) => setNoShow(e.target.checked)} />The patient did not attend (no-show)</label>
          <Notice tone="neutral">The slot is released immediately for other bookings.</Notice></div>
      </Drawer>
    </>
  );
}
