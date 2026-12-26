import React, { useEffect, useRef, useState } from 'react';
import { AnimatePresence, animate, motion, useInView } from 'framer-motion';
import { ClipboardList, Loader2, Search, X, AlertCircle } from 'lucide-react';

type Tone = 'neutral' | 'ok' | 'warn' | 'alert' | 'brand';
const toneCls: Record<Tone, string> = {
  neutral: 'bg-sunken text-sub',
  ok: 'bg-ok/12 text-ok',
  warn: 'bg-warn/15 text-warn',
  alert: 'bg-alert/12 text-alert',
  brand: 'bg-brand/12 text-brand',
};
export const Badge = ({ tone = 'neutral', dot, children }: { tone?: Tone; dot?: boolean; children: React.ReactNode }) => (
  <span className={`badge ${toneCls[tone]}`}>{dot && <i className="h-1.5 w-1.5 rounded-full bg-current" />}{children}</span>
);
export function statusTone(s?: string): Tone {
  const v = (s || '').toLowerCase();
  if (/critical|awaiting|emergency|failed|danger|occupied|expired|rejected/.test(v)) return 'alert';
  if (/pending|draft|waiting|requested|cleaning|ordered|low|high|review|warn/.test(v)) return 'warn';
  if (/signed|resulted|completed|discharged|available|within|reviewed|acknowledged|admitted|approved|accepted|called|collected|consult/.test(v)) return 'ok';
  return 'neutral';
}

export function Button({ variant = 'primary', size, loading, children, className = '', ...rest }: any) {
  return (
    <button type="button" className={`btn btn-${variant} ${size === 'sm' ? 'btn-sm' : ''} ${className}`} disabled={loading || rest.disabled} {...rest}>
      {loading && <Loader2 size={14} className="animate-spin" />}{children}
    </button>
  );
}
export const Field = ({ label, hint, children, className = '' }: any) => (
  <label className={`block min-w-0 ${className}`}>
    {label && <span className="label">{label}</span>}{children}
    {hint && <span className="mt-1 block text-[11px] text-faint">{hint}</span>}
  </label>
);
export const Input = React.forwardRef<HTMLInputElement, any>((p, ref) => <input ref={ref} className="input" {...p} />);
export const Textarea = (p: any) => <textarea className="input min-h-[84px] resize-y" {...p} />;
export function Select({ options, ...p }: any) {
  return <select className="input" {...p}>{options.map((o: any) => Array.isArray(o) ? <option key={o[0]} value={o[0]}>{o[1]}</option> : <option key={o} value={o}>{o}</option>)}</select>;
}

export function Card({ title, sub, action, children, className = '', pad = true }: any) {
  return (
    <motion.section className={`card ${className}`} initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ type: 'spring', stiffness: 240, damping: 28 }}>
      {(title || action) && (
        <header className="flex items-start justify-between gap-3 px-5 pt-4">
          <div className="min-w-0"><h3 className="text-[15px] font-semibold">{title}</h3>{sub && <p className="mt-0.5 text-xs text-sub">{sub}</p>}</div>
          {action}
        </header>
      )}
      <div className={pad ? 'p-5' : ''}>{children}</div>
    </motion.section>
  );
}

export function PageHeader({ title, sub, actions }: { title: string; sub?: string; actions?: React.ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <motion.div initial={{ opacity: 0, y: 10, filter: 'blur(6px)' }} animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }} transition={{ duration: .45, ease: [.2, .7, .2, 1] }}>
        <h1 className="text-[28px] font-bold leading-tight sm:text-[32px]">{title}</h1>{sub && <p className="mt-1 max-w-2xl text-[13.5px] text-sub">{sub}</p>}
      </motion.div>
      {actions && <motion.div className="flex flex-wrap items-center gap-2" initial={{ opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: .12, duration: .4 }}>{actions}</motion.div>}
    </div>
  );
}

