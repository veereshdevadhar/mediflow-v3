import React, { useEffect, useMemo, useState } from 'react';
import { Copy, Download, FileUp, Route, UserPlus, Phone, Droplets, AlertTriangle, ShieldCheck } from 'lucide-react';
import { get, post, upload, downloadAttachment } from '../lib/api';
import { useLoad, useToast, fullName, ageFrom, fmtDate, words } from '../lib/hooks';
import { can } from '../lib/perms';
import { Avatar, Badge, Button, Card, ChipInput, DataTable, Drawer, Empty, ErrorNote, Field, Input, Notice, PageHeader, Select, SearchBox, SkeletonRows, Tabs, statusTone } from '../lib/ui';

const blank = () => ({
  first_name: '', last_name: '', dob: '', sex: '', blood_group: '', phone: '', email: '', address: '',
  guardian: '', nationality: 'Indian', state: '', city: '', area: '', pin: '',
  allergies: [] as string[], chronic_conditions: [] as string[], medical_history: [] as string[], medication_history: [] as string[], diagnoses: [] as string[], procedures: [] as string[],
  ec_name: '', ec_rel: '', ec_phone: '',
  consents: { treatment: false, data_processing: false, sms_notifications: false, whatsapp_notifications: false } as Record<string, boolean>,
});

export default function Patients({ user, routeId, go }: any) {
  const toast = useToast();
  const { data: rows, loading, error, reload } = useLoad<any[]>('/patients');
  const [q, setQ] = useState('');
  const [reg, setReg] = useState(false);
  const [detailId, setDetailId] = useState('');
  const canWrite = can(user.role, 'patients:write');
  useEffect(() => { if (routeId === 'new' && canWrite) { setReg(true); setDetailId(''); } else if (routeId && routeId !== 'new') { setDetailId(routeId); } }, [routeId]);
  const filtered = useMemo(() => (rows || []).filter((p) => `${p.mrn} ${fullName(p)} ${p.phone || ''}`.toLowerCase().includes(q.toLowerCase())), [rows, q]);
  const open = (id: string) => { setDetailId(id); go('patients', id); };
  const close = () => { setDetailId(''); setReg(false); go('patients'); };

  return (
    <>
      <PageHeader title="Patient registry" sub="One master record per patient. Every module links back to the MRN shown here."
        actions={canWrite ? <Button onClick={() => setReg(true)}><UserPlus size={15} />Register patient</Button> : undefined} />
      <Card pad={false}>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line p-4">
          <SearchBox value={q} onChange={setQ} placeholder="Search name, MRN or phone" className="w-full sm:w-80" />
          <span className="num text-xs text-sub">{filtered.length} of {rows?.length ?? 0} patients</span>
        </div>
        {error ? <div className="p-4"><ErrorNote retry={reload}>{error}</ErrorNote></div> : loading && !rows ? <SkeletonRows n={6} /> :
          <DataTable rows={filtered} onRow={(r) => open(r.id)} empty={<Empty title={q ? 'No patient matches that search' : 'No patients registered yet'} hint={q ? 'Check the spelling or search by MRN.' : 'Register the first patient to create their MRN.'} />}
            columns={[
              { key: 'patient', label: 'Patient', render: (p) => <div className="flex items-center gap-3"><Avatar name={fullName(p)} size={34} /><div><p className="font-semibold">{fullName(p)}</p><p className="text-xs text-sub">{p.sex || '—'}{ageFrom(p.dob) != null ? ` · ${ageFrom(p.dob)} y` : ''}</p></div></div> },
              { key: 'mrn', label: 'MRN', render: (p) => <span className="num rounded-md bg-brand/10 px-2 py-1 text-xs font-semibold text-brand">{p.mrn}</span> },
              { key: 'phone', label: 'Phone', render: (p) => <span className="num">{p.phone || '—'}</span> },
              { key: 'blood_group', label: 'Blood', render: (p) => p.blood_group ? <Badge tone="alert">{p.blood_group}</Badge> : <span className="text-faint">—</span> },
              { key: 'allergies', label: 'Allergies', render: (p) => p.allergies?.length ? <Badge tone="warn"><AlertTriangle size={11} />{p.allergies.length}</Badge> : <span className="text-faint">None recorded</span> },
              { key: 'updated_at', label: 'Updated', render: (p) => <span className="num text-sub">{fmtDate(p.updated_at)}</span> },
            ]} />}
      </Card>
      <RegisterDrawer open={reg} onClose={close} onDone={(p: any) => { reload(); toast(`Patient registered. MRN ${p.mrn}`); open(p.id); setReg(false); }} onOpen={(id: string) => { setReg(false); open(id); }} />
      <DetailDrawer id={detailId} onClose={close} user={user} go={go} onChanged={reload} />
    </>
  );
}

