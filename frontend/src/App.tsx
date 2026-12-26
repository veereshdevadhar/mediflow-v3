import React, { Suspense, lazy, useCallback, useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Bell, ChevronsLeft, ChevronsRight, LogOut, Menu, Moon, Search, ShieldCheck, Sun, X } from 'lucide-react';
import { get, setToken, getToken, setUnauthorizedHandler } from './lib/api';
import { ToastProvider, useLoad, useTheme } from './lib/hooks';
import { nav } from './lib/nav';
import { roleLabel } from './lib/perms';
import { Avatar, Logo, Skeleton } from './lib/ui';
import { PulseLine } from './components/Pulse';
import { CommandPalette } from './components/CommandPalette';
import { Login } from './components/Login';

const pages: Record<string, React.LazyExoticComponent<any>> = {
  overview: lazy(() => import('./pages/Overview')),
  patients: lazy(() => import('./pages/Patients')),
  journey: lazy(() => import('./pages/Journey')),
  triage: lazy(() => import('./pages/Triage')),
  workbench: lazy(() => import('./pages/Workbench')),
  notes: lazy(() => import('./pages/Notes')),
  appointments: lazy(() => import('./pages/Appointments')),
  queue: lazy(() => import('./pages/Queue')),
  beds: lazy(() => import('./pages/Beds')),
  monitoring: lazy(() => import('./pages/Monitoring')),
  labs: lazy(() => import('./pages/Labs')),
  pharmacy: lazy(() => import('./pages/Pharmacy')),
  workflow: lazy(() => import('./pages/Workflow')),
  copilot: lazy(() => import('./pages/Copilot')),
  audit: lazy(() => import('./pages/Audit')),
  integrations: lazy(() => import('./pages/Integrations')),
};