export function Empty({ title = 'Nothing here yet', hint, action }: { title?: string; hint?: string; action?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 px-6 py-10 text-center">
      <div className="grid h-11 w-11 place-items-center rounded-2xl bg-sunken text-faint"><ClipboardList size={20} /></div>
      <p className="text-sm font-semibold">{title}</p>
      {hint && <p className="max-w-xs text-xs text-sub">{hint}</p>}
      {action}
    </div>
  );
}
export const ErrorNote = ({ children, retry }: { children: React.ReactNode; retry?: () => void }) => (
  <div className="flex items-start gap-2.5 rounded-xl border border-alert/25 bg-alert/8 p-3 text-[13px] text-alert" role="alert">
    <AlertCircle size={16} className="mt-0.5 shrink-0" /><span className="flex-1">{children}</span>
    {retry && <button className="font-semibold underline" onClick={retry}>Retry</button>}
  </div>
);
export const Skeleton = ({ className = '' }: { className?: string }) => <div className={`skeleton ${className}`} />;
export const SkeletonRows = ({ n = 4 }: { n?: number }) => <div className="space-y-2 p-4">{Array.from({ length: n }).map((_, i) => <Skeleton key={i} className="h-11" />)}</div>;

/* ---------- animated number (runs once when it scrolls into view) ---------- */
export function Counter({ value, className = '' }: { value: any; className?: string }) {
  const ref = useRef<HTMLSpanElement>(null);
  const inView = useInView(ref, { once: true });
  const prev = useRef(0);
  const n = Number(value);
  useEffect(() => {
    if (!inView || !Number.isFinite(n) || !ref.current) return;
    const c = animate(prev.current, n, { duration: .9, ease: [.2, .7, .2, 1], onUpdate: (v) => { if (ref.current) ref.current.textContent = String(Math.round(v)); } });
    prev.current = n; return () => c.stop();
  }, [n, inView]);
  return <span ref={ref} className={`num ${className}`}>{Number.isFinite(n) ? 0 : (value ?? '—')}</span>;
}

export function Ring({ value, max, size = 92, stroke = 10, color = 'rgb(var(--brand))', children }: any) {
  const r = (size - stroke) / 2, c = 2 * Math.PI * r, pct = max ? Math.min(1, value / max) : 0;
  return (
    <div className="relative grid place-items-center" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="rgb(var(--sunken))" strokeWidth={stroke} />
        <motion.circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke={color} strokeWidth={stroke} strokeLinecap="round" strokeDasharray={c}
          initial={{ strokeDashoffset: c }} animate={{ strokeDashoffset: c * (1 - pct) }} transition={{ duration: 1, ease: [.2, .7, .2, 1] }} />
      </svg>
      <div className="absolute inset-0 grid place-items-center text-center">{children}</div>
    </div>
  );
}

