import type { SupabaseClient } from '@supabase/supabase-js';
import { apiRequest } from '../../shared/api/client';
import { filterQuery, type Dashboard, type Filters } from './types';

export function getDashboard(
  client: SupabaseClient,
  organizationId: string,
  filters: Filters,
  signal: AbortSignal,
) {
  return apiRequest<Dashboard>(
    client,
    `/organizations/${organizationId}/analytics/me?${filterQuery(filters)}`,
    { signal },
  );
}

export const dashboardKey = (user: string, organization: string, filters: Filters) =>
  ['sdr-dashboard', user, organization, filters] as const;
