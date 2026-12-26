import React, { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { AlertTriangle, ArrowUpRight, ChevronDown, ClipboardCheck, HeartPulse, Siren, Sparkles, Wind, Thermometer, Activity } from 'lucide-react';
import { get, post } from '../lib/api';
import { useLoad, useToast, fmtDT, timeAgo, words } from '../lib/hooks';
import { can } from '../lib/perms';
import { Badge, Button, Card, ChipInput, Empty, ErrorNote, Field, Input, Notice, PageHeader, PatientSelect, SkeletonRows, Textarea, Select } from '../lib/ui';

const vitalFields: [string, string, string, any][] = [['systolic_bp', 'Systolic BP', 'mmHg', Activity], ['heart_rate', 'Heart rate', 'bpm', HeartPulse], ['spo2', 'SpO₂', '%', Wind], ['temperature', 'Temperature', '°C', Thermometer], ['respiratory_rate', 'Respiratory rate', '/min', Wind]];

export default function Triage({ user, go }: any) {
  const toast = useToast();
  const { data: rows, loading, error, reload } = useLoad<any[]>('/triage', { poll: 15000 });
  const { data: patients } = useLoad<any[]>('/patients');
  const [f, setF] = useState<any>({ patient_id: '', symptoms: [] as string[], nurse_assessment: '', acuity: 'needs_assessment', vitals: {} });
  const [busy, setBusy] = useState(false);
  const [last, setLast] = useState<any>(null);
  const canWrite = can(user.role, 'triage:write');
  const [sug, setSug] = useState<any>(null);
  useEffect(() => {
    const vitals: any = {}; Object.entries(f.vitals).forEach(([k, v]: any) => { if (v !== '' && v != null) vitals[k] = Number(v); });
    if (!canWrite || (!f.symptoms.length && !Object.keys(vitals).length)) { setSug(null); return; }
    const t = setTimeout(() => { post('/triage/suggest', { symptoms: f.symptoms, vitals, assigned_acuity: f.acuity }).then(setSug).catch(() => setSug(null)); }, 350);
    return () => clearTimeout(t);
  }, [f.symptoms, f.vitals, f.acuity, canWrite]);
  const open = (rows || []).filter((t) => t.escalation_status === 'awaiting_human_acknowledgement');

  async function submit() {
    if (!f.patient_id) { toast('Select a registered patient first. Triage is always linked to an MRN.', 'warn'); return; }
    setBusy(true);
    try {
      const vitals: any = {}; Object.entries(f.vitals).forEach(([k, v]) => { if (v !== '' && v != null) vitals[k] = Number(v); });
      const d = await post('/triage', { patient_id: f.patient_id, symptoms: f.symptoms, vitals, nurse_assessment: f.nurse_assessment, acuity: f.acuity });
      setLast(d); toast(d.human_escalation_required ? 'Emergency escalation created. A person must acknowledge it now.' : 'Triage assessment saved.', d.human_escalation_required ? 'error' : 'success');
      setF({ ...f, symptoms: [], nurse_assessment: '', vitals: {}, acuity: 'needs_assessment' }); reload();
    } catch (e: any) { toast(e.message, 'error'); } finally { setBusy(false); }
  }
  return (
    <>
      <PageHeader title="Emergency triage" sub="Nurse-led assessment. The system raises warning flags and escalations; people decide priority and acknowledge them." />
      {open.length > 0 && (
        <motion.div initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} className="alert-glow mb-5 flex items-center gap-4 rounded-2xl border border-alert/40 bg-alert/10 p-4 text-alert">
          <span className="relative grid h-10 w-10 place-items-center rounded-full bg-alert text-white"><Siren size={19} /></span>
          <div><p className="font-display text-lg font-bold">{open.length} escalation{open.length > 1 ? 's' : ''} awaiting acknowledgement</p><p className="text-[13px] text-alert/80">Go to the patient in person. Acknowledge only once a clinician has taken ownership.</p></div>
        </motion.div>)}
      <div className="grid gap-5 xl:grid-cols-[1fr_1.1fr]">
        {canWrite ? (
          <Card title="New assessment" sub="Structured symptoms and observations">
            <div className="space-y-4">
              <PatientSelect patients={patients} value={f.patient_id} onChange={(v: string) => setF({ ...f, patient_id: v })} />
              {user.role === 'nurse' && !(patients || []).length && <Notice tone="warn">No patients are visible. Ask reception to register the patient first; triage must link to an MRN.</Notice>}
              <Field label="Symptoms" hint="Press Enter after each symptom."><ChipInput value={f.symptoms} onChange={(v) => setF({ ...f, symptoms: v })} placeholder="e.g. chest pain, shortness of breath" /></Field>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                {vitalFields.map(([k, l, u, I]) => (
                  <Field key={k} label={`${l} (${u})`}><Input type="number" step="any" inputMode="decimal" value={f.vitals[k] ?? ''} onChange={(e: any) => setF({ ...f, vitals: { ...f.vitals, [k]: e.target.value } })} /></Field>))}
              </div>
              <AnimatePresence initial={false}>
                {sug && (
                  <motion.div key="sug" initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }} className="overflow-hidden">
                    <div className={`rounded-2xl border p-4 ${sug.suggested_acuity === 'emergency_escalation' ? 'border-alert/40 bg-alert/10' : sug.suggested_acuity ? 'border-warn/40 bg-warn/10' : 'border-line bg-sunken/60'}`}>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <p className="flex items-center gap-2 font-display text-[15px] font-bold"><Sparkles size={15} className="text-brand" />Decision support
                          <Badge tone={sug.suggested_acuity === 'emergency_escalation' ? 'alert' : sug.suggested_acuity ? 'warn' : 'neutral'} dot>{sug.suggested_acuity ? words(sug.suggested_acuity) : 'No rule triggered'}</Badge></p>
                        <span className="text-[11px] text-faint">{sug.signal_strength} · {sug.method}</span>
                      </div>
                      {sug.signals.length > 0 && <ul className="mt-2.5 space-y-1.5">{sug.signals.map((g: any, i: number) => <motion.li key={i} initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * .05 }} className="flex items-start gap-2 text-[13px]"><span className={`mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full ${g.level === 'emergency' ? 'bg-alert' : 'bg-warn'}`} />{g.detail}</motion.li>)}</ul>}
                      {sug.would_raise_assigned_priority && sug.suggested_acuity !== 'emergency_escalation' && <Button size="sm" variant="secondary" className="mt-3" onClick={() => setF({ ...f, acuity: sug.suggested_acuity })}><ArrowUpRight size={13} />Raise my priority to {words(sug.suggested_acuity)}</Button>}
                      <p className="mt-2.5 text-[11px] text-faint">{sug.notice}</p>
                    </div>
                  </motion.div>)}
              </AnimatePresence>
              <Field label="Nurse assessment"><Textarea value={f.nurse_assessment} onChange={(e: any) => setF({ ...f, nurse_assessment: e.target.value })} /></Field>
              <Field label="Priority you assign" hint="Your clinical judgement. Warning flags can only raise this to an emergency escalation, never lower it."><Select value={f.acuity} onChange={(e: any) => setF({ ...f, acuity: e.target.value })} options={[['needs_assessment', 'Needs assessment'], ['routine', 'Routine'], ['urgent', 'Urgent'], ['emergency', 'Emergency']]} /></Field>
              <Button onClick={submit} loading={busy} className="w-full !py-2.5"><ClipboardCheck size={15} />Save assessment and check warning flags</Button>
              {last && (
                <motion.div initial={{ opacity: 0, scale: .98 }} animate={{ opacity: 1, scale: 1 }}>
                  <Notice tone={last.human_escalation_required ? 'alert' : 'ok'} icon={last.human_escalation_required ? <AlertTriangle size={16} /> : <ClipboardCheck size={16} />} title={last.human_escalation_required ? 'Escalation required' : 'Saved'}>
                    {last.safety_message}{last.warning_flags?.length > 0 && <div className="mt-2 flex flex-wrap gap-1.5">{last.warning_flags.map((w: string) => <Badge key={w} tone="alert">{words(w)}</Badge>)}</div>}
                  </Notice>
                </motion.div>)}
              <p className="text-xs text-faint">Warning flags come from fixed keyword and threshold rules. Absence of a flag never means a patient is safe.</p>
            </div>
          </Card>
        ) : <Card><Empty title="Read-only access" hint="Your role can view triage cases but not create them." /></Card>}

        <Card title="Triage queue" sub="Newest first. Updates every 15 seconds." pad={false}>
          {error ? <div className="p-4"><ErrorNote retry={reload}>{error}</ErrorNote></div> : loading && !rows ? <SkeletonRows n={4} /> : !rows?.length ? <Empty title="No triage cases yet" hint="Assessments you save will appear here." /> :
            <ul className="max-h-[820px] divide-y divide-line/70 overflow-y-auto">{rows.map((t) => <CaseRow key={t.id} t={t} canWrite={canWrite} reload={reload} go={go} />)}</ul>}
        </Card>
      </div>
    </>
  );
}

