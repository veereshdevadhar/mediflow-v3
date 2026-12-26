import React, { useState } from 'react';
import { motion } from 'framer-motion';
import { ArrowRight, Lock, Mail } from 'lucide-react';
import { api, setToken } from '../lib/api';
import { Button, ErrorNote, Field, Input, Logo } from '../lib/ui';
import { HeroTrace } from './Pulse';

const demos: [string, string, string][] = [
  ['admin@mediflow.local', 'Admin@123', 'Administrator'], ['doctor@mediflow.local', 'Doctor@123', 'Doctor'], ['nurse@mediflow.local', 'Nurse@123', 'Nurse'],
  ['reception@mediflow.local', 'Reception@123', 'Reception'], ['lab@mediflow.local', 'Lab@123', 'Lab'], ['pharmacy@mediflow.local', 'Pharmacy@123', 'Pharmacy'],
];

export function Login({ onLogin, notice }: { onLogin: (u: any) => void; notice?: string }) {
  const [email, setEmail] = useState(demos[0][0]);
  const [password, setPassword] = useState(demos[0][1]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setError('');
    try { const d = await api('/auth/login', { method: 'POST', json: { email, password } }); setToken(d.access_token); onLogin(d.user); }
    catch (err: any) { setError(err.message); } finally { setBusy(false); }
  }
  return (
    <div className="grid min-h-screen lg:grid-cols-[1.15fr_1fr]">
      <div className="relative hidden flex-col justify-between overflow-hidden p-12 text-white lg:flex" style={{ background: 'linear-gradient(160deg, rgb(52 10 30), rgb(26 5 16) 70%)' }}>
        <div className="orb-a absolute -left-20 top-1/4 h-80 w-80 rounded-full opacity-40 blur-3xl" style={{ background: 'rgb(201 28 84)' }} />
        <div className="orb-b absolute -right-16 bottom-10 h-72 w-72 rounded-full opacity-30 blur-3xl" style={{ background: 'rgb(124 58 142)' }} />
        <div className="absolute inset-0 opacity-[.5]" style={{ background: 'radial-gradient(900px 500px at 15% 105%, rgb(240 98 140 / .35), transparent 60%), radial-gradient(600px 400px at 90% -10%, rgb(201 28 84 / .5), transparent 60%)' }} />
        <div className="relative flex items-center gap-3">
          <Logo size={44} />
          <span className="font-display text-xl font-bold tracking-tight">MediFlow</span>
        </div>
        <div className="relative">
          <h1 className="font-display text-[56px] font-extrabold leading-[1.02] tracking-tight">{['One patient.', 'One MRN.'].map((l, i) => <motion.span key={l} className="block" initial={{ opacity: 0, y: 24, filter: 'blur(8px)' }} animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }} transition={{ delay: .15 + i * .14, duration: .6, ease: [.2, .7, .2, 1] }}>{l}</motion.span>)}<motion.span className="text-shimmer block" initial={{ opacity: 0, y: 24, filter: 'blur(8px)' }} animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }} transition={{ delay: .45, duration: .6 }}>Connected care.</motion.span></h1>
          <div className="mt-10 h-14 max-w-lg"><HeroTrace /></div>
          <p className="mt-6 max-w-md text-[15px] leading-relaxed text-white/65">Registration, triage, diagnostics, pharmacy and beds share a single identity, so every team sees the same patient.</p>
        </div>
        <p className="relative text-xs text-white/45">Decision support only. Clinical decisions stay with licensed staff.</p>
      </div>
      <div className="grid place-items-center p-6 sm:p-12">
        <motion.form onSubmit={submit} className="w-full max-w-[400px]" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .4 }}>
          <div className="mb-8 flex items-center gap-2.5 lg:hidden"><Logo size={36} /><span className="font-display text-lg font-bold">MediFlow</span></div>
          <h2 className="text-3xl font-bold">Sign in</h2>
          <p className="mb-7 mt-1.5 text-sm text-sub">Use your hospital work account.</p>
          {notice && <div className="mb-4"><ErrorNote>{notice}</ErrorNote></div>}
          <div className="space-y-4">
            <Field label="Work email"><div className="relative"><Mail size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-faint" /><Input className="input pl-9" type="email" autoComplete="username" value={email} onChange={(e: any) => setEmail(e.target.value)} required /></div></Field>
            <Field label="Password"><div className="relative"><Lock size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-faint" /><Input className="input pl-9" type="password" autoComplete="current-password" value={password} onChange={(e: any) => setPassword(e.target.value)} required /></div></Field>
            {error && <ErrorNote>{error}</ErrorNote>}
            <Button type="submit" className="w-full !py-3" loading={busy}>Sign in <ArrowRight size={15} /></Button>
          </div>
          <div className="mt-8 border-t border-line pt-5">
            <p className="mb-2.5 text-xs font-semibold text-sub">Demo accounts (development only)</p>
            <div className="flex flex-wrap gap-1.5">{demos.map((d) => <button type="button" key={d[0]} onClick={() => { setEmail(d[0]); setPassword(d[1]); }} className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${email === d[0] ? 'border-brand bg-brand/10 text-brand' : 'border-line text-sub hover:border-brand/50'}`}>{d[2]}</button>)}</div>
            <p className="mt-3 text-[11px] text-faint">Disable demo accounts and change secrets before any shared deployment.</p>
          </div>
        </motion.form>
      </div>
    </div>
  );
}
