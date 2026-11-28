import type { SupabaseClient } from '@supabase/supabase-js';
import { apiRequest } from '../../shared/api/client';
import { filterQuery, type Filters } from '../dashboard/types';
import type { Assignment, Detail, Team } from './types';

const path = (organization: string) => `/organizations/${organization}/analytics/team`;
export const teamKey = (
  user: string,
  organization: string,
  participant: string,
  filters: Filters,
  search: string,
  assignmentPage: number,
) => ['team-dashboard', user, organization, participant, filters, search, assignmentPage] as const;

export function getTeam(
  client: SupabaseClient,
  organization: string,
  filters: Filters,
  search: string,
  assignmentPage: number,
  signal: AbortSignal,
) {
  const query = new URLSearchParams(filterQuery(filters));
  query.set('search', search);
  query.set('assignment_page', String(assignmentPage));
  return apiRequest<Team>(client, `${path(organization)}?${query}`, { signal });
}
export function getDetail(
  client: SupabaseClient,
  organization: string,
  participant: string,
  filters: Filters,
  signal: AbortSignal,
) {
  return apiRequest<Detail>(
    client,
    `${path(organization)}/${participant}?${filterQuery(filters)}`,
    { signal },
  );
}
export function createAssignment(
  client: SupabaseClient,
  organization: string,
  participant: string,
  version: string,
  due: string | null,
) {
  return apiRequest<Assignment>(client, `${path(organization)}/assignments`, {
    method: 'POST',
    body: JSON.stringify({
      participant_membership_id: participant,
      scenario_version_id: version,
      due_at: due,
    }),
  });
}
export function cancelAssignment(client: SupabaseClient, organization: string, assignment: string) {
  return apiRequest<Assignment>(client, `${path(organization)}/assignments/${assignment}/cancel`, {
    method: 'PATCH',
  });
}
