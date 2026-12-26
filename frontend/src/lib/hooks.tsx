import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { CheckCircle2, AlertTriangle, XCircle, Info, X } from 'lucide-react';
import { get } from './api';

/* ---------- data loading ---------- */
export function useLoad<T = any>(path: string | null, opts: { poll?: number } = {}) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(!!path);
  const seq = useRef(0);
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  const reload = useCallback(async (silent = false) => {
    if (!path) { setData(null); setLoading(false); return; }
    const n = ++seq.current;
    if (!silent) setLoading(true);
    try { const d = await get(path); if (alive.current && n === seq.current) { setData(d); setError(''); } }
    catch (e: any) { if (alive.current && n === seq.current) setError(e.message); }
    finally { if (alive.current && n === seq.current) setLoading(false); }
  }, [path]);
  useEffect(() => { setData(null); reload(); }, [reload]);
  useEffect(() => {
    if (!opts.poll || !path) return;
    const t = setInterval(() => { if (!document.hidden) reload(true); }, opts.poll);
    return () => clearInterval(t);
  }, [opts.poll, path, reload]);
  return { data, error, loading, reload: () => reload(false), silentReload: () => reload(true), setData };
}

/* ---------- toasts ---------- */
type Kind = 'success' | 'error' | 'warn' | 'info';
type Toast = { id: number; kind: Kind; msg: string };
const ToastCtx = createContext<(msg: string, kind?: Kind) => void>(() => {});
export const useToast = () => useContext(ToastCtx);
export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [items, setItems] = useState<Toast[]>([]);
  const push = useCallback((msg: string, kind: Kind = 'success') => {
    const id = Date.now() + Math.random();
    setItems((x) => [...x.slice(-3), { id, kind, msg }]);
    setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), kind === 'error' ? 6500 : 3800);
  }, []);
  const icon = { success: CheckCircle2, error: XCircle, warn: AlertTriangle, info: Info };
  const tone = { success: 'text-ok', error: 'text-alert', warn: 'text-warn', info: 'text-brand' };
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="pointer-events-none fixed bottom-5 right-5 z-[90] flex w-[min(380px,calc(100vw-2.5rem))] flex-col gap-2" aria-live="polite">
        <AnimatePresence>
          {items.map((t) => { const I = icon[t.kind]; return (
            <motion.div key={t.id} layout initial={{ opacity: 0, x: 40, scale: .96 }} animate={{ opacity: 1, x: 0, scale: 1 }} exit={{ opacity: 0, x: 40 }} transition={{ type: 'spring', stiffness: 420, damping: 32 }}
              className="pointer-events-auto flex items-start gap-3 rounded-xl border border-line bg-surface p-3.5 shadow-pop">
              <I size={18} className={`mt-0.5 shrink-0 ${tone[t.kind]}`} />
              <p className="flex-1 text-[13px] font-medium leading-snug">{t.msg}</p>
              <button className="text-faint hover:text-text" onClick={() => setItems((x) => x.filter((y) => y.id !== t.id))} aria-label="Dismiss"><X size={15} /></button>
            </motion.div>); })}
        </AnimatePresence>
      </div>
    </ToastCtx.Provider>
  );
}

/* ---------- misc ---------- */
export function useTheme() {
  const [theme, setTheme] = useState<'light' | 'dark'>(() => (document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light'));
  const toggle = () => {
    const next = theme === 'dark' ? 'light' : 'dark';
    setTheme(next);
    document.documentElement.classList.add('theme-anim'); window.setTimeout(() => document.documentElement.classList.remove('theme-anim'), 600);
    if (next === 'dark') document.documentElement.dataset.theme = 'dark'; else delete document.documentElement.dataset.theme;
    try { localStorage.setItem('mediflow_theme', next); } catch { /* ignore */ }
  };
  return { theme, toggle };
}
export const fmtDT = (s?: string) => (s ? s.replace('T', ' ').slice(0, 16) : '—');
export const fmtDate = (s?: string) => (s ? s.slice(0, 10) : '—');
export const words = (s?: string) => (s || '').replaceAll('_', ' ');
export const fullName = (p: any) => `${p?.first_name || ''} ${p?.last_name || ''}`.trim();
export function ageFrom(dob?: string) {
  if (!dob) return null; const d = new Date(dob); if (isNaN(+d)) return null;
  const n = new Date(); let a = n.getFullYear() - d.getFullYear(); if (n < new Date(n.getFullYear(), d.getMonth(), d.getDate())) a--; return a;
}
export function timeAgo(s?: string) {
  if (!s) return '—'; const t = new Date(s.endsWith('Z') ? s : s + 'Z').getTime(); const m = Math.round((Date.now() - t) / 60000);
  if (m < 1) return 'just now'; if (m < 60) return `${m} min ago`; if (m < 1440) return `${Math.floor(m / 60)} h ago`; return `${Math.floor(m / 1440)} d ago`;
}
