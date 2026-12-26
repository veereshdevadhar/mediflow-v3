import React, { useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { CornerDownLeft, Search, User } from 'lucide-react';
import { useLoad, fullName } from '../lib/hooks';
import { can } from '../lib/perms';

export function CommandPalette({ open, onClose, nav, role, go }: any) {
  const [q, setQ] = useState('');
  const [i, setI] = useState(0);
  const ref = useRef<HTMLInputElement>(null);
  const { data: patients } = useLoad<any[]>(open && can(role, 'patients:read') ? '/patients' : null);
  useEffect(() => { if (open) { setQ(''); setI(0); setTimeout(() => ref.current?.focus(), 30); } }, [open]);
  const items = useMemo(() => {
    const s = q.toLowerCase().trim();
    const pages = nav.filter((n: any) => !s || n.label.toLowerCase().includes(s)).map((n: any) => ({ key: n.id, label: n.label, hint: 'Go to module', icon: n.icon, run: () => go(n.id) }));
    const pts = s ? (patients || []).filter((p: any) => `${p.mrn} ${fullName(p)} ${p.phone || ''}`.toLowerCase().includes(s)).slice(0, 6)
      .map((p: any) => ({ key: p.id, label: `${fullName(p)}`, hint: p.mrn, icon: User, run: () => go('patients', p.id) })) : [];
    return [...pts, ...pages];
  }, [q, patients, nav, go]);
  useEffect(() => setI(0), [q]);
  const pick = (it: any) => { if (it) { it.run(); onClose(); } };
  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-[80] grid place-items-start justify-items-center px-4 pt-[14vh]" role="dialog" aria-modal="true" aria-label="Search">
          <motion.div className="absolute inset-0 bg-ink/55 backdrop-blur-[3px]" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose} />
          <motion.div className="relative w-full max-w-xl overflow-hidden rounded-2xl border border-line bg-surface shadow-pop" initial={{ opacity: 0, y: -12, scale: .98 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: .16 }}>
            <div className="flex items-center gap-3 border-b border-line px-4">
              <Search size={17} className="text-faint" />
              <input ref={ref} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search patients by name, MRN or phone, or jump to a module"
                className="h-14 flex-1 bg-transparent text-[15px] outline-none placeholder:text-faint"
                onKeyDown={(e) => { if (e.key === 'ArrowDown') { e.preventDefault(); setI((x) => Math.min(items.length - 1, x + 1)); } if (e.key === 'ArrowUp') { e.preventDefault(); setI((x) => Math.max(0, x - 1)); } if (e.key === 'Enter') pick(items[i]); if (e.key === 'Escape') onClose(); }} />
              <kbd className="rounded border border-line px-1.5 py-0.5 text-[10px] text-faint">Esc</kbd>
            </div>
            <ul className="max-h-[50vh] overflow-y-auto p-2">
              {items.map((it: any, idx: number) => (
                <li key={it.key + idx}>
                  <button onMouseEnter={() => setI(idx)} onClick={() => pick(it)} className={`flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-left ${idx === i ? 'bg-brand/10' : ''}`}>
                    <it.icon size={16} className="text-brand" /><span className="flex-1 text-[13.5px] font-medium">{it.label}</span>
                    <span className="num text-xs text-faint">{it.hint}</span>{idx === i && <CornerDownLeft size={13} className="text-faint" />}
                  </button>
                </li>
              ))}
              {!items.length && <li className="px-3 py-8 text-center text-sm text-sub">No match. Try a different name or MRN.</li>}
            </ul>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}
