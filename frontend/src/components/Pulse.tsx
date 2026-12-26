import React from 'react';

// One heartbeat period, drawn left to right. Decorative: it reflects the hospital's alert state, never patient data.
const beat = (x: number) => `L${x + 30},20 L${x + 36},20 L${x + 40},14 L${x + 44},20 L${x + 52},20 L${x + 56},34 L${x + 60},2 L${x + 65},26 L${x + 69},20 L${x + 82},20 L${x + 90},15 L${x + 98},20`;
const path = (n: number, w: number) => `M0,20 ${Array.from({ length: n }, (_, i) => beat(i * w)).join(' ')} L${n * w},20`;

export function PulseLine({ alerts = 0, height = 36 }: { alerts?: number; height?: number }) {
  const urgent = alerts > 0;
  const speed = urgent ? 2.2 : 6; // faster when escalations are open
  const color = urgent ? 'rgb(var(--alert))' : 'rgb(var(--signal))';
  const d = path(4, 100);
  return (
    <div className="relative min-w-0 flex-1 overflow-hidden" style={{ height, maskImage: 'linear-gradient(90deg,transparent,#000 14%,#000 86%,transparent)' }}
      role="img" aria-label={urgent ? `Hospital pulse: ${alerts} open escalation${alerts > 1 ? 's' : ''}` : 'Hospital pulse: no open escalations'}>
      <div className="pulse-track flex h-full" style={{ ['--pulse-speed' as any]: `${speed}s` }}>
        {[0, 1].map((i) => (
          <svg key={i} className="h-full w-1/2 shrink-0" viewBox="0 0 400 40" preserveAspectRatio="none">
            <path d={d} fill="none" stroke={color} strokeWidth="2" vectorEffect="non-scaling-stroke" strokeLinejoin="round" strokeLinecap="round" />
          </svg>
        ))}
      </div>
    </div>
  );
}

export function HeroTrace() {
  const d = path(6, 100);
  return (
    <svg viewBox="0 0 600 40" className="w-full" preserveAspectRatio="none" aria-hidden>
      <path d={d} className="draw" fill="none" stroke="rgb(var(--signal))" strokeWidth="1.6" vectorEffect="non-scaling-stroke" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}
