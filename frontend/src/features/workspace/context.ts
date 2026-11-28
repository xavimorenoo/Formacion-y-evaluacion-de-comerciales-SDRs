import { createContext, useContext } from 'react';
import type { Organization, Profile } from '../account/types';

export interface WorkspaceValue {
  profile: Profile;
  organizations: Organization[];
  selectedOrganizationId: string;
  selectOrganization: (organizationId: string) => void;
}

export const WorkspaceContext = createContext<WorkspaceValue | null>(null);

export const accountQueryKey = (userId: string) => ['account', userId] as const;

export function useWorkspace(): WorkspaceValue {
  const value = useContext(WorkspaceContext);
  if (!value) throw new Error('WorkspaceContext no está disponible.');
  return value;
}
