import React, { useEffect, useMemo, useState } from 'react';
import { AlertTriangle, BadgeCheck, CalendarX2, HandHelping, PackagePlus, PackageSearch, Pill, Plus, ShieldAlert, Stethoscope } from 'lucide-react';
import { get, patch, post } from '../lib/api';
import { useLoad, useToast, fmtDate, fullName, words } from '../lib/hooks';
import { can } from '../lib/perms';
import { Badge, Button, Card, DataTable, Drawer, Empty, ErrorNote, Field, Input, Notice, PageHeader, PatientSelect, SearchBox, Select, Tabs, Textarea, statusTone } from '../lib/ui';

const expiryTone: Record<string, any> = { expired: 'alert', expiring_soon: 'warn', ok: 'ok', unknown: 'neutral' };
const expiryLabel: Record<string, string> = { expired: 'Expired', expiring_soon: 'Expiring soon', ok: 'In date', unknown: 'No date' };
const blankStock = { name: '', strength: '', batch_number: '', quantity: 0, reorder_level: 10, expiry_date: '', location: 'Main Pharmacy' };

export default function Pharmacy({ user }: any) {
  const toast = useToast();
  const [tab, setTab] = useState(user.role === 'pharmacist' ? 'rx' : 'rx');
  const { data: rx, error, reload } = useLoad<any[]>('/prescriptions', { poll: 20000 });
  const { data: stock, reload: reloadS } = useLoad<any[]>(can(user.role, 'inventory:read') ? '/inventory' : null);
  const { data: alerts, reload: reloadA } = useLoad<any>(can(user.role, 'inventory:read') ? '/inventory/alerts' : null);
  const { data: patients } = useLoad<any[]>('/patients');
  const [dlg, setDlg] = useState(false);
  const [f, setF] = useState<any>({ patient_id: '', medication: '', strength: '', dose: '', route: 'oral', frequency: '', duration: '', quantity: 1, instructions: '' });
  const [stockDlg, setStockDlg] = useState(false); const [sf, setSf] = useState<any>(blankStock);
  const [pv, setPv] = useState<any>(null); const [pvNote, setPvNote] = useState('');
  const [dp, setDp] = useState<any>(null); const [ack, setAck] = useState(false);
  const [busy, setBusy] = useState(false);
  const pmap = useMemo(() => Object.fromEntries((patients || []).map((p) => [p.id, p])), [patients]);
  const canPrescribe = can(user.role, 'prescriptions:write');
  const canStock = can(user.role, 'inventory:write');
  const canDispense = can(user.role, 'prescriptions:dispense');
  const awaiting = (rx || []).filter((x) => ['reviewed', 'pharmacist_verified'].includes(x.status)).length;
  const refreshStock = () => { reloadS(); reloadA(); };

  async function save() {
    if (!f.patient_id || !f.medication.trim()) { toast('Choose a patient and enter the medication.', 'warn'); return; }
    try { const d = await post('/prescriptions', f); d.allergy_warnings?.length ? toast(`Allergy match: ${d.allergy_warnings.join(', ')}. A prescriber must review before this goes further.`, 'warn') : toast('Saved as a draft. Prescriber review is still required.'); setDlg(false); reload(); } catch (e: any) { toast(e.message, 'error'); }
  }
  async function act(fn: () => Promise<any>, ok: string, done?: () => void) { setBusy(true); try { await fn(); toast(ok); done?.(); reload(); refreshStock(); } catch (e: any) { toast(e.message, 'error'); } finally { setBusy(false); } }
  async function receive(x: any, n: number) { try { await patch(`/inventory/${x.id}`, { quantity: x.quantity + n }); toast(`${x.name}: +${n} received.`); refreshStock(); } catch (e: any) { toast(e.message, 'error'); } }
  async function addStock() {
    if (!sf.name.trim() || !sf.expiry_date) { toast('Enter a name and an expiry date.', 'warn'); return; }
    try { await post('/inventory', { ...sf, quantity: Number(sf.quantity), reorder_level: Number(sf.reorder_level) }); toast('Stock item added.'); setStockDlg(false); setSf(blankStock); refreshStock(); } catch (e: any) { toast(e.message, 'error'); }
  }
  const rowActions = (x: any) => (
    <div className="flex flex-wrap justify-end gap-1.5">
      {x.status === 'draft' && ['doctor', 'admin'].includes(user.role) && <Button size="sm" variant="secondary" onClick={() => act(() => post(`/prescriptions/${x.id}/review`, {}), 'Prescription reviewed.')}>Review</Button>}
      {x.status === 'reviewed' && canDispense && <Button size="sm" onClick={() => { setPv(x); setPvNote(''); }}><BadgeCheck size={13} />Pharmacist check</Button>}
      {x.status === 'pharmacist_verified' && canDispense && <Button size="sm" onClick={() => { setDp(x); setAck(false); }}><HandHelping size={13} />Dispense</Button>}
    </div>);

  return (
    <>
      <PageHeader title="Medication and pharmacy" sub="Prescriber review, pharmacist verification and dispensing, stock and expiry control. Nothing here prescribes or changes a dose."
        actions={<>{canStock && <Button variant="secondary" onClick={() => setStockDlg(true)}><PackagePlus size={15} />Add stock</Button>}{canPrescribe && <Button onClick={() => setDlg(true)}><Plus size={15} />New prescription draft</Button>}</>} />
      <div className="mb-5"><Tabs id="rx" value={tab} onChange={setTab} tabs={[['rx', 'Prescriptions', awaiting && canDispense ? awaiting : rx?.length], ['stock', 'Inventory', stock?.length], ['lookup', 'Medication lookup'], ['ddi', 'Interaction check']]} /></div>

      {tab === 'rx' && (
        <Card pad={false}>{error ? <div className="p-4"><ErrorNote retry={reload}>{error}</ErrorNote></div> :
          <DataTable rows={rx || []} empty={<Empty title="No prescriptions yet" />} columns={[
            { key: 'medication', label: 'Medication', render: (x) => <div><p className="font-semibold">{x.medication} {x.strength}</p><p className="text-xs text-sub">{[x.dose, x.route, x.frequency, x.duration, x.quantity ? `qty ${x.quantity}` : ''].filter(Boolean).join(' · ') || 'No dosing entered'}</p>
              {x.allergy_warnings?.length > 0 && <p className="mt-1 flex items-start gap-1 text-xs font-medium text-alert"><ShieldAlert size={12} className="mt-0.5 shrink-0" />Allergy: {x.allergy_warnings.join('; ')}</p>}
              {x.pharmacist_note && <p className="mt-1 text-xs text-sub">Pharmacist: {x.pharmacist_note}</p>}</div> },
            { key: 'patient_id', label: 'Patient', render: (x) => pmap[x.patient_id] ? <div><p>{fullName(pmap[x.patient_id])}</p><p className="num text-xs text-sub">{pmap[x.patient_id].mrn}</p></div> : x.patient_id },
            { key: 'prescribed_by', label: 'Prescribed by', render: (x) => <div><p>{x.prescribed_by}</p><p className="num text-xs text-faint">{fmtDate(x.created_at)}</p></div> },
            { key: 'status', label: 'Status', render: (x) => <div><Badge tone={x.status === 'pharmacist_query' ? 'warn' : statusTone(x.status)} dot>{words(x.status)}</Badge>{x.dispensed_at && <p className="mt-1 text-[11px] text-faint">by {x.dispensed_by}</p>}</div> },
            { key: 'a', label: '', render: rowActions }]} />}
        </Card>)}

      {tab === 'stock' && (
        <div className="space-y-4">
          {alerts?.expired?.length > 0 && <Notice tone="alert" icon={<CalendarX2 size={16} />} title={`${alerts.expired.length} expired batch${alerts.expired.length > 1 ? 'es' : ''} — remove from circulation`}>{alerts.expired.map((x: any) => `${x.name} ${x.strength || ''} (${x.batch_number || 'no batch'})`).join(', ')}</Notice>}
          {alerts?.expiring_soon?.length > 0 && <Notice tone="warn" icon={<AlertTriangle size={16} />} title={`${alerts.expiring_soon.length} batch${alerts.expiring_soon.length > 1 ? 'es' : ''} expiring within ${alerts.expiry_warning_days} days`}>{alerts.expiring_soon.map((x: any) => `${x.name} (${x.days_to_expiry} d)`).join(', ')}</Notice>}
          {alerts?.low_stock?.length > 0 && <Notice tone="warn" icon={<AlertTriangle size={16} />} title={`${alerts.low_stock.length} item${alerts.low_stock.length > 1 ? 's' : ''} at or below reorder level`}>{alerts.low_stock.map((x: any) => x.name).join(', ')}</Notice>}
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {(stock || []).map((x) => { const pct = Math.min(100, (x.quantity / Math.max(1, x.reorder_level * 4)) * 100); const es = x.expiry_status || 'unknown'; return (
              <div key={x.id} className="card card-lift p-5">
                <div className="flex items-start justify-between gap-3"><div className="flex items-center gap-3"><span className="grid h-10 w-10 place-items-center rounded-xl bg-brand/10 text-brand"><Pill size={18} /></span><div><h3 className="text-[15px] font-semibold">{x.name}</h3><p className="text-xs text-sub">{[x.strength, x.batch_number && `batch ${x.batch_number}`].filter(Boolean).join(' · ')}</p></div></div>{x.low_stock && <Badge tone="warn">Low</Badge>}</div>
                <div className="mt-4 flex items-end justify-between"><p className="num font-display text-3xl font-bold leading-none">{x.quantity}<span className="ml-1 text-sm font-medium text-sub">units</span></p><p className="text-xs text-sub">Reorder at <span className="num font-semibold">{x.reorder_level}</span></p></div>
                <div className="mt-2.5 h-2 rounded-full bg-sunken"><div className={`bar-in h-full rounded-full ${x.low_stock ? 'bg-warn' : 'bg-brand'}`} style={{ width: `${pct}%` }} /></div>
                <div className="mt-3 flex items-center justify-between text-xs"><span className="text-sub">Expires <span className="num">{fmtDate(x.expiry_date)}</span></span><Badge tone={expiryTone[es]}>{expiryLabel[es]}</Badge></div>
                {canStock && <div className="mt-4 flex gap-2"><Button size="sm" variant="secondary" onClick={() => receive(x, 10)}><PackagePlus size={13} />Receive 10</Button><Button size="sm" variant="ghost" onClick={() => receive(x, 50)}>+50</Button></div>}
              </div>); })}
          </div>
          {!stock?.length && <Card><Empty title="No stock items" hint={canStock ? 'Use Add stock to record the first batch.' : undefined} /></Card>}
        </div>)}

      {tab === 'lookup' && <Lookup />}
      {tab === 'ddi' && <Interactions />}

      <Drawer open={dlg} onClose={() => setDlg(false)} title="New prescription draft" sub="Draft only. A prescriber must review it." width={560} footer={<><Button variant="secondary" onClick={() => setDlg(false)}>Cancel</Button><Button onClick={save}><Stethoscope size={15} />Save draft</Button></>}>
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="sm:col-span-2"><PatientSelect patients={patients} value={f.patient_id} onChange={(v: string) => setF({ ...f, patient_id: v })} /></div>
          <Field label="Medication *"><Input value={f.medication} onChange={(e: any) => setF({ ...f, medication: e.target.value })} /></Field><Field label="Strength"><Input value={f.strength} onChange={(e: any) => setF({ ...f, strength: e.target.value })} /></Field>
          <Field label="Dose"><Input value={f.dose} onChange={(e: any) => setF({ ...f, dose: e.target.value })} /></Field><Field label="Route"><Select value={f.route} onChange={(e: any) => setF({ ...f, route: e.target.value })} options={['oral', 'topical', 'inhaled', 'intravenous', 'intramuscular', 'other']} /></Field>
          <Field label="Frequency"><Input value={f.frequency} onChange={(e: any) => setF({ ...f, frequency: e.target.value })} /></Field><Field label="Duration"><Input value={f.duration} onChange={(e: any) => setF({ ...f, duration: e.target.value })} /></Field>
          <Field label="Quantity to dispense"><Input type="number" min={1} value={f.quantity} onChange={(e: any) => setF({ ...f, quantity: Number(e.target.value) })} /></Field>
          <Field label="Instructions" className="sm:col-span-2"><Textarea value={f.instructions} onChange={(e: any) => setF({ ...f, instructions: e.target.value })} /></Field>
        </div>
        <div className="mt-4"><Notice tone="neutral">The allergy check compares the medication with recorded allergies, including a small built-in list of related drug names (for example penicillin-type antibiotics). It can only add a warning, never clear one, so also check against your approved reference.</Notice></div>
      </Drawer>

      <Drawer open={!!pv} onClose={() => setPv(null)} title="Pharmacist check" sub={pv ? `${pv.medication} ${pv.strength || ''} · ${pmap[pv.patient_id] ? fullName(pmap[pv.patient_id]) : ''}` : ''} width={480}
        footer={<><Button variant="secondary" loading={busy} onClick={() => { if (pvNote.trim().length < 3) { toast('Explain the query for the prescriber.', 'warn'); return; } act(() => post(`/prescriptions/${pv.id}/pharmacist-review`, { decision: 'query', note: pvNote }), 'Query sent back to the prescriber.', () => setPv(null)); }}>Raise a query</Button>
          <Button loading={busy} onClick={() => act(() => post(`/prescriptions/${pv.id}/pharmacist-review`, { decision: 'verify', note: pvNote }), 'Prescription verified.', () => setPv(null))}><BadgeCheck size={15} />Verify</Button></>}>
        {pv && <div className="space-y-4">
          <p className="text-[13px] text-sub">{[pv.dose, pv.route, pv.frequency, pv.duration, pv.quantity && `qty ${pv.quantity}`].filter(Boolean).join(' · ')}</p>
          {pv.allergy_warnings?.length > 0 && <Notice tone="alert" icon={<ShieldAlert size={16} />} title="Allergy warning recorded">{pv.allergy_warnings.join('; ')}</Notice>}
          <Field label="Note" hint="Required when raising a query."><Textarea value={pvNote} onChange={(e: any) => setPvNote(e.target.value)} /></Field>
          <Notice tone="neutral">Verify only after you have checked the dose, interactions and allergies against your approved references.</Notice></div>}
      </Drawer>

      <Drawer open={!!dp} onClose={() => setDp(null)} title="Dispense" sub={dp ? `${dp.medication} ${dp.strength || ''} · qty ${dp.quantity || '—'}` : ''} width={480}
        footer={<><Button variant="secondary" onClick={() => setDp(null)}>Cancel</Button><Button loading={busy} onClick={() => act(() => post(`/prescriptions/${dp.id}/dispense`, { acknowledge_allergy_warnings: ack }), 'Dispensed. Stock updated.', () => setDp(null))}><HandHelping size={15} />Confirm dispense</Button></>}>
        {dp && <div className="space-y-4">
          <Notice tone="neutral">The oldest in-date batch with enough stock is used automatically. Expired batches are never used.</Notice>
          {dp.allergy_warnings?.length > 0 && <><Notice tone="alert" icon={<ShieldAlert size={16} />} title="Allergy warning recorded">{dp.allergy_warnings.join('; ')}</Notice>
            <label className="flex cursor-pointer items-start gap-3 rounded-lg border border-alert/40 p-3 text-[13px]"><input type="checkbox" className="mt-0.5 h-4 w-4 accent-[rgb(var(--alert))]" checked={ack} onChange={(e) => setAck(e.target.checked)} />I have reviewed the allergy warning with the prescriber or patient.</label></>}</div>}
      </Drawer>

      <Drawer open={stockDlg} onClose={() => setStockDlg(false)} title="Add stock item" sub="Record a new batch received." width={480} footer={<><Button variant="secondary" onClick={() => setStockDlg(false)}>Cancel</Button><Button onClick={addStock}><PackagePlus size={15} />Add</Button></>}>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Medication *"><Input value={sf.name} onChange={(e: any) => setSf({ ...sf, name: e.target.value })} /></Field><Field label="Strength"><Input value={sf.strength} onChange={(e: any) => setSf({ ...sf, strength: e.target.value })} /></Field>
          <Field label="Batch number"><Input value={sf.batch_number} onChange={(e: any) => setSf({ ...sf, batch_number: e.target.value })} /></Field><Field label="Expiry date *"><Input type="date" value={sf.expiry_date} onChange={(e: any) => setSf({ ...sf, expiry_date: e.target.value })} /></Field>
          <Field label="Quantity"><Input type="number" min={0} value={sf.quantity} onChange={(e: any) => setSf({ ...sf, quantity: e.target.value })} /></Field><Field label="Reorder level"><Input type="number" min={0} value={sf.reorder_level} onChange={(e: any) => setSf({ ...sf, reorder_level: e.target.value })} /></Field>
          <Field label="Location" className="sm:col-span-2"><Input value={sf.location} onChange={(e: any) => setSf({ ...sf, location: e.target.value })} /></Field>
        </div>
      </Drawer>
    </>
  );
}

