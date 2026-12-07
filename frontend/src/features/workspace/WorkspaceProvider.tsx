import { useState, type ReactNode } from 'react';
import type { SupabaseClient } from '@supabase/supabase-js';
import { useQuery } from '@tanstack/react-query';
import { apiRequest } from '../../shared/api/client';
import { ErrorState } from '../../shared/ui/ErrorState';
import { LoadingState } from '../../shared/ui/LoadingState';
import type { Organization, Profile } from '../account/types';
import { accountQueryKey, WorkspaceContext } from './context';

export function WorkspaceProvider({
  client,
  userId,
  routeOrganizationId = '',
  children,
}: {
  client: SupabaseClient;
  userId: string;
  routeOrganizationId?: string;
  children: ReactNode;
}) {
  const [selection, setSelection] = useState({ route: '', requested: '' });
  const account = useQuery({
    queryKey: accountQueryKey(userId),
    staleTime: 0,
    refetchOnWindowFocus: true,
    queryFn: async ({ signal }) => {
      const [profile, organizations] = await Promise.all([
        apiRequest<Profile>(client, '/me', { signal }),
        apiRequest<Organization[]>(client, '/organizations', { signal }),
      ]);
      return { profile, organizations };
    },
  });

  if (account.isPending)
    return (
      <div className="shell-feedback">
        <LoadingState label="Preparando tu espacio…" />
      </div>
    );
  if (account.error)
    return (
      <div className="shell-feedback">
        <ErrorState
          title="No hemos podido cargar tu espacio"
          description={account.error.message}
          retry={() => void account.refetch()}
        />
      </div>
    );

  const organizations = account.data.organizations;
  const route = organizations.find(({ id }) => id === routeOrganizationId)?.id ?? '';
  if (route !== selection.route) {
    setSelection({ route, requested: route || selection.requested });
  }
  const selectedOrganizationId =
    route ||
    organizations.find(({ id }) => id === selection.requested)?.id ||
    organizations[0]?.id ||
    '';

  return (
    <WorkspaceContext.Provider
      value={{
        ...account.data,
        selectedOrganizationId,
        selectOrganization: (requested) => setSelection({ route, requested }),
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}
