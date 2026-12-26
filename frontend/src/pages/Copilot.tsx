import React, { useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { ArrowUp, Bot, ShieldCheck } from 'lucide-react';
import { get } from '../lib/api';
import { useLoad, words } from '../lib/hooks';
import { Badge, Button, Card, Counter, ErrorNote, Notice, PageHeader } from '../lib/ui';

const chips = ['How many patients are waiting?', 'How many beds are available?', 'Any triage escalations?', 'How many lab orders are pending?', 'Which medicines are low on stock?'];

export default function Copilot(_p: any) {
  const { data, error, reload } = useLoad<any>('/operations/copilot', { poll: 30000 });
  const [q, setQ] = useState('');
  const [log, setLog] = useState<{ q: string; a?: string; err?: string; src?: string }[]>([]);
  const end = useRef<HTMLDivElement>(null);
  async function ask(text: string) {
    const t = text.trim(); if (!t) return; setQ(''); setLog((l) => [...l, { q: t }]);
    try { const d = await get(`/operations/copilot?question=${encodeURIComponent(t)}`); setLog((l) => l.map((x, i) => i === l.length - 1 ? { ...x, a: d.answer, src: d.answer_source } : x)); }
    catch (e: any) { setLog((l) => l.map((x, i) => i === l.length - 1 ? { ...x, err: e.message } : x)); }
    setTimeout(() => end.current?.scrollIntoView({ behavior: 'smooth' }), 50);
  }
  const m = data?.metrics || {};
  return (
    <>
      <PageHeader title="Operations copilot" sub="Ask about queues, beds, labs, triage and stock. Answers use aggregate counts only, never patient details." />
      {error && <ErrorNote retry={reload}>{error}</ErrorNote>}
      <div className="grid gap-5 xl:grid-cols-[1.2fr_1fr]">
        <Card pad={false} className="flex min-h-[520px] flex-col">
          <div className="flex-1 space-y-4 overflow-y-auto p-5">
            {!log.length && <div className="grid h-full place-items-center py-10 text-center"><div><div className="mx-auto mb-3 grid h-12 w-12 place-items-center rounded-2xl bg-brand/10 text-brand"><Bot size={22} /></div><p className="font-display text-xl font-bold">What would you like to know?</p><p className="mx-auto mt-1 max-w-sm text-[13px] text-sub">Try one of these, or type your own question.</p>
              <div className="mt-5 flex flex-wrap justify-center gap-2">{chips.map((c) => <button key={c} onClick={() => ask(c)} className="rounded-full border border-line px-3.5 py-1.5 text-[13px] font-medium text-sub transition-colors hover:border-brand hover:text-brand">{c}</button>)}</div></div></div>}
            <AnimatePresence initial={false}>{log.map((x, i) => (
              <motion.div key={i} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} className="space-y-2.5">
                <div className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-brand px-4 py-2.5 text-[13.5px] text-white [[data-theme=dark]_&]:text-[#04252b]">{x.q}</div>
                {x.err ? <ErrorNote>{x.err}</ErrorNote> : x.a ? <div className="w-fit max-w-[85%] rounded-2xl rounded-bl-md bg-sunken px-4 py-2.5 text-[13.5px]">{x.a}{x.src && <span className="mt-1 block text-[10.5px] text-faint">Answered by {x.src}</span>}</div> : <div className="w-fit rounded-2xl bg-sunken px-4 py-3"><span className="flex gap-1">{[0, 1, 2].map((d) => <i key={d} className="h-1.5 w-1.5 animate-bounce rounded-full bg-faint" style={{ animationDelay: `${d * 120}ms` }} />)}</span></div>}
              </motion.div>))}</AnimatePresence><div ref={end} />
          </div>
          <form onSubmit={(e) => { e.preventDefault(); ask(q); }} className="flex gap-2 border-t border-line p-3">
            <input className="input !rounded-full !px-4" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Ask about beds, queue, labs, triage or stock" aria-label="Question" />
            <Button type="submit" className="!rounded-full !px-3.5" aria-label="Ask"><ArrowUp size={16} /></Button>
          </form>
        </Card>
        <div className="space-y-5">
          <Card title="Right now" sub="Aggregate operational counts">
            <div className="grid grid-cols-2 gap-x-6 gap-y-5">{Object.entries(m).map(([k, v]: any) => <div key={k}><p className="text-xs text-sub">{words(k)}</p><p className="font-display text-[28px] font-bold leading-tight"><Counter value={v} /></p></div>)}</div>
          </Card>
          {data?.insights?.length > 0 && <div className="space-y-2.5">{data.insights.map((x: any, i: number) => <Notice key={i} tone={x.severity === 'urgent' ? 'alert' : 'warn'}>{x.message}</Notice>)}</div>}
          <Notice tone="neutral" icon={<ShieldCheck size={16} />} title="How this works">Answers come from fixed keyword rules over live counts. No language model is used, so unsupported questions return a general snapshot. It is not a clinical assistant.</Notice>
        </div>
      </div>
    </>
  );
}
