import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { FileSignature, Sparkles, Save } from 'lucide-react';
import { get, post } from '../lib/api';
import { useLoad, useToast, fmtDT } from '../lib/hooks';
import { AiAssist } from '../components/AiAssist';
import { Badge, Button, Card, Empty, Field, Notice, PageHeader, PatientSelect, Select, Tabs, Textarea, statusTone } from '../lib/ui';

const secs: [string, string, string][] = [['subjective', 'Subjective', 'What the patient reports'], ['objective', 'Objective', 'Findings, observations, results'], ['assessment', 'Assessment', 'Clinician assessment'], ['plan', 'Plan', 'Next steps and follow-up']];

export default function Notes({ user }: any) {
  const toast = useToast();
  const { data: patients } = useLoad<any[]>('/patients');
  const [f, setF] = useState<any>({ patient_id: '', note_type: 'progress', subjective: '', objective: '', assessment: '', plan: '' });
  const { data: rows, reload } = useLoad<any[]>(f.patient_id ? `/patients/${f.patient_id}/notes` : null);
  const [tab, setTab] = useState('subjective');
  const [busy, setBusy] = useState(false);
  const canSign = ['doctor', 'admin'].includes(user.role);
  async function organise() {
    if (!f.subjective.trim()) { toast('Write your notes in Subjective first, then organise them.', 'warn'); return; }
    try { const d = await post('/ai/documentation/draft', { text: f.subjective }); setF({ ...f, ...d.draft, subjective: d.draft.subjective }); toast(d.source.startsWith('ollama') ? 'Draft structured by the local model; every word was checked against your text. Review before saving.' : 'Draft structured by fixed rules. Review every section before saving.', 'info'); if (d.grounding_check?.startsWith('LLM')) toast('The language model added content that was not in your text, so it was discarded.', 'warn'); } catch (e: any) { toast(e.message, 'error'); }
  }
  async function save() {
    if (!f.patient_id) { toast('Select a patient first.', 'warn'); return; }
    setBusy(true);
    try { await post('/notes', { ...f, author: user.name }); toast('Saved as an unsigned draft.'); setF({ ...f, subjective: '', objective: '', assessment: '', plan: '' }); setTab('subjective'); reload(); } catch (e: any) { toast(e.message, 'error'); } finally { setBusy(false); }
  }
  async function sign(id: string) { try { await post(`/notes/${id}/sign`); toast('Note signed.'); reload(); } catch (e: any) { toast(e.message, 'error'); } }
  return (
    <>
      <PageHeader title="Clinical notes" sub="Write in SOAP structure. Notes stay drafts until an authorised doctor reviews and signs them." />
      <div className="grid gap-5 xl:grid-cols-[1.25fr_1fr]">
        <Card title="New note">
          <div className="grid gap-4 sm:grid-cols-2"><PatientSelect patients={patients} value={f.patient_id} onChange={(v: string) => setF({ ...f, patient_id: v })} /><Field label="Note type"><Select value={f.note_type} onChange={(e: any) => setF({ ...f, note_type: e.target.value })} options={['progress', 'admission', 'discharge', 'consultation']} /></Field></div>
          <div className="mt-5"><Tabs id="soap" value={tab} onChange={setTab} tabs={secs.map(([k, l]) => [k, l])} /></div>
          {secs.map(([k, l, h]) => tab === k && (
            <motion.div key={k} initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="mt-4">
              <Field label={l} hint={h}><Textarea className="input min-h-[220px] resize-y" value={f[k]} onChange={(e: any) => setF({ ...f, [k]: e.target.value })} placeholder={`Write the ${l.toLowerCase()} section`} /></Field>
            </motion.div>))}
          <div className="mt-4 flex flex-wrap gap-2"><Button variant="secondary" onClick={organise}><Sparkles size={15} />Organise into SOAP</Button><Button onClick={save} loading={busy}><Save size={15} />Save unsigned draft</Button></div>
          <div className="mt-4"><Notice tone="neutral">Organise only arranges the text you wrote. It does not infer findings, diagnoses or treatment. Sections it cannot fill say “Not provided”.</Notice></div>
        </Card>
        <div className="space-y-5">
        <AiAssist patientId={f.patient_id} />
        <Card title="Notes for this patient" sub={f.patient_id ? 'Newest first' : 'Select a patient to see their notes'} pad={false}>
          {!rows?.length ? <Empty title={f.patient_id ? 'No notes yet' : 'No patient selected'} /> :
            <ul className="divide-y divide-line/70">{rows.map((n) => (
              <li key={n.id} className="p-5"><div className="flex items-center justify-between gap-2"><b className="text-[14px] capitalize">{n.note_type} note</b><Badge tone={statusTone(n.status)} dot>{n.status}</Badge></div>
                <p className="mt-0.5 text-xs text-sub"><span className="num">{fmtDT(n.created_at)}</span> · {n.author}{n.signed_by ? ` · signed by ${n.signed_by}` : ''}</p>
                <dl className="mt-3 space-y-1.5 text-[13px]">{secs.map(([k, l]) => n[k] && <div key={k}><dt className="inline font-semibold">{l}: </dt><dd className="inline text-sub">{n[k]}</dd></div>)}</dl>
                {n.status === 'draft' && canSign && <Button size="sm" className="mt-3" onClick={() => sign(n.id)}><FileSignature size={14} />Review and sign</Button>}
              </li>))}</ul>}
        </Card>
        </div>
      </div>
    </>
  );
}