function Lookup() {
  const [q, setQ] = useState(''); const [res, setRes] = useState<any>(null); const [err, setErr] = useState('');
  useEffect(() => {
    if (q.trim().length < 2) { setRes(null); setErr(''); return; }
    const t = setTimeout(async () => { try { setRes(await get(`/medications/lookup?q=${encodeURIComponent(q.trim())}`)); setErr(''); } catch (e: any) { setErr(e.message); } }, 250);
    return () => clearTimeout(t);
  }, [q]);
  return (
    <div className="space-y-4">
      <div className="card flex items-center gap-3 p-3"><PackageSearch size={18} className="ml-2 text-brand" /><SearchBox value={q} onChange={setQ} placeholder="Search medication name, e.g. paracetamol" className="flex-1" /></div>
      {err && <ErrorNote>{err}</ErrorNote>}
      {!res && !err && <Card><Empty title="Search the hospital stock" hint="Type at least two letters to see availability, batches and expiry." /></Card>}
      {res && !res.results.length && <Card><Empty title={`Nothing in stock matches “${res.query}”`} /></Card>}
      <div className="grid gap-4 lg:grid-cols-2">
        {res?.results.map((g: any) => (
          <div key={g.name + g.strength} className="card card-lift p-5">
            <div className="flex items-start justify-between gap-3"><div><h3 className="text-[16px] font-semibold">{g.name}</h3><p className="text-xs text-sub">{g.strength || 'strength not recorded'}</p></div>
              <div className="text-right"><p className="num font-display text-3xl font-bold leading-none">{g.dispensable_quantity}</p><p className="text-[11px] text-sub">dispensable</p></div></div>
            {g.low_stock && <div className="mt-2"><Badge tone="warn">Low stock</Badge></div>}
            <ul className="mt-3 divide-y divide-line/60 text-[13px]">{g.batches.map((b: any) => <li key={b.id} className="flex items-center justify-between py-2"><span className="text-sub">{b.batch_number || 'no batch'} · <span className="num">{b.quantity}</span> units · {b.location}</span><Badge tone={expiryTone[b.expiry_status]}>{b.expiry_status === 'ok' ? fmtDate(b.expiry_date) : expiryLabel[b.expiry_status]}</Badge></li>)}</ul>
          </div>))}
      </div>
      {res && <p className="text-xs text-faint">{res.notice}</p>}
    </div>
  );
}