export function Sparkline({ values, color = 'rgb(var(--brand))', w = 120, h = 36, fill = true }: { values: number[]; color?: string; w?: number; h?: number; fill?: boolean }) {
  const v = values.filter((x) => Number.isFinite(x));
  if (v.length < 2) return <div className="grid place-items-center text-[11px] text-faint" style={{ width: w, height: h }}>need 2+ readings</div>;
  const min = Math.min(...v), max = Math.max(...v), span = max - min || 1;
  const pts = v.map((y, i) => [(i / (v.length - 1)) * (w - 4) + 2, h - 3 - ((y - min) / span) * (h - 8)]);
  const d = pts.map((p, i) => `${i ? 'L' : 'M'}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(' ');
  const id = useRef('sp' + Math.random().toString(36).slice(2)).current;
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} aria-hidden>
      <defs><linearGradient id={id} x1="0" x2="0" y1="0" y2="1"><stop offset="0" stopColor={color} stopOpacity=".28" /><stop offset="1" stopColor={color} stopOpacity="0" /></linearGradient></defs>
      {fill && <path d={`${d} L${w - 2},${h} L2,${h} Z`} fill={`url(#${id})`} />}
      <path d={d} fill="none" stroke={color} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx={pts[pts.length - 1][0]} cy={pts[pts.length - 1][1]} r="3" fill={color} />
    </svg>
  );
}

export function Avatar({ name, size = 36, tone }: { name: string; size?: number; tone?: string }) {
  const ini = (name || '?').split(/\s+/).filter(Boolean).slice(0, 2).map((x) => x[0]).join('').toUpperCase();
  let h = 0; for (const ch of name || '') h = (h * 31 + ch.charCodeAt(0)) % 360;
  const hue = (330 + (h % 80)) % 360;
  return <div className="grid shrink-0 place-items-center rounded-full font-display font-bold text-white" style={{ width: size, height: size, fontSize: size * .38, background: tone || `linear-gradient(135deg,hsl(${hue} 62% 44%),hsl(${(hue + 24) % 360} 68% 30%))` }}>{ini}</div>;
}

export function Tabs({ tabs, value, onChange, id }: { tabs: [string, string, number?][]; value: string; onChange: (v: string) => void; id: string }) {
  return (
    <div className="flex gap-1 overflow-x-auto rounded-xl bg-sunken p-1" role="tablist">
      {tabs.map(([k, label, count]) => (
        <button key={k} role="tab" aria-selected={value === k} onClick={() => onChange(k)} className={`relative whitespace-nowrap rounded-lg px-3 py-1.5 text-[13px] font-semibold transition-colors ${value === k ? 'text-text' : 'text-sub hover:text-text'}`}>
          {value === k && <motion.span layoutId={`tab-${id}`} className="absolute inset-0 rounded-lg bg-surface shadow-sm" transition={{ type: 'spring', stiffness: 500, damping: 36 }} />}
          <span className="relative">{label}{count != null && <span className="num ml-1.5 text-xs text-faint">{count}</span>}</span>
        </button>
      ))}
    </div>
  );
}

export function SearchBox({ value, onChange, placeholder, className = '' }: any) {
  return (
    <div className={`relative ${className}`}>
      <Search size={15} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-faint" />
      <input className="input pl-9" value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder} aria-label={placeholder} />
    </div>
  );
}

export function Drawer({ open, onClose, title, sub, children, width = 640, footer }: any) {
  useEffect(() => {
    if (!open) return; const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose(); window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k);
  }, [open, onClose]);
  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-[70] !m-0" role="dialog" aria-modal="true" aria-label={title}>
          <motion.div className="absolute inset-0 bg-ink/50 backdrop-blur-[3px]" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose} />
          <motion.aside className="absolute right-0 top-0 flex h-full w-full flex-col bg-surface shadow-pop" style={{ maxWidth: width }}
            initial={{ x: '100%' }} animate={{ x: 0 }} exit={{ x: '100%' }} transition={{ type: 'spring', stiffness: 380, damping: 40 }}>
            <header className="flex items-start justify-between gap-4 border-b border-line px-6 py-4">
              <div className="min-w-0"><h2 className="truncate text-xl font-bold">{title}</h2>{sub && <p className="mt-0.5 text-xs text-sub">{sub}</p>}</div>
              <button className="btn btn-ghost !p-2" onClick={onClose} aria-label="Close panel"><X size={18} /></button>
            </header>
            <div className="flex-1 overflow-y-auto px-6 py-5">{children}</div>
            {footer && <footer className="flex justify-end gap-2 border-t border-line bg-sunken/50 px-6 py-3.5">{footer}</footer>}
          </motion.aside>
        </div>
      )}
    </AnimatePresence>
  );
}

export function Notice({ tone = 'brand', icon, title, children }: { tone?: Tone; icon?: React.ReactNode; title?: string; children: React.ReactNode }) {
  const bd = { brand: 'border-brand/25 bg-brand/8', warn: 'border-warn/30 bg-warn/10', alert: 'border-alert/30 bg-alert/8', ok: 'border-ok/30 bg-ok/8', neutral: 'border-line bg-sunken' }[tone];
  return (
    <div className={`flex items-start gap-3 rounded-xl border p-3.5 text-[13px] ${bd}`}>
      {icon && <span className="mt-0.5 shrink-0">{icon}</span>}
      <div className="min-w-0">{title && <p className="font-semibold">{title}</p>}<div className="text-sub">{children}</div></div>
    </div>
  );
}

