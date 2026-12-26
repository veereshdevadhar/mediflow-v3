import React, { useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import { ArrowRightLeft, BedDouble, Brush, CheckCircle2, LogOut, Plus, UserRound } from 'lucide-react';
import { get, post } from '../lib/api';
import { useLoad, useToast, fmtDT, fullName, words } from '../lib/hooks';
import { can } from '../lib/perms';
import { Badge, Button, Card, Counter, Drawer, Empty, ErrorNote, Field, PageHeader, PatientSelect, Ring, Select, SearchBox, Skeleton, Tabs, Textarea, statusTone } from '../lib/ui';

const st: Record<string, { ring: string; chip: string; label: string }> = {
  available: { ring: 'border-ok/40', chip: 'ok', label: 'Available' }, occupied: { ring: 'border-brand/50', chip: 'brand', label: 'Occupied' },
  cleaning: { ring: 'border-warn/50', chip: 'warn', label: 'Cleaning' }, reserved: { ring: 'border-warn/50', chip: 'warn', label: 'Reserved' },
};

export default function Beds({ user }: any) {
  const toast = useToast();
  const { data: beds, loading, error, reload } = useLoad<any[]>('/beds', { poll: 20000 });
  const { data: adm, reload: reloadA } = useLoad<any[]>('/admissions', { poll: 20000 });
  const { data: patients } = useLoad<any[]>('/patients');
  const [q, setQ] = useState(''); const [ward, setWard] = useState('all'); const [status, setStatus] = useState('all');
  const [dlg, setDlg] = useState(false); const [f, setF] = useState({ patient_id: '', ward: 'General Ward' });
  const [tr, setTr] = useState<any>(null); const [trBed, setTrBed] = useState(''); const [trWhy, setTrWhy] = useState(''); const [trHist, setTrHist] = useState<any[]>([]);
  const [dis, setDis] = useState<any>(null); const [summary, setSummary] = useState('');
  const pmap = useMemo(() => Object.fromEntries((patients || []).map((p) => [p.id, p])), [patients]);
  const wards = Array.from(new Set((beds || []).map((b) => b.ward)));
  const shown = (beds || []).filter((b) => (ward === 'all' || b.ward === ward) && (status === 'all' || b.status === status) && `${b.bed_number} ${fullName(pmap[b.patient_id] || {})}`.toLowerCase().includes(q.toLowerCase()));
  const count = (s: string) => (beds || []).filter((b) => b.status === s).length;
  const occ = count('occupied');
  const pending = (adm || []).filter((a) => a.status === 'requested');
  const admitted = (adm || []).filter((a) => a.status === 'admitted');
  const canAdmit = can(user.role, 'admissions:write'); const canDischarge = ['doctor', 'admin'].includes(user.role);

  async function request() {
    if (!f.patient_id) { toast('Select a patient to admit.', 'warn'); return; }
    try { await post('/admissions', f); toast('Admission requested.'); setDlg(false); reloadA(); } catch (e: any) { toast(e.message, 'error'); }
  }
  async function assign(a: any) {
    const b = (beds || []).find((x) => x.ward === a.ward && x.status === 'available'); if (!b) { toast(`No bed is free in ${a.ward}.`, 'warn'); return; }
    try { await post(`/admissions/${a.id}/assign-bed`, { bed_id: b.id }); toast(`${b.bed_number} assigned to ${a.patient_name}.`); reload(); reloadA(); } catch (e: any) { toast(e.message, 'error'); }
  }
  async function discharge() {
    try { await post(`/admissions/${dis.id}/discharge`, { discharge_summary: summary }); toast('Discharge recorded. The bed is now being cleaned.'); setDis(null); setSummary(''); reload(); reloadA(); } catch (e: any) { toast(e.message, 'error'); }
  }
  async function openTransfer(a: any) { setTr(a); setTrBed(''); setTrWhy(''); setTrHist([]); try { setTrHist(await get(`/admissions/${a.id}/transfers`)); } catch { /* history is optional */ } }
  async function transfer() {
    if (!trBed || trWhy.trim().length < 3) { toast('Choose the new bed and give a short reason.', 'warn'); return; }
    try { const d = await post(`/admissions/${tr.id}/transfer`, { bed_id: trBed, reason: trWhy }); toast(`Moved to ${d.to_bed} (${d.to_ward}). The old bed is now being cleaned.`); setTr(null); reload(); reloadA(); } catch (e: any) { toast(e.message, 'error'); }
  }
  async function clean(b: any, s: string) { try { await post(`/beds/${b.id}/cleaning`, { status: s }); reload(); } catch (e: any) { toast(e.message, 'error'); } }

  return (
    <>
      <PageHeader title="Beds and admissions" sub="Ward availability, admissions and bed turnaround." actions={canAdmit ? <Button onClick={() => setDlg(true)}><Plus size={15} />Request admission</Button> : undefined} />
      {error && <ErrorNote retry={reload}>{error}</ErrorNote>}
      <div className="mb-5 grid gap-4 lg:grid-cols-[auto_1fr]">
        <div className="card flex items-center gap-5 p-5"><Ring value={occ} max={(beds || []).length || 1} size={100} stroke={11}><div><div className="num font-display text-2xl font-bold leading-none">{(beds || []).length ? Math.round((occ / beds!.length) * 100) : 0}%</div><div className="text-[10px] text-sub">occupied</div></div></Ring>
          <div><p className="text-sm font-semibold">Hospital occupancy</p><p className="text-xs text-sub">{occ} of {(beds || []).length} beds</p></div></div>
        <div className="card grid grid-cols-2 divide-line sm:grid-cols-4 sm:divide-x">
          {[['Total beds', (beds || []).length, ''], ['Available', count('available'), 'text-ok'], ['Occupied', occ, 'text-brand'], ['Cleaning', count('cleaning'), 'text-warn']].map(([l, v, c]) => <div key={l as string} className="p-5"><p className="text-xs font-medium text-sub">{l}</p><p className={`mt-1 font-display text-3xl font-bold ${c}`}><Counter value={v} /></p></div>)}
        </div>
      </div>
      <div className="grid gap-5 xl:grid-cols-[1fr_340px]">
        <div>
          <div className="mb-4 flex flex-wrap items-center gap-3">
            <SearchBox value={q} onChange={setQ} placeholder="Search bed or patient" className="w-full sm:w-64" />
            <Tabs id="ward" value={ward} onChange={setWard} tabs={[['all', 'All wards'], ...wards.map((w) => [w, w] as [string, string])]} />
            <div className="w-40"><Select value={status} onChange={(e: any) => setStatus(e.target.value)} options={[['all', 'Any status'], ['available', 'Available'], ['occupied', 'Occupied'], ['cleaning', 'Cleaning']]} /></div>
          </div>
          {loading && !beds ? <div className="grid gap-3 sm:grid-cols-2 2xl:grid-cols-3">{Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-36" />)}</div> : !shown.length ? <Card><Empty title="No beds match these filters" /></Card> :
            <div className="grid gap-3 sm:grid-cols-2 2xl:grid-cols-3">
              {shown.map((b, i) => { const s = st[b.status] || st.available; const p = pmap[b.patient_id]; return (
                <motion.div layout key={b.id} initial={{ opacity: 0, scale: .97 }} animate={{ opacity: 1, scale: 1 }} transition={{ delay: Math.min(i, 12) * .02 }} className={`card border-l-4 p-4 ${s.ring}`}>
                  <div className="flex items-start justify-between"><div className="flex items-center gap-2.5"><span className="grid h-9 w-9 place-items-center rounded-xl bg-sunken text-sub"><BedDouble size={17} /></span><div><p className="font-display text-[17px] font-bold leading-tight">{b.bed_number}</p><p className="text-xs text-sub">{b.ward} · {b.bed_type}</p></div></div><Badge tone={s.chip as any} dot>{s.label}</Badge></div>
                  {b.status === 'occupied' && <p className="mt-3 flex items-center gap-2 text-[13px]"><UserRound size={14} className="text-faint" />{p ? <><b>{fullName(p)}</b><span className="num text-xs text-sub">{p.mrn}</span></> : <span className="num text-sub">{b.patient_id}</span>}</p>}
                  {b.status === 'cleaning' && <p className="mt-3 text-xs text-sub">Cleaning since <span className="num">{fmtDT(b.cleaning_started_at)}</span></p>}
                  {canAdmit && b.status === 'cleaning' && <Button size="sm" variant="secondary" className="mt-3" onClick={() => clean(b, 'available')}><CheckCircle2 size={13} />Mark ready</Button>}
                </motion.div>); })}
            </div>}
        </div>
        <div className="space-y-5">
          <Card title="Waiting for a bed" sub={`${pending.length} request${pending.length === 1 ? '' : 's'}`} pad={false}>
            {!pending.length ? <Empty title="No pending requests" /> : <ul className="divide-y divide-line/70">{pending.map((a) => <li key={a.id} className="p-4"><p className="text-[14px] font-semibold">{a.patient_name}</p><p className="text-xs text-sub">{a.ward} · requested by {a.requested_by}</p>{canAdmit && <Button size="sm" className="mt-2.5" onClick={() => assign(a)}>Assign available bed</Button>}</li>)}</ul>}
          </Card>
          <Card title="Admitted" sub={`${admitted.length} patient${admitted.length === 1 ? '' : 's'}`} pad={false}>
            {!admitted.length ? <Empty title="No current inpatients" /> : <ul className="divide-y divide-line/70">{admitted.map((a) => <li key={a.id} className="p-4"><div className="flex items-center justify-between"><p className="text-[14px] font-semibold">{a.patient_name}</p><Badge tone="ok">{(beds || []).find((b) => b.id === a.bed_id)?.bed_number || a.ward}</Badge></div><p className="text-xs text-sub">Admitted <span className="num">{fmtDT(a.admitted_at)}</span></p>
              <div className="mt-2.5 flex flex-wrap gap-2">{['doctor', 'nurse', 'admin'].includes(user.role) && <Button size="sm" variant="secondary" onClick={() => openTransfer(a)}><ArrowRightLeft size={13} />Transfer</Button>}
              {canDischarge && <Button size="sm" variant="secondary" onClick={() => setDis(a)}><LogOut size={13} />Complete discharge</Button>}</div></li>)}</ul>}
          </Card>
        </div>
      </div>
      <Drawer open={dlg} onClose={() => setDlg(false)} title="Request admission" width={460} footer={<><Button variant="secondary" onClick={() => setDlg(false)}>Cancel</Button><Button onClick={request}>Request admission</Button></>}>
        <div className="space-y-4"><PatientSelect patients={patients} value={f.patient_id} onChange={(v: string) => setF({ ...f, patient_id: v })} /><Field label="Ward"><Select value={f.ward} onChange={(e: any) => setF({ ...f, ward: e.target.value })} options={['General Ward', 'ICU', 'Maternity']} /></Field></div>
      </Drawer>
      <Drawer open={!!tr} onClose={() => setTr(null)} title="Transfer to another bed" sub={tr?.patient_name} width={480} footer={<><Button variant="secondary" onClick={() => setTr(null)}>Cancel</Button><Button onClick={transfer}><ArrowRightLeft size={15} />Transfer patient</Button></>}>
        <div className="space-y-4">
          <Field label="New bed" hint="Only available beds are listed. Moving between wards is allowed."><Select value={trBed} onChange={(e: any) => setTrBed(e.target.value)} options={[['', 'Choose a bed'], ...(beds || []).filter((b) => b.status === 'available').map((b) => [b.id, `${b.ward} · ${b.bed_number}`] as [string, string])]} /></Field>
          <Field label="Reason for transfer"><Textarea value={trWhy} onChange={(e: any) => setTrWhy(e.target.value)} placeholder="e.g. needs closer monitoring" /></Field>
          {trHist.length > 0 && <div><p className="mb-2 text-xs font-semibold text-sub">Earlier moves</p><ul className="space-y-1.5 text-[13px]">{trHist.map((h) => <li key={h.id} className="rounded-lg bg-sunken px-3 py-2"><span className="font-medium">{h.from_bed} → {h.to_bed}</span> <span className="text-sub">· {h.reason} · {fmtDT(h.transferred_at)}</span></li>)}</ul></div>}
        </div>
      </Drawer>
      <Drawer open={!!dis} onClose={() => setDis(null)} title="Complete discharge" sub={dis?.patient_name} width={520} footer={<><Button variant="secondary" onClick={() => setDis(null)}>Cancel</Button><Button onClick={discharge}>Record discharge</Button></>}>
        <Field label="Discharge summary" hint="Written by the discharging clinician. The bed moves to cleaning after you save."><Textarea className="input min-h-[200px]" value={summary} onChange={(e: any) => setSummary(e.target.value)} /></Field>
      </Drawer>
    </>
  );
}
