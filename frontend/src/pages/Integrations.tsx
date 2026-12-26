import React, { useState } from 'react';
import { CheckCircle2, CircleDashed, Database, KeyRound, MessageSquare, Radio, ScanLine, ShieldCheck, FlaskConical, Pill, Plus } from 'lucide-react';
import { get, post } from '../lib/api';
import { useLoad, useToast, fmtDT } from '../lib/hooks';
import { Badge, Button, Card, DataTable, Drawer, Empty, ErrorNote, Field, Input, Notice, PageHeader, PatientSelect, Select, Tabs } from '../lib/ui';
import { Interactions } from './Pharmacy';

const templates: [string, string][] = [['Reminder: You have an appointment with our hospital. Please contact the hospital if you need to reschedule.', 'Appointment reminder'], ['Please contact the hospital reception at your convenience.', 'Contact reception'], ['Reminder: Please contact the hospital to arrange your follow-up appointment.', 'Follow-up reminder']];

export default function Integrations({ user }: any) {
  const toast = useToast();
  const [tab, setTab] = useState('status');
  const { data: st, error, reload } = useLoad<any>('/integrations/status');
  const { data: pending, reload: rP } = useLoad<any[]>('/integrations/lab-reference-ranges/pending');
  const { data: approved, reload: rA } = useLoad<any[]>('/integrations/lab-reference-ranges');
  const { data: deliveries, reload: rD } = useLoad<any[]>('/integrations/notifications/deliveries');
  const { data: devices, reload: rDev } = useLoad<any[]>('/integrations/device-ingest/events');
  const { data: patients } = useLoad<any[]>('/patients');
  const [dlg, setDlg] = useState(false);
  const [rg, setRg] = useState<any>({ analyte: '', specimen: 'serum', unit: '', sex: 'any', age_min_years: '', age_max_years: '', lower_bound: '', upper_bound: '', source: '' });
  const [msg, setMsg] = useState({ patient_id: '', channel: 'sms', message: templates[0][0], consent: false });
  const [pacs, setPacs] = useState({ pid: '', res: null as any });
  const isAdmin = user.role === 'admin';

  const items: [string, boolean | undefined, any, string][] = [
    ['SMS provider', st?.notifications?.configured, MessageSquare, 'Twilio SMS'], ['WhatsApp provider', st?.notifications?.whatsapp_configured, MessageSquare, 'Twilio WhatsApp templates'],
    ['Drug interaction database', st?.drug_interactions?.configured, Pill, st?.drug_interactions?.provider_name || 'Not set'], ['Bedside device feed', st?.bedside_monitoring?.ingest_configured, Radio, 'Signed HTTPS observations'],
    ['PACS (DICOMweb)', st?.pacs?.configured, ScanLine, 'QIDO-RS study lookup'], ['Auth secret strength', st?.security?.secret_strength_ok, KeyRound, `Environment: ${st?.security?.environment || '—'}`], ['Upload encryption key', st?.security?.upload_encryption_configured, ShieldCheck, 'Encrypts documents at rest'],
    ['Approved lab ranges', (approved || []).length > 0, FlaskConical, `${(approved || []).length} approved`],
  ];
  async function createRange() {
    const n = (v: string) => (v === '' ? null : Number(v));
    try { const d = await post('/integrations/lab-reference-ranges', { ...rg, age_min_years: n(rg.age_min_years), age_max_years: n(rg.age_max_years), lower_bound: n(rg.lower_bound), upper_bound: n(rg.upper_bound) }); toast(d.message); setDlg(false); rP(); } catch (e: any) { toast(e.message, 'error'); }
  }
  async function approve(id: string) { try { await post(`/integrations/lab-reference-ranges/${id}/approve`); toast('Range approved. It will now be used to flag results.'); rP(); rA(); reload(); } catch (e: any) { toast(e.message, 'error'); } }
  async function send() { try { const d = await post('/integrations/notifications/send', { patient_id: msg.patient_id, channel: msg.channel, message: msg.message, consent_confirmed: msg.consent }); toast(`Provider accepted the message (${d.status}).`); rD(); } catch (e: any) { toast(e.message, 'error'); } }
  async function queryPacs() { try { setPacs({ ...pacs, res: await get(`/integrations/pacs/studies?patient_id=${encodeURIComponent(pacs.pid)}`) }); } catch (e: any) { toast(e.message, 'error'); } }

  return (
    <>
      <PageHeader title="Integrations and safety" sub="Connection status and the safety rules around outside systems. A green status means configured, not clinically validated." />
      <div className="mb-5 overflow-x-auto"><Tabs id="int" value={tab} onChange={setTab} tabs={[['status', 'Status'], ['ranges', 'Lab ranges', pending?.length], ['msg', 'Messaging'], ['dev', 'Devices and PACS'], ['ddi', 'Interactions']]} /></div>
      {tab === 'status' && (
        <>
          {error && <ErrorNote retry={reload}>{error}</ErrorNote>}
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {items.map(([l, ok, I, sub]) => <div key={l} className="card p-5"><div className="flex items-start justify-between"><span className={`grid h-10 w-10 place-items-center rounded-xl ${ok ? 'bg-ok/12 text-ok' : 'bg-sunken text-faint'}`}><I size={18} /></span>{ok ? <CheckCircle2 size={18} className="text-ok" /> : <CircleDashed size={18} className="text-faint" />}</div><p className="mt-3 text-[14px] font-semibold">{l}</p><p className="text-xs text-sub">{sub}</p><div className="mt-3"><Badge tone={ok ? 'ok' : 'neutral'} dot>{ok ? 'Configured' : 'Not configured'}</Badge></div></div>)}
          </div>
          <div className="mt-5 grid gap-4 md:grid-cols-2"><Notice tone="warn" title="Missing credentials are never simulated">Set secrets in the backend environment and restart. Until then, messages, interaction checks and PACS lookups return an explicit “not configured” result.</Notice>
            <Notice tone="alert" title="Clinical validation is still required">Approved drug sources, reference ranges, monitor calibration, LIS and PACS acceptance tests, privacy review and clinician sign-off must happen before clinical use.</Notice></div>
        </>)}
      {tab === 'ranges' && (
        <div className="grid gap-5 xl:grid-cols-2">
          <Card title="Waiting for doctor approval" sub="A range is used for flagging only after a doctor approves it." action={isAdmin ? <Button size="sm" onClick={() => setDlg(true)}><Plus size={14} />Propose range</Button> : undefined} pad={false}>
            {!pending?.length ? <Empty title="Nothing pending" /> : <ul className="divide-y divide-line/70">{pending.map((r) => <li key={r.id} className="p-5"><div className="flex items-center justify-between"><b className="text-[14px]">{r.analyte} · {r.unit}</b><Badge tone="warn" dot>Pending</Badge></div><p className="num mt-1 text-[13px] text-sub">{r.lower_bound ?? '—'} to {r.upper_bound ?? '—'} · {r.sex} · {r.age_min_years ?? 0}–{r.age_max_years ?? '∞'} y</p><p className="mt-1 text-xs text-sub">Source: {r.source}</p>{user.role === 'doctor' && <Button size="sm" className="mt-3" onClick={() => approve(r.id)}>Approve range</Button>}</li>)}</ul>}
          </Card>
          <Card title="Approved ranges" pad={false}><DataTable rows={approved || []} empty={<Empty title="No approved ranges" hint="Results stay unflagged until a matching range is approved." />} columns={[{ key: 'analyte', label: 'Analyte' }, { key: 'unit', label: 'Unit' }, { key: 'sex', label: 'Sex' }, { key: 'lower_bound', label: 'Low' }, { key: 'upper_bound', label: 'High' }, { key: 'approved_by', label: 'Approved by' }]} /></Card>
        </div>)}
      {tab === 'msg' && (
        <div className="grid gap-5 xl:grid-cols-2">
          {isAdmin ? <Card title="Send SMS or WhatsApp" sub="Approved generic templates only. Requires the patient's recorded consent."><div className="space-y-4">
            <PatientSelect patients={patients} value={msg.patient_id} onChange={(v: string) => setMsg({ ...msg, patient_id: v })} /><Field label="Channel"><Select value={msg.channel} onChange={(e: any) => setMsg({ ...msg, channel: e.target.value })} options={[['sms', 'SMS'], ['whatsapp', 'WhatsApp']]} /></Field>
            <Field label="Template"><Select value={msg.message} onChange={(e: any) => setMsg({ ...msg, message: e.target.value })} options={templates} /></Field>
            <label className="flex cursor-pointer items-center gap-3 rounded-lg border border-line p-3 text-[13px]"><input type="checkbox" className="h-4 w-4 accent-[rgb(var(--brand))]" checked={msg.consent} onChange={(e) => setMsg({ ...msg, consent: e.target.checked })} />I verified consent in the patient's record</label>
            <Button onClick={send} disabled={!msg.consent || !msg.patient_id}>Send message</Button></div></Card> : <Card><Empty title="Administrators send messages" /></Card>}
          <Card title="Delivery history" sub="Masked recipients. Message text is not stored." pad={false}><DataTable rows={deliveries || []} empty={<Empty title="No messages sent" />} columns={[{ key: 'created_at', label: 'Time', render: (r) => <span className="num">{fmtDT(r.created_at)}</span> }, { key: 'channel', label: 'Channel' }, { key: 'recipient_masked', label: 'To', render: (r) => <span className="num">{r.recipient_masked}</span> }, { key: 'status', label: 'Status', render: (r) => <Badge>{r.status}</Badge> }]} /></Card>
        </div>)}
      {tab === 'dev' && (
        <div className="grid gap-5 xl:grid-cols-2">
          <Card title="Device observations" sub="Signed, allow-listed, replay-protected feed events." action={<Button size="sm" variant="secondary" onClick={rDev}>Refresh</Button>} pad={false}><DataTable rows={devices || []} empty={<Empty title="No device events" hint="Events appear once a configured device sends signed readings." />} columns={[{ key: 'received_at', label: 'Received', render: (r) => <span className="num">{fmtDT(r.received_at)}</span> }, { key: 'source_id', label: 'Device' }, { key: 'status', label: 'Status', render: (r) => <Badge tone={r.status.includes('alert') ? 'alert' : 'ok'}>{r.status.replaceAll('_', ' ')}</Badge> }]} /></Card>
          <Card title="PACS study lookup" sub="Study metadata for one patient. No image viewer is included."><div className="space-y-4"><PatientSelect patients={patients} value={pacs.pid} onChange={(v: string) => setPacs({ pid: v, res: null })} /><Button onClick={queryPacs} disabled={!pacs.pid}>Query PACS</Button>
            {pacs.res && <><p className="text-[13px]">MRN <b className="num">{pacs.res.patient_mrn}</b> · {pacs.res.studies?.length || 0} studies</p><pre className="max-h-64 overflow-auto rounded-lg bg-sunken p-3 text-xs">{JSON.stringify(pacs.res.studies, null, 2)}</pre></>}</div></Card>
        </div>)}
      {tab === 'ddi' && <Interactions />}
      <Drawer open={dlg} onClose={() => setDlg(false)} title="Propose reference range" sub="Saved as pending until a doctor approves it." width={520} footer={<><Button variant="secondary" onClick={() => setDlg(false)}>Cancel</Button><Button onClick={createRange}>Save pending range</Button></>}>
        <div className="grid grid-cols-2 gap-4">
          <Field label="Analyte *" hint="Must equal the lab order's test name."><Input value={rg.analyte} onChange={(e: any) => setRg({ ...rg, analyte: e.target.value })} /></Field><Field label="Unit *"><Input value={rg.unit} onChange={(e: any) => setRg({ ...rg, unit: e.target.value })} /></Field>
          <Field label="Specimen"><Input value={rg.specimen} onChange={(e: any) => setRg({ ...rg, specimen: e.target.value })} /></Field><Field label="Applies to"><Select value={rg.sex} onChange={(e: any) => setRg({ ...rg, sex: e.target.value })} options={['any', 'female', 'male', 'other']} /></Field>
          <Field label="Age from (years)"><Input type="number" value={rg.age_min_years} onChange={(e: any) => setRg({ ...rg, age_min_years: e.target.value })} /></Field><Field label="Age to (years)"><Input type="number" value={rg.age_max_years} onChange={(e: any) => setRg({ ...rg, age_max_years: e.target.value })} /></Field>
          <Field label="Lower bound"><Input type="number" step="any" value={rg.lower_bound} onChange={(e: any) => setRg({ ...rg, lower_bound: e.target.value })} /></Field><Field label="Upper bound"><Input type="number" step="any" value={rg.upper_bound} onChange={(e: any) => setRg({ ...rg, upper_bound: e.target.value })} /></Field>
          <Field label="Hospital policy citation *" className="col-span-2"><Input value={rg.source} onChange={(e: any) => setRg({ ...rg, source: e.target.value })} placeholder="e.g. Lab SOP 12, rev 3" /></Field>
        </div>
      </Drawer>
    </>
  );
}
