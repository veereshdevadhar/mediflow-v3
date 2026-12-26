import React, { useEffect, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import { Bot, CheckCircle2, Loader2, XCircle, Circle, Send } from 'lucide-react';
import { legacy, wsUrl } from '../lib/api';
import { useToast, fmtDT, words } from '../lib/hooks';
import { Badge, Button, Card, Drawer, Empty, ErrorNote, Field, Input, Notice, PageHeader, Textarea, statusTone, Skeleton } from '../lib/ui';

export default function Workflow({ user }: any) {
  const toast = useToast();
  const [rows, setRows] = useState<any[] | null>(null);
  const [err, setErr] = useState('');
  const [sel, setSel] = useState<any>(null);
  const [live, setLive] = useState(false);
  const [f, setF] = useState({ instruction: '', name: '', age: '', contact: '' });
  const [busy, setBusy] = useState(false);
  const selId = useRef('');
  async function load() { try { const d = await legacy('/workflows'); setRows(d.workflows || []); setErr(''); if (selId.current) setSel(await legacy(`/workflow/${selId.current}`)); } catch (e: any) { setErr(e.message); } }
  useEffect(() => { load(); }, []);
  useEffect(() => {
    let ws: WebSocket | null = null; let t: any; let dead = false;
    const connect = () => { try { ws = new WebSocket(wsUrl('/ws')); ws.onopen = () => setLive(true); ws.onmessage = () => load(); ws.onclose = () => { setLive(false); if (!dead) t = setTimeout(connect, 4000); }; } catch { /* ignore */ } };
    connect(); return () => { dead = true; clearTimeout(t); ws?.close(); };
  }, []);
  async function run() {
    if (f.instruction.trim().length < 5) { toast('Describe the request in at least 5 characters.', 'warn'); return; }
    setBusy(true);
    try { await legacy('/workflow/run', { method: 'POST', json: { instruction: f.instruction, patient_name: f.name || null, patient_age: f.age ? Number(f.age) : null, patient_contact: f.contact || null } }); toast('Workflow started. Progress updates live.'); setF({ instruction: '', name: '', age: '', contact: '' }); load(); } catch (e: any) { toast(e.message, 'error'); } finally { setBusy(false); }
  }
  async function open(id: string) { selId.current = id; try { setSel(await legacy(`/workflow/${id}`)); } catch (e: any) { toast(e.message, 'error'); } }
  async function review(action: string) { try { await legacy(`/workflow/${sel.workflow_id}/review?action=${action}`, { method: 'POST' }); toast(action === 'approve' ? 'Workflow approved.' : 'Workflow rejected.'); load(); } catch (e: any) { toast(e.message, 'error'); } }
  const canReview = ['admin', 'doctor'].includes(user.role);
  const close = () => { selId.current = ''; setSel(null); };
  const icon = (s: string) => s === 'completed' ? <CheckCircle2 size={17} className="text-ok" /> : s === 'running' ? <Loader2 size={17} className="animate-spin text-brand" /> : s === 'failed' ? <XCircle size={17} className="text-alert" /> : <Circle size={17} className="text-faint" />;
  return (
    <>
      <PageHeader title="AI orchestration" sub="A multi-agent pipeline for intake, triage, recommendation, doctor matching and validation. Administrative decision support only." actions={<Badge tone={live ? 'ok' : 'neutral'} dot>{live ? 'Live updates on' : 'Reconnecting'}</Badge>} />
      <div className="grid gap-5 xl:grid-cols-[420px_1fr]">
        <Card title="Start a workflow" sub="Describe the request in the patient's own words.">
          <div className="space-y-4">
            <Field label="Request or complaint *"><Textarea value={f.instruction} onChange={(e: any) => setF({ ...f, instruction: e.target.value })} placeholder="e.g. Persistent cough for two weeks, mild fever at night" /></Field>
            <div className="grid grid-cols-2 gap-3"><Field label="Patient name"><Input value={f.name} onChange={(e: any) => setF({ ...f, name: e.target.value })} /></Field><Field label="Age"><Input type="number" value={f.age} onChange={(e: any) => setF({ ...f, age: e.target.value })} /></Field></div>
            <Field label="Contact"><Input value={f.contact} onChange={(e: any) => setF({ ...f, contact: e.target.value })} /></Field>
            <Button onClick={run} loading={busy} className="w-full"><Send size={15} />Run agent workflow</Button>
            <Notice tone="warn">Emergency language is never booked into routine slots. It is escalated to people.</Notice>
          </div>
        </Card>
        <Card title="Recent runs" pad={false}>
          {err ? <div className="p-4"><ErrorNote retry={load}>{err}</ErrorNote></div> : !rows ? <div className="space-y-2 p-5"><Skeleton className="h-14" /><Skeleton className="h-14" /></div> : !rows.length ? <Empty title="No workflow runs yet" hint="Start one on the left." /> :
            <ul className="divide-y divide-line/70">{rows.map((w) => <li key={w.workflow_id}><button onClick={() => open(w.workflow_id)} className="row-hover flex w-full items-center gap-4 px-5 py-3.5 text-left"><Bot size={18} className="text-brand" /><span className="min-w-0 flex-1"><span className="block truncate text-[13.5px] font-semibold">{w.instruction}</span><span className="num text-xs text-sub">{w.workflow_id} · {fmtDT(w.created_at)}</span></span><Badge tone={statusTone(w.status)} dot>{words(w.status)}</Badge></button></li>)}</ul>}
        </Card>
      </div>
      <Drawer open={!!sel} onClose={close} title={sel?.workflow_id || ''} sub={sel?.instruction} width={680}
        footer={sel?.status === 'awaiting_review' && canReview ? <><Button variant="danger" onClick={() => review('reject')}>Reject</Button><Button onClick={() => review('approve')}>Approve</Button></> : undefined}>
        {sel && (
          <div className="space-y-6">
            <div className="flex items-center gap-2"><Badge tone={statusTone(sel.status)} dot>{words(sel.status)}</Badge>{sel.status === 'awaiting_review' && <span className="text-xs text-sub">A human reviewer must approve or reject this run.</span>}</div>
            <section><h4 className="mb-3 text-sm font-semibold">Pipeline</h4>
              <ol className="space-y-2">{(sel.agent_logs || []).map((l: any, i: number) => <motion.li key={i} initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: i * .05 }} className="flex items-start gap-3 rounded-xl bg-sunken p-3">{icon(l.status)}<div className="min-w-0 flex-1"><p className="text-[13px] font-semibold">{words(l.agent_name)}</p>{l.output_summary && <p className="text-xs text-sub">{l.output_summary}</p>}{l.error && <p className="text-xs text-alert">{l.error}</p>}</div>{l.duration_ms != null && <span className="num text-xs text-faint">{l.duration_ms} ms</span>}</motion.li>)}</ol></section>
            <dl className="grid gap-3 sm:grid-cols-2">{[['Urgency', sel.triage_result?.urgency], ['Specialisation', sel.triage_result?.recommended_specialization], ['Assigned doctor', sel.doctor_assignment?.doctor_name], ['Appointment', sel.appointment ? `${sel.appointment.status} · ${sel.appointment.date_time}` : null]].map(([l, v]) => <div key={l as string} className="rounded-xl border border-line p-3.5"><dt className="text-xs text-sub">{l}</dt><dd className="mt-0.5 text-[14px] font-semibold capitalize">{v || '—'}</dd></div>)}</dl>
            {sel.triage_result?.reasoning && <p className="text-[13px] text-sub"><b className="text-text">Reasoning: </b>{sel.triage_result.reasoning}</p>}
            {sel.ai_recommendation && <Notice tone="brand" title={sel.ai_recommendation.title}>{sel.ai_recommendation.summary}<ul className="mt-2 list-disc pl-5">{(sel.ai_recommendation.recommended_actions || []).map((a: string) => <li key={a}>{a}</li>)}</ul><p className="mt-2 text-xs">{sel.ai_recommendation.safety_note}</p></Notice>}
            {sel.validation?.issues?.length > 0 && <Notice tone="warn" title="Validation issues">{sel.validation.issues.join('; ')}</Notice>}
          </div>)}
      </Drawer>
    </>
  );
}
