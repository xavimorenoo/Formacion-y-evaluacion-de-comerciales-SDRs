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
  initialOrganizationId = '',
  children,
}: {
  client: SupabaseClient;
  userId: string;
  initialOrganizationId?: string;
  children: ReactNode;
}) {
  const [requestedOrganization, setRequestedOrganization] = useState(initialOrganizationId);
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

  const selectedOrganizationId = account.data.organizations.some(
    (organization) => organization.id === requestedOrganization,
  )
    ? requestedOrganization
    : (account.data.organizations[0]?.id ?? '');

  return (
    <WorkspaceContext.Provider
      value={{
        ...account.data,
        selectedOrganizationId,
        selectOrganization: setRequestedOrganization,
      }}
    >
      {children}
    </WorkspaceContext.Provider>
  );
}
