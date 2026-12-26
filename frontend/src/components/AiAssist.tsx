import React, { useState } from 'react';
import { ClipboardCopy, FileText, MessageSquareText, ScrollText, Sparkles } from 'lucide-react';
import { get, post } from '../lib/api';
import { useLoad, useToast, fmtDT } from '../lib/hooks';
import { Badge, Button, Card, Drawer, Empty, Field, Notice, Select, Textarea } from '../lib/ui';

const copy = async (t: string, toast: any) => { try { await navigator.clipboard.writeText(t); toast('Copied.'); } catch { toast('Copy is blocked in this browser.', 'warn'); } };

export function AiAssist({ patientId }: { patientId: string }) {
  const toast = useToast();
  const [mode, setMode] = useState<'' | 'summary' | 'discharge' | 'followup'>('');
  const [busy, setBusy] = useState(false);
  const [out, setOut] = useState<any>(null);
  const [plan, setPlan] = useState(''); const [adm, setAdm] = useState('');
  const { data: admissions } = useLoad<any[]>(patientId ? '/admissions' : null);
  const mine = (admissions || []).filter((a) => a.patient_id === patientId && ['admitted', 'discharged'].includes(a.status));
  const close = () => { setMode(''); setOut(null); };
  async function run(m: typeof mode) {
    setMode(m); setOut(null); if (m === 'followup') return;
    setBusy(true);
    try {
      if (m === 'summary') setOut(await get(`/ai/patients/${patientId}/summary`));
      if (m === 'discharge') { const id = adm || mine[0]?.id; if (!id) { toast('This patient has no admitted or discharged stay.', 'warn'); setMode(''); return; } setOut(await post(`/ai/admissions/${id}/discharge-summary-draft`)); }
    } catch (e: any) { toast(e.message, 'error'); setMode(''); } finally { setBusy(false); }
  }
  async function followUp() {
    if (plan.trim().length < 3) { toast('Write the plan you want to share with the patient.', 'warn'); return; }
    setBusy(true); try { setOut(await post(`/ai/patients/${patientId}/follow-up-draft`, { plan_text: plan })); } catch (e: any) { toast(e.message, 'error'); } finally { setBusy(false); }
  }
  const btn = 'group flex w-full items-center gap-3 rounded-xl border border-line p-3 text-left transition-all hover:-translate-y-0.5 hover:border-brand/40 hover:shadow-lift disabled:opacity-50';
  return (
    <>
      <Card title="Assist" sub="Drafts compiled from records. A clinician reviews everything.">
        {!patientId ? <Empty title="Select a patient" hint="Summaries and drafts are built from one patient's record." /> : (
          <div className="space-y-2.5">
            <button className={btn} onClick={() => run('summary')}><span className="grid h-9 w-9 place-items-center rounded-lg bg-brand/10 text-brand"><FileText size={17} /></span><span><b className="block text-[13.5px]">Patient summary</b><span className="text-xs text-sub">Orientation from stored records</span></span></button>
            <button className={btn} onClick={() => run('discharge')} disabled={!mine.length}><span className="grid h-9 w-9 place-items-center rounded-lg bg-plum/10 text-plum"><ScrollText size={17} /></span><span><b className="block text-[13.5px]">Discharge summary draft</b><span className="text-xs text-sub">{mine.length ? 'From signed notes, results and observations' : 'Needs an admitted or discharged stay'}</span></span></button>
            <button className={btn} onClick={() => run('followup')}><span className="grid h-9 w-9 place-items-center rounded-lg bg-ok/10 text-ok"><MessageSquareText size={17} /></span><span><b className="block text-[13.5px]">Follow-up message draft</b><span className="text-xs text-sub">Plain-language note for the patient</span></span></button>
          </div>)}
      </Card>

      <Drawer open={mode === 'summary'} onClose={close} title="Patient summary" sub={out?.sections?.identity ? `${out.sections.identity.name} · ${out.sections.identity.mrn}` : ''} width={560}>
        {busy || !out ? <p className="text-sm text-sub">Compiling…</p> : <div className="space-y-4">
          {out.narrative && <div className="rounded-xl bg-brand/5 p-4 text-[13.5px] leading-relaxed">{out.narrative}<p className="mt-2 text-[11px] text-faint">{out.narrative_source}</p></div>}
          <ul className="space-y-2 text-[13.5px]">{out.summary_text.split('\n').map((l: string, i: number) => <li key={i} className="rounded-lg bg-sunken px-3 py-2">{l.replace(/^•\s*/, '')}</li>)}</ul>
          <div className="flex items-center justify-between"><Badge tone="neutral">{out.source}</Badge><Button size="sm" variant="secondary" onClick={() => copy(out.summary_text, toast)}><ClipboardCopy size={13} />Copy</Button></div>
          <Notice tone="neutral">{out.notice}</Notice></div>}
      </Drawer>

      <Drawer open={mode === 'discharge'} onClose={close} title="Discharge summary draft" width={620}>
        {mine.length > 1 && <div className="mb-4"><Field label="Stay"><Select value={adm || mine[0].id} onChange={(e: any) => { setAdm(e.target.value); setOut(null); }} options={mine.map((a) => [a.id, `${a.ward} · ${fmtDT(a.admitted_at)}`] as [string, string])} /></Field><Button size="sm" className="mt-2" onClick={() => run('discharge')}>Rebuild</Button></div>}
        {busy || !out ? <p className="text-sm text-sub">Compiling…</p> : <div className="space-y-4">
          <Notice tone="warn" title="Draft — not a discharge order">{out.notice}</Notice>
          <pre className="max-h-[52vh] overflow-auto whitespace-pre-wrap rounded-xl bg-sunken p-4 text-[12.5px] leading-relaxed">{out.draft_text}</pre>
          <Button size="sm" variant="secondary" onClick={() => copy(out.draft_text, toast)}><ClipboardCopy size={13} />Copy to complete elsewhere</Button></div>}
      </Drawer>

      <Drawer open={mode === 'followup'} onClose={close} title="Follow-up message draft" sub="Nothing is sent from here." width={520}>
        <div className="space-y-4">
          <Field label="What should the patient be told?" hint="Your plan, in your words. It is only reworded for clarity."><Textarea value={plan} onChange={(e: any) => setPlan(e.target.value)} placeholder="e.g. Take the tablets after food for 5 days and rest. Review in clinic next week." /></Field>
          <Button onClick={followUp} loading={busy}><Sparkles size={15} />Draft message</Button>
          {out?.message && <div className="space-y-3"><pre className="whitespace-pre-wrap rounded-xl bg-sunken p-4 text-[13px] leading-relaxed">{out.message}</pre>
            <div className="flex flex-wrap items-center gap-2"><Badge tone="neutral">{out.source}</Badge><Badge tone={out.contact_consent_on_file ? 'ok' : 'warn'}>{out.contact_consent_on_file ? 'Contact consent on file' : 'No contact consent recorded'}</Badge><Button size="sm" variant="secondary" onClick={() => copy(out.message, toast)}><ClipboardCopy size={13} />Copy</Button></div>
            <Notice tone="neutral">{out.notice}</Notice></div>}
        </div>
      </Drawer>
    </>
  );
}