function RegisterDrawer({ open, onClose, onDone, onOpen }: any) {
  const toast = useToast();
  const [f, setF] = useState(blank());
  const [dups, setDups] = useState<any[]>([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => { if (open) { setF(blank()); setDups([]); } }, [open]);
  const set = (k: string, v: any) => setF((x: any) => ({ ...x, [k]: v }));
  async function submit() {
    if (!f.first_name.trim()) { toast('First name is required.', 'warn'); return; }
    setBusy(true);
    try {
      const body = {
        first_name: f.first_name.trim(), last_name: f.last_name.trim(), dob: f.dob || null, sex: f.sex || null, blood_group: f.blood_group || null, phone: f.phone || null, email: f.email || null, address: f.address || null,
        emergency_contact: { name: f.ec_name, relationship: f.ec_rel, phone: f.ec_phone },
        demographics: { guardian: f.guardian, nationality: f.nationality, state: f.state, city: f.city, area: f.area, pin: f.pin },
        allergies: f.allergies, chronic_conditions: f.chronic_conditions, medical_history: f.medical_history, medication_history: f.medication_history, diagnoses: f.diagnoses, procedures: f.procedures,
        consents: f.consents, privacy_preferences: { share_with_care_team: true },
      };
      const d = await post('/patients', body);
      if (d.requires_confirmation) { setDups(d.duplicate_candidates); return; }
      onDone(d);
    } catch (e: any) { toast(e.message, 'error'); } finally { setBusy(false); }
  }
  const age = ageFrom(f.dob);
  const sec = (t: string) => <h4 className="mb-3 mt-7 border-b border-line pb-2 text-[13px] font-semibold text-brand first:mt-0">{t}</h4>;
  return (
    <Drawer open={open} onClose={onClose} title="Register patient" sub="A unique MRN is created when you save." width={720}
      footer={<><Button variant="secondary" onClick={onClose}>Cancel</Button><Button onClick={submit} loading={busy} disabled={dups.length > 0}>Create MRN and profile</Button></>}>
      {dups.length > 0 && (
        <div className="mb-5"><Notice tone="warn" icon={<AlertTriangle size={16} />} title="This patient may already be registered">
          <ul className="mt-2 space-y-2">{dups.map((d) => <li key={d.id} className="flex items-center justify-between gap-3 rounded-lg bg-surface p-2.5"><span className="text-[13px] text-text"><b>{d.name}</b> · <span className="num">{d.mrn}</span> · {d.dob || 'no DOB'} · {d.phone || 'no phone'}</span><Button size="sm" variant="secondary" onClick={() => onOpen(d.id)}>Open record</Button></li>)}</ul>
          <p className="mt-2 text-xs">Review the existing record first. Creating a second record for the same person is not allowed here.</p></Notice></div>
      )}
      {sec('Patient details')}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="First name *"><Input value={f.first_name} onChange={(e: any) => set('first_name', e.target.value)} autoFocus /></Field>
        <Field label="Last name"><Input value={f.last_name} onChange={(e: any) => set('last_name', e.target.value)} /></Field>
        <Field label="Date of birth"><Input type="date" value={f.dob} max={new Date().toISOString().slice(0, 10)} onChange={(e: any) => set('dob', e.target.value)} /></Field>
        <Field label="Age"><Input value={age != null ? `${age} years` : ''} disabled placeholder="Calculated from date of birth" /></Field>
        <Field label="Sex"><Select value={f.sex} onChange={(e: any) => set('sex', e.target.value)} options={['', 'Female', 'Male', 'Other', 'Prefer not to say']} /></Field>
        <Field label="Blood group"><Select value={f.blood_group} onChange={(e: any) => set('blood_group', e.target.value)} options={['', 'A+', 'A-', 'B+', 'B-', 'AB+', 'AB-', 'O+', 'O-', 'Unknown']} /></Field>
        <Field label="Father or spouse name" className="sm:col-span-2"><Input value={f.guardian} onChange={(e: any) => set('guardian', e.target.value)} /></Field>
      </div>
      {sec('Contact and emergency contact')}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Mobile number" hint="Use +91… format if SMS or WhatsApp reminders are needed."><Input value={f.phone} onChange={(e: any) => set('phone', e.target.value)} placeholder="+919800000000" /></Field>
        <Field label="Email"><Input type="email" value={f.email} onChange={(e: any) => set('email', e.target.value)} /></Field>
        <Field label="Emergency contact name"><Input value={f.ec_name} onChange={(e: any) => set('ec_name', e.target.value)} /></Field>
        <Field label="Relationship"><Input value={f.ec_rel} onChange={(e: any) => set('ec_rel', e.target.value)} /></Field>
        <Field label="Emergency contact phone" className="sm:col-span-2"><Input value={f.ec_phone} onChange={(e: any) => set('ec_phone', e.target.value)} /></Field>
      </div>
      {sec('Address')}
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Address" className="sm:col-span-2"><Input value={f.address} onChange={(e: any) => set('address', e.target.value)} /></Field>
        <Field label="Area"><Input value={f.area} onChange={(e: any) => set('area', e.target.value)} /></Field>
        <Field label="City"><Input value={f.city} onChange={(e: any) => set('city', e.target.value)} /></Field>
        <Field label="State"><Input value={f.state} onChange={(e: any) => set('state', e.target.value)} /></Field>
        <Field label="PIN code"><Input value={f.pin} onChange={(e: any) => set('pin', e.target.value)} /></Field>
        <Field label="Nationality"><Input value={f.nationality} onChange={(e: any) => set('nationality', e.target.value)} /></Field>
      </div>
      {sec('Clinical background')}
      <p className="-mt-1 mb-3 text-xs text-sub">Type an entry and press Enter. Allergies are checked when a prescription is drafted.</p>
      <div className="grid gap-4">
        {([['allergies', 'Allergies'], ['chronic_conditions', 'Chronic conditions'], ['medical_history', 'Medical history'], ['medication_history', 'Current and past medication'], ['diagnoses', 'Existing diagnoses'], ['procedures', 'Previous procedures']] as const).map(([k, l]) => (
          <Field key={k} label={l}><ChipInput value={(f as any)[k]} onChange={(v) => set(k, v)} placeholder="Add and press Enter" /></Field>))}
      </div>
      {sec('Consent')}
      <div className="grid gap-2.5 sm:grid-cols-2">
        {([['treatment', 'Treatment consent recorded'], ['data_processing', 'Data processing consent recorded'], ['sms_notifications', 'Agrees to SMS reminders'], ['whatsapp_notifications', 'Agrees to WhatsApp reminders']] as const).map(([k, l]) => (
          <label key={k} className="flex cursor-pointer items-center gap-3 rounded-lg border border-line p-3 text-[13px] has-[:checked]:border-brand/50 has-[:checked]:bg-brand/8">
            <input type="checkbox" className="h-4 w-4 accent-[rgb(var(--brand))]" checked={f.consents[k]} onChange={(e) => set('consents', { ...f.consents, [k]: e.target.checked })} />{l}</label>))}
      </div>
    </Drawer>
  );
}

function DetailDrawer({ id, onClose, user, go, onChanged }: any) {
  const toast = useToast();
  const { data, loading, error, reload } = useLoad<any>(id ? `/patients/${id}` : null);
  const { data: docs, reload: reloadDocs } = useLoad<any[]>(id ? `/patients/${id}/attachments` : null);
  const [tab, setTab] = useState('overview');
  const [cat, setCat] = useState('clinical_document');
  const [visit, setVisit] = useState({ department: '', clinician: '', visit_type: 'OPD', reason: '', summary: '' });
  useEffect(() => { setTab('overview'); }, [id]);
  const p = data?.patient;
  async function addVisit() {
    if (!visit.department) { toast('Enter the department for this visit.', 'warn'); return; }
    try { await post(`/patients/${id}/visits`, visit); toast('Visit added'); setVisit({ department: '', clinician: '', visit_type: 'OPD', reason: '', summary: '' }); reload(); onChanged?.(); } catch (e: any) { toast(e.message, 'error'); }
  }
  async function onFile(e: any) {
    const file = e.target.files?.[0]; if (!file) return;
    try { const fd = new FormData(); fd.append('file', file); await upload(`/attachments?patient_id=${id}&category=${encodeURIComponent(cat)}`, fd); toast('Document uploaded'); reloadDocs(); } catch (er: any) { toast(er.message, 'error'); }
    e.target.value = '';
  }
  const chips = (arr: string[], tone: any = 'neutral') => arr?.length ? <div className="flex flex-wrap gap-1.5">{arr.map((x) => <Badge key={x} tone={tone}>{x}</Badge>)}</div> : <span className="text-[13px] text-faint">None recorded</span>;
  const row = (label: string, v: React.ReactNode) => <div className="grid gap-1 border-b border-line/60 py-3 last:border-0 sm:grid-cols-[160px_1fr]"><dt className="text-xs font-semibold text-sub">{label}</dt><dd className="text-[13px]">{v}</dd></div>;
  return (
    <Drawer open={!!id} onClose={onClose} width={760} title={p ? fullName(p) : 'Patient record'} sub={p ? `${p.mrn} · created ${fmtDate(p.created_at)}` : ''}
      footer={p ? <Button variant="secondary" onClick={() => go('journey', id)}><Route size={15} />Open patient journey</Button> : undefined}>
      {error ? <ErrorNote retry={reload}>{error}</ErrorNote> : loading || !p ? <SkeletonRows n={5} /> : (
        <>
          <div className="mb-5 flex flex-wrap items-center gap-4 rounded-2xl bg-sunken p-4">
            <Avatar name={fullName(p)} size={56} />
            <div className="min-w-0 flex-1">
              <button className="num inline-flex items-center gap-2 rounded-md bg-brand/10 px-2.5 py-1 text-[13px] font-bold text-brand" onClick={() => { navigator.clipboard?.writeText(p.mrn); toast('MRN copied'); }} title="Copy MRN">{p.mrn}<Copy size={12} /></button>
              <p className="mt-1.5 text-[13px] text-sub">{p.sex || 'Sex not recorded'}{ageFrom(p.dob) != null ? ` · ${ageFrom(p.dob)} years` : ''}{p.dob ? ` · born ${p.dob}` : ''}</p>
            </div>
            <div className="flex gap-2 text-xs">{p.blood_group && <Badge tone="alert"><Droplets size={11} />{p.blood_group}</Badge>}{p.phone && <Badge tone="neutral"><Phone size={11} />{p.phone}</Badge>}</div>
          </div>
          {p.allergies?.length > 0 && <div className="mb-5"><Notice tone="warn" icon={<AlertTriangle size={16} />} title="Allergies on record">{p.allergies.join(', ')}</Notice></div>}
          <Tabs id="pt" value={tab} onChange={setTab} tabs={[['overview', 'Overview'], ['visits', 'Visits', data.visits?.length], ['docs', 'Documents', docs?.length]]} />
          <div className="mt-5">
            {tab === 'overview' && <dl>
              {row('Allergies', chips(p.allergies, 'warn'))}{row('Chronic conditions', chips(p.chronic_conditions))}{row('Medical history', chips(p.medical_history))}{row('Medication', chips(p.medication_history))}
              {row('Diagnoses', chips(p.diagnoses))}{row('Procedures', chips(p.procedures))}
              {row('Emergency contact', p.emergency_contact?.name ? `${p.emergency_contact.name}${p.emergency_contact.relationship ? ` (${p.emergency_contact.relationship})` : ''} · ${p.emergency_contact.phone || 'no phone'}` : <span className="text-faint">Not recorded</span>)}
              {row('Address', [p.address, p.demographics?.area, p.demographics?.city, p.demographics?.state, p.demographics?.pin].filter(Boolean).join(', ') || <span className="text-faint">Not recorded</span>)}
              {row('Consents', <div className="flex flex-wrap gap-1.5">{Object.entries(p.consents || {}).map(([k, v]) => <Badge key={k} tone={v ? 'ok' : 'neutral'}>{words(k)}: {v ? 'yes' : 'no'}</Badge>)}{!Object.keys(p.consents || {}).length && <span className="text-faint">Not recorded</span>}</div>)}
            </dl>}
            {tab === 'visits' && <>
              <DataTable rows={data.visits} empty={<Empty title="No visits yet" />} columns={[{ key: 'visit_date', label: 'Date', render: (v) => <span className="num">{fmtDate(v.visit_date)}</span> }, { key: 'department', label: 'Department' }, { key: 'visit_type', label: 'Type' }, { key: 'reason', label: 'Reason' }, { key: 'status', label: 'Status', render: (v) => <Badge tone={statusTone(v.status)}>{words(v.status)}</Badge> }]} />
              {can(user.role, 'patients:write') && <div className="mt-5 rounded-2xl border border-line p-4"><b className="text-[13px]">Add a visit</b>
                <div className="mt-3 grid gap-3 sm:grid-cols-2">
                  <Field label="Department *"><Input value={visit.department} onChange={(e: any) => setVisit({ ...visit, department: e.target.value })} /></Field>
                  <Field label="Clinician"><Input value={visit.clinician} onChange={(e: any) => setVisit({ ...visit, clinician: e.target.value })} /></Field>
                  <Field label="Visit type"><Select value={visit.visit_type} onChange={(e: any) => setVisit({ ...visit, visit_type: e.target.value })} options={['OPD', 'Emergency', 'Inpatient', 'Follow-up']} /></Field>
                  <Field label="Reason"><Input value={visit.reason} onChange={(e: any) => setVisit({ ...visit, reason: e.target.value })} /></Field>
                </div><Button className="mt-3" onClick={addVisit}>Add visit</Button></div>}
            </>}
            {tab === 'docs' && <>
              {can(user.role, 'attachments:write') && <div className="mb-4 flex flex-wrap items-center gap-2"><div className="w-52"><Select value={cat} onChange={(e: any) => setCat(e.target.value)} options={[['clinical_document', 'Clinical document'], ['prescription', 'Prescription'], ['lab_report', 'Lab report'], ['radiology_report', 'Radiology report']]} /></div>
                <label className="btn btn-secondary cursor-pointer"><FileUp size={15} />Upload PDF, PNG or JPEG<input type="file" hidden accept="application/pdf,image/png,image/jpeg" onChange={onFile} /></label><span className="text-xs text-faint">Up to 10 MB</span></div>}
              <ul className="divide-y divide-line/60">{(docs || []).map((a) => <li key={a.id} className="flex items-center gap-3 py-3"><div className="min-w-0 flex-1"><p className="truncate text-[13px] font-semibold">{a.original_name}</p><p className="text-xs text-sub">{words(a.category)} · {Math.max(1, Math.round((a.size_bytes || 0) / 1024))} KB · {fmtDate(a.created_at)}</p></div><Button size="sm" variant="secondary" onClick={() => downloadAttachment(a.id, a.original_name).catch((e: any) => toast(e.message, 'error'))}><Download size={13} />Download</Button></li>)}</ul>
              {!docs?.length && <Empty title="No documents attached" hint="Upload lab reports, prescriptions or scans for this patient." />}
              <p className="mt-4 flex items-center gap-2 text-xs text-faint"><ShieldCheck size={13} />Access to documents is role-controlled and audit logged.</p>
            </>}
          </div>
        </>
      )}
    </Drawer>
  );
}