function parseHash() { const [p, id] = window.location.hash.replace(/^#\/?/, '').split('/'); return { page: p || 'overview', id: id || '' }; }

function Shell({ user, onLogout }: { user: any; onLogout: () => void }) {
  const [route, setRoute] = useState(parseHash());
  const [collapsed, setCollapsed] = useState(false);
  const [mobile, setMobile] = useState(false);
  const [palette, setPalette] = useState(false);
  const [bell, setBell] = useState(false);
  const [ring, setRing] = useState(false);
  const [navigating, setNavigating] = useState(0);
  const { theme, toggle } = useTheme();
  const allowed = useMemo(() => nav.filter((n) => n.roles.includes(user.role)), [user.role]);
  const go = useCallback((page: string, id = '') => { window.location.hash = `/${page}${id ? '/' + id : ''}`; setMobile(false); }, []);
  useEffect(() => { const h = () => setRoute(parseHash()); window.addEventListener('hashchange', h); return () => window.removeEventListener('hashchange', h); }, []);
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      const typing = /INPUT|TEXTAREA|SELECT/.test((e.target as HTMLElement)?.tagName || '');
      if ((e.ctrlKey || e.metaKey) && ['k', 's'].includes(e.key.toLowerCase())) { e.preventDefault(); setPalette((x) => !x); }
      else if (e.key === '/' && !typing) { e.preventDefault(); setPalette(true); }
    };
    window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k);
  }, []);
  const current = allowed.find((n) => n.id === route.page) || allowed[0];
  const Page: any = pages[current.id];
  const { data: tasks } = useLoad<any[]>('/workbench/tasks', { poll: 20000 });
  const urgent = (tasks || []).filter((t) => t.severity === 'urgent');
  const prevUrgent = React.useRef(0);
  useEffect(() => { if (urgent.length > prevUrgent.current) { setRing(true); const t = window.setTimeout(() => setRing(false), 1100); prevUrgent.current = urgent.length; return () => window.clearTimeout(t); } prevUrgent.current = urgent.length; }, [urgent.length]);
  useEffect(() => { setNavigating((n) => n + 1); }, [current.id]);
  // Pointer-follow spotlight for every .card (one listener, CSS does the rest).
  useEffect(() => {
    const m = (e: PointerEvent) => { const c = (e.target as HTMLElement)?.closest?.('.card') as HTMLElement | null; if (!c) return; const r = c.getBoundingClientRect(); c.style.setProperty('--mx', `${e.clientX - r.left}px`); c.style.setProperty('--my', `${e.clientY - r.top}px`); };
    window.addEventListener('pointermove', m, { passive: true }); return () => window.removeEventListener('pointermove', m);
  }, []);
  const groups = Array.from(new Set(allowed.map((n) => n.group)));
  const w = collapsed ? 76 : 264;

  const sidebar = (
    <div className="relative flex h-full flex-col overflow-hidden text-white" style={{ background: 'linear-gradient(180deg, rgb(48 10 27) 0%, rgb(30 6 18) 55%, rgb(22 5 13) 100%)' }}>
      <div className="orb-a pointer-events-none absolute -left-24 -top-24 h-64 w-64 rounded-full opacity-40 blur-3xl" style={{ background: 'rgb(var(--brand))' }} />
      <div className="orb-b pointer-events-none absolute -bottom-28 -right-20 h-64 w-64 rounded-full opacity-25 blur-3xl" style={{ background: 'rgb(var(--plum))' }} />
      <div className={`flex items-center gap-3 px-5 pb-6 pt-6 ${collapsed ? 'justify-center px-0' : ''}`}>
        <Logo size={38} />
        {!collapsed && <div><b className="font-display text-lg leading-none">MediFlow</b><div className="mt-0.5 text-[11px] text-white/45">Hospital operations</div></div>}
      </div>
      <nav className="flex-1 overflow-y-auto px-3 pb-4" aria-label="Modules">
        {groups.map((g) => (
          <div key={g} className="mb-4">
            {!collapsed && <p className="px-3 pb-1.5 text-[11px] font-semibold text-white/40">{g}</p>}
            {collapsed && <div className="mx-3 mb-2 h-px bg-white/10" />}
            {allowed.filter((n) => n.group === g).map((n) => {
              const active = current.id === n.id;
              return (
                <button key={n.id} onClick={() => go(n.id)} title={collapsed ? n.label : undefined} aria-current={active ? 'page' : undefined}
                  className={`relative mb-0.5 flex w-full items-center gap-3 rounded-lg px-3 py-2.5 text-[13.5px] font-medium transition-colors ${collapsed ? 'justify-center' : ''} ${active ? 'text-white' : 'text-white/60 hover:bg-white/5 hover:text-white'}`}>
                  {active && <motion.span layoutId="nav-active" className="absolute inset-0 rounded-lg bg-white/10 ring-1 ring-white/10" transition={{ type: 'spring', stiffness: 500, damping: 38 }} />}
                  {active && <motion.span layoutId="nav-bar" className="absolute -left-3 top-2 h-[calc(100%-1rem)] w-[3px] rounded-r bg-signal" />}
                  <n.icon size={17} className={`relative shrink-0 ${active ? 'text-signal' : ''}`} />
                  {!collapsed && <span className="relative flex-1 text-left">{n.label}</span>}
                  {!collapsed && n.id === 'triage' && urgent.some((t) => t.type === 'triage_escalation') && <span className="relative h-2 w-2 rounded-full bg-alert text-alert ping" />}
                </button>
              );
            })}
          </div>
        ))}
      </nav>
      <div className="border-t border-white/10 p-3">
        <div className={`flex items-center gap-3 rounded-lg p-2 ${collapsed ? 'justify-center' : ''}`}>
          <Avatar name={user.name} size={34} />
          {!collapsed && <div className="min-w-0 flex-1"><p className="truncate text-[13px] font-semibold">{user.name}</p><p className="text-[11px] text-white/50">{roleLabel(user.role)}</p></div>}
          {!collapsed && <button onClick={onLogout} className="rounded-md p-1.5 text-white/50 hover:bg-white/10 hover:text-white" aria-label="Sign out" title="Sign out"><LogOut size={16} /></button>}
        </div>
        <button onClick={() => setCollapsed((c) => !c)} className="mt-1 hidden w-full items-center justify-center gap-2 rounded-lg py-2 text-xs text-white/40 hover:bg-white/5 hover:text-white/70 lg:flex" aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}>
          {collapsed ? <ChevronsRight size={15} /> : <><ChevronsLeft size={15} /> Collapse</>}
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen">
      <motion.div key={navigating} className="route-bar" style={{ width: '100%' }} initial={{ scaleX: 0, opacity: 1 }} animate={{ scaleX: 1, opacity: 0 }} transition={{ scaleX: { duration: .55, ease: 'easeOut' }, opacity: { delay: .45, duration: .3 } }} />
      <aside className="fixed inset-y-0 left-0 z-30 hidden transition-[width] duration-200 lg:block" style={{ width: w }}>{sidebar}</aside>
      <AnimatePresence>
        {mobile && (
          <div className="fixed inset-0 z-50 lg:hidden">
            <motion.div className="absolute inset-0 bg-ink/60" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={() => setMobile(false)} />
            <motion.aside className="absolute inset-y-0 left-0 w-[280px]" initial={{ x: -300 }} animate={{ x: 0 }} exit={{ x: -300 }} transition={{ type: 'spring', stiffness: 400, damping: 40 }}>{sidebar}</motion.aside>
          </div>
        )}
      </AnimatePresence>
      <div className="transition-[padding] duration-200 lg:pl-[var(--w)]" style={{ ['--w' as any]: `${w}px` }}>
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-line bg-surface/85 px-4 backdrop-blur-md sm:px-6">
          <button className="btn btn-ghost !p-2 lg:hidden" onClick={() => setMobile(true)} aria-label="Open menu"><Menu size={19} /></button>
          <button onClick={() => setPalette(true)} className="group flex h-10 w-full max-w-[300px] items-center gap-2.5 rounded-lg border border-line bg-bg px-3 text-[13px] text-faint transition-colors hover:border-brand/40">
            <Search size={15} /><span className="flex-1 text-left">Search patients or modules</span><kbd className="hidden rounded border border-line px-1.5 py-0.5 text-[10px] sm:block">Ctrl K</kbd>
          </button>
          <div className="mx-2 hidden min-w-0 flex-1 items-center gap-3 md:flex" title="Hospital pulse reflects open escalations only. It is not patient data.">
            <PulseLine alerts={urgent.length} />
            <span className="num hidden whitespace-nowrap text-xs font-medium xl:block" style={{ color: urgent.length ? 'rgb(var(--alert))' : 'rgb(var(--sub))' }}>
              {urgent.length ? `${urgent.length} urgent ${urgent.length > 1 ? 'tasks' : 'task'}` : 'No urgent tasks'}
            </span>
          </div>
          <div className="ml-auto flex items-center gap-1">
            <div className="relative">
              <button className="btn btn-ghost relative !p-2.5" onClick={() => setBell((b) => !b)} aria-label={`Notifications, ${urgent.length} urgent`}>
                <Bell size={18} className={ring ? 'bell-ring' : ''} />{urgent.length > 0 && <span className="num absolute right-1 top-1 grid h-4 min-w-4 place-items-center rounded-full bg-alert px-1 text-[10px] font-bold text-white">{urgent.length}</span>}
              </button>
              <AnimatePresence>{bell && (
                <>
                  <div className="fixed inset-0 z-30" onClick={() => setBell(false)} />
                  <motion.div className="absolute right-0 top-12 z-40 w-[340px] overflow-hidden rounded-2xl border border-line bg-surface shadow-pop" initial={{ opacity: 0, y: -6, scale: .97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0 }} transition={{ duration: .14 }}>
                    <div className="flex items-center justify-between border-b border-line px-4 py-3"><b className="text-sm">Needs attention</b><button onClick={() => setBell(false)} aria-label="Close"><X size={15} className="text-faint" /></button></div>
                    <ul className="max-h-[320px] overflow-y-auto">
                      {(tasks || []).slice(0, 8).map((t: any) => (
                        <li key={t.id} className="flex gap-3 border-b border-line/60 px-4 py-3 last:border-0">
                          <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${t.severity === 'urgent' ? 'bg-alert' : 'bg-faint'}`} />
                          <div className="min-w-0"><p className="text-[13px] font-medium leading-snug">{t.title}</p><p className="text-[11px] text-faint">{(t.type || '').replaceAll('_', ' ')}</p></div>
                        </li>
                      ))}
                      {!(tasks || []).length && <li className="px-4 py-8 text-center text-sm text-sub">You're all caught up.</li>}
                    </ul>
                  </motion.div>
                </>
              )}</AnimatePresence>
            </div>
            <button className="btn btn-ghost !p-2.5" onClick={toggle} aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} theme`}>{theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}</button>
            <span className="ml-2 hidden items-center gap-1.5 rounded-full bg-ok/12 px-3 py-1.5 text-xs font-semibold text-ok sm:flex"><span className="live-dot h-1.5 w-1.5 rounded-full bg-ok" /><ShieldCheck size={13} /> Secure session</span>
          </div>
        </header>
        <main className="mx-auto max-w-[1440px] px-4 py-7 sm:px-8">
          <AnimatePresence mode="wait" initial={false}>
            <motion.div key={current.id} initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -8 }} transition={{ duration: .28, ease: [.2, .7, .2, 1] }}>
              <Suspense fallback={<div className="space-y-4"><Skeleton className="h-10 w-72" /><Skeleton className="h-40" /><Skeleton className="h-64" /></div>}>
                <Page user={user} go={go} routeId={route.id} />
              </Suspense>
            </motion.div>
          </AnimatePresence>
        </main>
      </div>
      <CommandPalette open={palette} onClose={() => setPalette(false)} nav={allowed} role={user.role} go={go} />
    </div>
  );
}

export default function App() {
  const [user, setUser] = useState<any>(null);
  const [booting, setBooting] = useState(!!getToken());
  const [notice, setNotice] = useState('');
  const logout = useCallback((msg = '') => { setToken(''); setUser(null); setNotice(msg); window.location.hash = ''; }, []);
  useEffect(() => { setUnauthorizedHandler(() => logout('Your session has expired. Sign in again to continue.')); }, [logout]);
  useEffect(() => {
    if (!getToken()) return;
    get('/auth/me').then(setUser).catch(() => setToken('')).finally(() => setBooting(false));
  }, []);
  return (
    <ToastProvider>
      {booting ? <div className="grid min-h-screen place-items-center text-sm text-sub">Loading your workspace…</div>
        : user ? <Shell user={user} onLogout={() => logout()} /> : <Login notice={notice} onLogin={(u) => { setNotice(''); setUser(u); }} />}
    </ToastProvider>
  );
}
