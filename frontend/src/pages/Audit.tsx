import React, { useState } from 'react';
import { ShieldCheck } from 'lucide-react';
import { useLoad, fmtDT, words } from '../lib/hooks';
import { Badge, Card, DataTable, ErrorNote, PageHeader, SearchBox, SkeletonRows } from '../lib/ui';

const tone = (a: string): any => /created|uploaded|signed|approved|registered/.test(a) ? 'ok' : /ack|reviewed|updated|changed|assign|discharge/.test(a) ? 'brand' : /download|viewed|queried/.test(a) ? 'neutral' : /unavailable|critical/.test(a) ? 'alert' : 'warn';

export default function Audit(_p: any) {
  const { data, loading, error, reload } = useLoad<any[]>('/audit?limit=300', { poll: 30000 });
  const [q, setQ] = useState('');
  const rows = (data || []).filter((r) => `${r.actor} ${r.action} ${r.resource_type} ${r.resource_id}`.toLowerCase().includes(q.toLowerCase()));
  return (
    <>
      <PageHeader title="Audit trail" sub="Who did what, and when. Records are read-only and newest first." />
      <Card pad={false}>
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line p-4"><SearchBox value={q} onChange={setQ} placeholder="Filter by person, action or record" className="w-full sm:w-96" /><span className="flex items-center gap-1.5 text-xs text-sub"><ShieldCheck size={13} />{rows.length} events shown</span></div>
        {error ? <div className="p-4"><ErrorNote retry={reload}>{error}</ErrorNote></div> : loading && !data ? <SkeletonRows n={8} /> :
          <DataTable rows={rows} columns={[
            { key: 'created_at', label: 'Time', render: (r) => <span className="num whitespace-nowrap text-sub">{fmtDT(r.created_at)}</span> },
            { key: 'actor', label: 'Person', render: (r) => <div><p className="font-medium">{r.actor}</p><p className="text-xs text-sub">{words(r.role)}</p></div> },
            { key: 'action', label: 'Action', render: (r) => <Badge tone={tone(r.action)}>{r.action}</Badge> },
            { key: 'resource_type', label: 'Record', render: (r) => <div><p>{words(r.resource_type)}</p><p className="num text-xs text-sub">{r.resource_id || ''}</p></div> },
            { key: 'details', label: 'Details', render: (r) => Object.keys(r.details || {}).length ? <code className="block max-w-[260px] truncate text-xs text-sub" title={JSON.stringify(r.details)}>{JSON.stringify(r.details)}</code> : <span className="text-faint">—</span> }]} />}
      </Card>
    </>
  );
}
