// Mirrors backend ROLE_PERMISSIONS so the UI only offers actions the API will accept.
// The backend remains the source of truth; this is for presentation only.
const P: Record<string, string[]> = {
  admin: ['*'],
  doctor: ['patients:read','patients:write','triage:read','triage:write','notes:write','labs:read','labs:write','prescriptions:read','prescriptions:write','inventory:read','beds:read','admissions:write','vitals:read','vitals:write','queue:read','queue:write','ops:read','attachments:read','attachments:write','appointments:read','appointments:write'],
  nurse: ['patients:read','patients:write','triage:read','triage:write','notes:write','labs:read','prescriptions:read','inventory:read','beds:read','admissions:write','vitals:read','vitals:write','queue:read','queue:write','attachments:read','attachments:write','appointments:read','appointments:write'],
  receptionist: ['patients:read','patients:write','queue:read','queue:write','beds:read','admissions:write','appointments:read','appointments:write'],
  lab_technician: ['patients:read','labs:read','labs:write','attachments:read','attachments:write'],
  pharmacist: ['patients:read','prescriptions:read','prescriptions:dispense','inventory:read','inventory:write'],
};
export const can = (role: string, perm: string) => { const p = P[role] || []; return p.includes('*') || p.includes(perm); };
export const roleLabel = (r: string) => ({ admin: 'Administrator', doctor: 'Doctor', nurse: 'Nurse', receptionist: 'Reception', lab_technician: 'Lab technician', pharmacist: 'Pharmacist' } as any)[r] || r;