export function Interactions() {
  const toast = useToast();
  const [meds, setMeds] = useState('');
  const [res, setRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const list = meds.split(',').map((x) => x.trim()).filter(Boolean);
  async function run() { setBusy(true); setRes(null); try { setRes(await post('/integrations/drug-interactions/check', { medications: list })); } catch (e: any) { toast(e.message, 'error'); } finally { setBusy(false); } }
  return (
    <Card title="Interaction check" sub="Sends names to your hospital's configured interaction database.">
      <div className="max-w-2xl space-y-4">
        <Field label="Medication names, comma separated" hint="At least two."><Textarea value={meds} onChange={(e: any) => setMeds(e.target.value)} placeholder="e.g. warfarin, aspirin" /></Field>
        <Button onClick={run} loading={busy} disabled={list.length < 2}>Check interactions</Button>
        {res && <Notice tone={res.status === 'not_configured' ? 'warn' : 'brand'} title={words(res.status)}>{res.message}{res.source && <p className="mt-1 text-xs">Source: {res.source}</p>}{res.interactions?.length > 0 && <pre className="mt-2 max-h-60 overflow-auto rounded-lg bg-sunken p-3 text-xs">{JSON.stringify(res.interactions, null, 2)}</pre>}</Notice>}
        <p className="text-xs text-faint">No result is never proof of safety. A pharmacist or clinician must review every finding.</p>
      </div>
    </Card>
  );
}
