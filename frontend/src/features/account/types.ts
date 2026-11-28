import type { components } from '../../shared/api/schema';

export type Profile = components['schemas']['ProfileResponse'];
export type Organization = components['schemas']['OrganizationResponse'];
export type OrganizationDetail = components['schemas']['OrganizationDetail'];
export type Member = components['schemas']['MemberResponse'];
export type Role = components['schemas']['Role'];
export const roleLabels: Record<Role, string> = {
  OrganizationAdmin: 'Administrador',
  SalesManager: 'Responsable comercial',
  Coach: 'Formador',
  SDR: 'Comercial',
  Candidate: 'Candidato',
};
