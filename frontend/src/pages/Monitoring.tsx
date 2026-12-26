import React, { useEffect, useMemo, useRef, useState } from 'react';
import { motion } from 'framer-motion';
import { Activity, Droplet, HeartPulse, Plus, Thermometer, Wind, Gauge, Siren } from 'lucide-react';
import { post, wsUrl } from '../lib/api';
import { useLoad, useToast, fmtDT, timeAgo, words } from '../lib/hooks';
import { Badge, Button, Card, Drawer, Empty, ErrorNote, Field, Input, Notice, PageHeader, PatientSelect, Sparkline } from '../lib/ui';

const src = (s?: string): [string, any] => !s || s === 'manual' ? ['Manual entry', 'neutral'] : s.startsWith('device:') ? ['Device feed', 'ok'] : s.startsWith('simulated') ? ['Simulated', 'warn'] : [s, 'neutral'];

export default function Monitoring({ user }: any) {
  const toast = useToast();
  const { data: patients } = useLoad<any[]>('/patients');
  const [pid, setPid] = useState('');
  const [live, setLive] = useState(false);
  const { data: rows, loading, error, reload, silentReload } = useLoad<any[]>(pid ? `/vitals/${pid}` : null, { poll: live ? 30000 : 10000 });
  const pidRef = useRef(''); pidRef.current = pid;
  const reloadRef = useRef(silentReload); reloadRef.current = silentReload;
  const [fresh, setFresh] = useState('');
  useEffect(() => {
    let ws: WebSocket | null = null, closed = false, timer: any;
    const open = () => {
      ws = new WebSocket(wsUrl('/ws/monitor'));
      ws.onopen = () => setLive(true);
      ws.onmessage = (m) => { try { const ev = JSON.parse(m.data); if (ev.event === 'vitals_recorded' && ev.data.patient_id === pidRef.current) { setFresh(ev.data.id); reloadRef.current(); if (ev.data.alert_level === 'critical') toast('A configured vital-sign alert was just raised for this patient.', 'warn'); } } catch { /* ignore */ } };
      ws.onclose = () => { setLive(false); if (!closed) timer = setTimeout(open, 4000); };
    };
    open(); return () => { closed = true; clearTimeout(timer); ws?.close(); };
  }, []);
  const [dlg, setDlg] = useState(false);
  const [f, setF] = useState<any>({});
  const latest = rows?.[0];
  const series = useMemo(() => (k: string) => (rows || []).slice().reverse().map((r) => r[k]).filter((v) => v != null), [rows]);
  const tiles: [string, string, string, any, string][] = [
    ['heart_rate', 'Heart rate', 'bpm', HeartPulse, 'rgb(240 98 140)'], ['spo2', 'SpO₂', '%', Droplet, 'rgb(64 201 148)'], ['bp', 'Blood pressure', 'mmHg', Gauge, 'rgb(245 184 61)'],
    ['temperature', 'Temperature', '°C', Thermometer, 'rgb(255 140 100)'], ['respiratory_rate', 'Respiratory rate', '/min', Wind, 'rgb(178 140 255)'], ['glucose', 'Blood glucose', 'mg/dL', Activity, 'rgb(240 120 170)'],
  ];
  const unack = (rows || []).filter((r) => r.alert_level === 'critical' && !r.acknowledged_at);
  async function save() {
    const body: any = { patient_id: pid }; Object.entries(f).forEach(([k, v]) => { if (v !== '' && v != null) body[k] = Number(v); });
    if (Object.keys(body).length < 2) { toast('Enter at least one measurement.', 'warn'); return; }
    try { const d = await post('/vitals', body); toast(d.human_review_required ? 'Configured alert raised. A person must review it.' : 'Observation recorded.', d.human_review_required ? 'warn' : 'success'); setDlg(false); setF({}); reload(); } catch (e: any) { toast(e.message, 'error'); }
  }
  async function ack(id: string) { try { await post(`/vitals/${id}/acknowledge`); toast('Alert acknowledged.'); silentReload(); } catch (e: any) { toast(e.message, 'error'); } }
  const [label, tone] = src(latest?.source);
  return (
    <>
      <PageHeader title="Patient monitoring" sub={live ? "Live: new observations appear the moment they are recorded or ingested from a device." : "Latest recorded observations and trends. Live connection unavailable, so this refreshes every 10 seconds."} actions={pid ? <Button onClick={() => setDlg(true)}><Plus size={15} />Record observation</Button> : undefined} />
      <div className="mb-5 max-w-md"><PatientSelect patients={patients} value={pid} onChange={setPid} label="Patient" /></div>
      {!pid && <Card><Empty title="Choose a patient to monitor" /></Card>}
      {error && <ErrorNote retry={reload}>{error}</ErrorNote>}
      {pid && !loading && !rows?.length && <Card><Empty title="No observations yet" hint="Record the first set of measurements, or connect a device feed under Integrations." action={<Button onClick={() => setDlg(true)}>Record observation</Button>} /></Card>}
      {latest && (
        <>
          {unack.length > 0 && <div className="alert-glow mb-4 flex flex-wrap items-center gap-3 rounded-2xl border border-alert/40 bg-alert/10 p-4 text-alert"><Siren size={18} /><b className="font-display text-lg">{unack.length} unacknowledged alert{unack.length > 1 ? 's' : ''}</b><span className="text-[13px]">Configured thresholds were crossed. A clinician must review.</span></div>}
          <div className="overflow-hidden rounded-3xl p-5 text-white shadow-pop sm:p-6" style={{ background: 'linear-gradient(160deg,#1c0710,#38112a)' }}>
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-center gap-3"><span className={`relative flex h-2.5 w-2.5 ${live ? "text-ok" : "text-warn"}`}><i className="ping relative h-full w-full rounded-full bg-current" /></span><span className="text-sm font-semibold">Latest reading {timeAgo(latest.recorded_at)}</span><span className="num text-xs text-white/45">{fmtDT(latest.recorded_at)}</span></div>
              <Badge tone={tone}>{label}</Badge>
            </div>
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-3">
              {tiles.map(([k, l, u, I, c], i) => {
                const val = k === 'bp' ? (latest.systolic_bp != null ? `${latest.systolic_bp}/${latest.diastolic_bp ?? '–'}` : null) : latest[k];
                const sp = k === 'bp' ? series('systolic_bp') : series(k);
                return (
                  <motion.div key={k} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * .05 }} className="rounded-2xl border border-white/10 bg-white/[.04] p-4">
                    <div className="flex items-center justify-between text-xs font-semibold" style={{ color: c }}><span className="flex items-center gap-1.5"><I size={14} />{l}</span><span className="text-white/40">{u}</span></div>
                    <div className="mt-2 flex items-end justify-between gap-2"><div className="num font-display text-[44px] font-bold leading-none sm:text-[52px]" style={{ color: val == null ? 'rgb(255 255 255 / .2)' : '#fff' }}>{val ?? '—'}</div><div className="pb-1"><Sparkline values={sp} color={c} w={96} h={34} /></div></div>
                  </motion.div>); })}
            </div>
            {latest.alert_flags?.length > 0 && <div className="mt-4 flex flex-wrap gap-2">{latest.alert_flags.map((a: string) => <Badge key={a} tone="alert">{words(a)}</Badge>)}</div>}
          </div>
          <p className="mb-5 mt-2 text-xs text-faint">Trend lines use recorded observations only. Alert thresholds are illustrative development defaults, not approved clinical limits.</p>
          <Card title="Observation history" pad={false}>
            <ul className="divide-y divide-line/70">{(rows || []).slice(0, 25).map((r) => { const [sl, st] = src(r.source); return (
              <li key={r.id} className={`flex flex-wrap items-center gap-x-6 gap-y-2 px-5 py-3.5 ${r.id === fresh ? "flash-new" : ""}`}>
                <span className="num w-[130px] text-[13px] font-semibold">{fmtDT(r.recorded_at)}</span>
                <span className="num flex flex-1 flex-wrap gap-x-5 gap-y-1 text-[13px] text-sub">{[['HR', r.heart_rate], ['BP', r.systolic_bp != null ? `${r.systolic_bp}/${r.diastolic_bp ?? '–'}` : null], ['SpO₂', r.spo2], ['Temp', r.temperature], ['RR', r.respiratory_rate], ['Glu', r.glucose]].filter((x) => x[1] != null).map((x) => <span key={x[0] as string}>{x[0]} <b className="text-text">{x[1]}</b></span>)}</span>
                <Badge tone={st}>{sl}</Badge>
                {r.alert_level === 'critical' ? (r.acknowledged_at ? <Badge tone="ok">Acknowledged by {r.acknowledged_by}</Badge> : <Button size="sm" variant="danger" onClick={() => ack(r.id)}>Acknowledge alert</Button>) : <Badge tone="ok" dot>No alert</Badge>}
              </li>); })}</ul>
          </Card>
        </>
      )}
      <Drawer open={dlg} onClose={() => setDlg(false)} title="Record observation" sub="Enter what you measured. Leave the rest empty." width={480} footer={<><Button variant="secondary" onClick={() => setDlg(false)}>Cancel</Button><Button onClick={save}>Save observation</Button></>}>
        <div className="grid grid-cols-2 gap-4">{[['heart_rate', 'Heart rate (bpm)'], ['spo2', 'SpO₂ (%)'], ['systolic_bp', 'Systolic BP'], ['diastolic_bp', 'Diastolic BP'], ['temperature', 'Temperature (°C)'], ['respiratory_rate', 'Respiratory rate'], ['glucose', 'Blood glucose']].map(([k, l]) => <Field key={k} label={l}><Input type="number" step="any" inputMode="decimal" value={f[k] ?? ''} onChange={(e: any) => setF({ ...f, [k]: e.target.value })} /></Field>)}</div>
        <div className="mt-5"><Notice tone="neutral">Entries made here are labelled “Manual entry”. They are never shown as device readings.</Notice></div>
      </Drawer>
    </>
  );
}