function CaseRow({ t, canWrite, reload }: any) {
  const toast = useToast();
  const [show, setShow] = useState(false);
  const [hist, setHist] = useState<any[] | null>(null);
  const [rv, setRv] = useState<any>({ spo2: '', systolic_bp: '', nurse_assessment: '' });
  const awaiting = t.escalation_status === 'awaiting_human_acknowledgement';
  const emergency = t.acuity === 'emergency_escalation';
  async function ack() { try { await post(`/triage/${t.id}/acknowledge`, {}); toast('Escalation acknowledged and logged.'); reload(); } catch (e: any) { toast(e.message, 'error'); } }
  async function history() { try { setHist(await get(`/triage/${t.id}/history`)); } catch (e: any) { toast(e.message, 'error'); } }
  async function reassess() {
    const vitals: any = {}; ['spo2', 'systolic_bp'].forEach((k) => { if (rv[k] !== '') vitals[k] = Number(rv[k]); });
    try { const d = await post(`/triage/${t.id}/reassess`, { vitals, nurse_assessment: rv.nurse_assessment }); toast(d.human_escalation_required ? 'New warning found. Escalation reopened.' : 'Reassessment saved.', d.human_escalation_required ? 'error' : 'success'); setRv({ spo2: '', systolic_bp: '', nurse_assessment: '' }); reload(); history(); } catch (e: any) { toast(e.message, 'error'); }
  }
  return (
    <li className={`p-4 ${awaiting ? 'bg-alert/[.04]' : ''}`}>
      <div className="flex items-start gap-3">
        <span className={`mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full ${awaiting ? 'bg-alert text-alert ping relative' : emergency ? 'bg-alert' : 'bg-faint'}`} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-[14.5px] font-semibold">{t.patient_name}</h3><Badge tone={emergency ? 'alert' : 'neutral'}>{words(t.acuity)}</Badge></div>
          <p className="mt-0.5 text-xs text-sub"><span className="num">{t.id}</span> · {timeAgo(t.created_at)} · <span className="num">{fmtDT(t.created_at)}</span></p>
          <p className="mt-2 text-[13px]">{t.symptoms?.length ? t.symptoms.join(', ') : <span className="text-faint">No symptoms entered</span>}</p>
          {t.warning_flags?.length > 0 && <div className="mt-2 flex flex-wrap gap-1.5">{t.warning_flags.map((w: string) => <Badge key={w} tone="alert">{words(w)}</Badge>)}</div>}
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <Badge tone={awaiting ? 'alert' : t.escalation_status === 'acknowledged_by_human' ? 'ok' : 'neutral'} dot>{words(t.escalation_status)}</Badge>
            {awaiting && canWrite && <Button size="sm" variant="danger" onClick={ack}>Acknowledge escalation</Button>}
            {canWrite && <button className="ml-auto inline-flex items-center gap-1 text-xs font-semibold text-brand" onClick={() => { setShow(!show); if (!show) history(); }}>Reassess<ChevronDown size={14} className={`transition-transform ${show ? 'rotate-180' : ''}`} /></button>}
          </div>
          {show && (
            <div className="mt-3 space-y-3 rounded-xl bg-sunken p-3.5">
              <div className="grid grid-cols-2 gap-3"><Field label="Updated SpO₂ (%)"><Input type="number" step="any" value={rv.spo2} onChange={(e: any) => setRv({ ...rv, spo2: e.target.value })} /></Field><Field label="Updated systolic BP"><Input type="number" step="any" value={rv.systolic_bp} onChange={(e: any) => setRv({ ...rv, systolic_bp: e.target.value })} /></Field></div>
              <Field label="Nurse assessment"><Textarea value={rv.nurse_assessment} onChange={(e: any) => setRv({ ...rv, nurse_assessment: e.target.value })} /></Field>
              <Button size="sm" onClick={reassess}>Save reassessment</Button>
              {hist && <div className="border-t border-line pt-3"><p className="mb-2 text-xs font-semibold text-sub">History</p>{hist.length ? hist.map((h) => <p key={h.id} className="mb-1 text-xs text-sub"><span className="num">{fmtDT(h.created_at)}</span> · {h.reassessed_by} · {h.warning_flags?.length ? h.warning_flags.map(words).join(', ') : 'no new warning flags'}</p>) : <p className="text-xs text-faint">No reassessments yet.</p>}</div>}
            </div>)}
        </div>
      </div>
    </li>
  );
}
