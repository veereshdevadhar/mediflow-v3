import { Activity, Bed, CalendarDays, Bot, ClipboardList, FileText, FlaskConical, HeartPulse, LayoutDashboard, Pill, Route, ShieldCheck, Siren, Stethoscope, Ticket, Users, Plug } from 'lucide-react';
const ALL = ['admin', 'doctor', 'nurse', 'receptionist', 'lab_technician', 'pharmacist'];
export const nav = [
  { id: 'overview', label: 'Overview', icon: LayoutDashboard, roles: ALL, group: 'Hospital' },
  { id: 'patients', label: 'Patient registry', icon: Users, roles: ALL, group: 'Care' },
  { id: 'journey', label: 'Patient journey', icon: Route, roles: ALL, group: 'Care' },
  { id: 'triage', label: 'Emergency triage', icon: Siren, roles: ['admin', 'doctor', 'nurse'], group: 'Care' },
  { id: 'workbench', label: 'Clinical workbench', icon: Stethoscope, roles: ['admin', 'doctor', 'nurse', 'receptionist'], group: 'Care' },
  { id: 'notes', label: 'Clinical notes', icon: FileText, roles: ['admin', 'doctor', 'nurse'], group: 'Care' },
  { id: 'appointments', label: 'Appointments', icon: CalendarDays, roles: ['admin', 'doctor', 'nurse', 'receptionist'], group: 'Flow' },
  { id: 'queue', label: 'OPD queue', icon: Ticket, roles: ['admin', 'doctor', 'nurse', 'receptionist'], group: 'Flow' },
  { id: 'beds', label: 'Beds & admissions', icon: Bed, roles: ['admin', 'doctor', 'nurse', 'receptionist'], group: 'Flow' },
  { id: 'monitoring', label: 'Patient monitoring', icon: HeartPulse, roles: ['admin', 'doctor', 'nurse'], group: 'Flow' },
  { id: 'labs', label: 'Laboratory', icon: FlaskConical, roles: ['admin', 'doctor', 'nurse', 'lab_technician'], group: 'Diagnostics' },
  { id: 'pharmacy', label: 'Medication & pharmacy', icon: Pill, roles: ['admin', 'doctor', 'nurse', 'pharmacist'], group: 'Diagnostics' },
  { id: 'workflow', label: 'AI orchestration', icon: Bot, roles: ['admin', 'doctor', 'nurse'], group: 'Intelligence' },
  { id: 'copilot', label: 'Operations copilot', icon: Activity, roles: ['admin', 'doctor'], group: 'Intelligence' },
  { id: 'audit', label: 'Audit trail', icon: ShieldCheck, roles: ['admin'], group: 'Governance' },
  { id: 'integrations', label: 'Integrations & safety', icon: Plug, roles: ['admin', 'doctor'], group: 'Governance' },
];
export type NavItem = (typeof nav)[number];
export { ClipboardList };