export function ChipInput({ value, onChange, placeholder }: { value: string[]; onChange: (v: string[]) => void; placeholder?: string }) {
  const [t, setT] = useState('');
  const add = () => { const v = t.trim(); if (v && !value.includes(v)) onChange([...value, v]); setT(''); };
  return (
    <div className="input flex min-h-[40px] flex-wrap items-center gap-1.5 !py-1.5 focus-within:border-brand focus-within:ring-4 focus-within:ring-brand/15">
      {value.map((c) => <span key={c} className="badge bg-brand/12 text-brand">{c}<button type="button" onClick={() => onChange(value.filter((x) => x !== c))} aria-label={`Remove ${c}`}><X size={12} /></button></span>)}
      <input className="min-w-[110px] flex-1 border-0 bg-transparent p-0 text-[13px] shadow-none outline-none ring-0 placeholder:text-faint focus:outline-none focus-visible:!outline-none" value={t} placeholder={value.length ? '' : placeholder}
        onChange={(e) => setT(e.target.value)} onBlur={add} onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ',') { e.preventDefault(); add(); } if (e.key === 'Backspace' && !t && value.length) onChange(value.slice(0, -1)); }} />
    </div>
  );
}

export function DataTable({ rows, columns, empty, onRow }: { rows: any[]; columns: { key: string; label: string; render?: (r: any) => React.ReactNode; className?: string }[]; empty?: React.ReactNode; onRow?: (r: any) => void }) {
  if (!rows?.length) return <>{empty || <Empty />}</>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[560px] border-collapse text-[13px]">
        <thead><tr className="border-b border-line bg-sunken/60">{columns.map((c) => <th key={c.key} className="th">{c.label}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <motion.tr key={r.id || i} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: Math.min(i, 12) * .03, duration: .3 }} className={`border-b border-line/60 last:border-0 row-hover ${onRow ? 'cursor-pointer' : ''}`} onClick={() => onRow?.(r)}>
              {columns.map((c) => <td key={c.key} className={`td ${c.className || ''}`}>{c.render ? c.render(r) : typeof r[c.key] === 'object' && r[c.key] !== null ? JSON.stringify(r[c.key]) : String(r[c.key] ?? '—')}</td>)}
            </motion.tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function PatientSelect({ patients, value, onChange, label = 'Patient (MRN)', ...rest }: any) {
  return (
    <Field label={label}>
      <Select value={value} onChange={(e: any) => onChange(e.target.value, (patients || []).find((p: any) => p.id === e.target.value))} {...rest}
        options={[['', 'Select a registered patient'], ...(patients || []).map((p: any) => [p.id, `${p.mrn} · ${p.first_name} ${p.last_name}`.trim()])]} />
    </Field>
  );
}


/** MediFlow mark: rounded crimson tile, a cross whose arm carries an ECG blip. */
export function Logo({ size = 38, beat = true }: { size?: number; beat?: boolean }) {
  return (
    <div className={`relative grid shrink-0 place-items-center rounded-xl ${beat ? 'heartbeat' : ''}`} style={{ width: size, height: size, background: 'linear-gradient(145deg, rgb(var(--signal)), rgb(var(--brand)) 55%, rgb(var(--plum)))', boxShadow: '0 8px 22px -8px rgb(var(--brand) / .9), inset 0 1px 0 rgb(255 255 255 / .35)' }}>
      <svg width={size * .58} height={size * .58} viewBox="0 0 24 24" fill="none" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round">
        <path d="M12 3.5v17" /><path d="M2.5 12h5.2l1.6-3.4 2.4 7 1.8-3.6h8" />
      </svg>
    </div>
  );
}

/** Staggered entrance for lists of blocks. Wrap children in <Item>. */
export const stagger = { hidden: {}, show: { transition: { staggerChildren: .055, delayChildren: .04 } } };
export const rise = { hidden: { opacity: 0, y: 14 }, show: { opacity: 1, y: 0, transition: { type: 'spring', stiffness: 260, damping: 26 } } };
export function Stagger({ children, className = '' }: any) { return <motion.div className={className} variants={stagger} initial="hidden" animate="show">{children}</motion.div>; }
export function Item({ children, className = '' }: any) { return <motion.div className={className} variants={rise}>{children}</motion.div>; }
