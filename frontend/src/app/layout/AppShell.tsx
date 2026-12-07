import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Navigate, Outlet, useLocation, useParams, useSearchParams } from 'react-router';
import type { OrganizationDetail } from '../../features/account/types';
import { useAuth } from '../../features/auth/context';
import { WorkspaceProvider } from '../../features/workspace/WorkspaceProvider';
import { useWorkspace } from '../../features/workspace/context';
import { apiRequest } from '../../shared/api/client';
import { MobileNavigation } from './MobileNavigation';
import { Sidebar } from './Sidebar';
import { TopBar } from './TopBar';
import { managementNavigation } from './navigation';
import './workspace.css';

export function AppShell() {
  const { client, session } = useAuth();
  const { organizationId } = useParams();
  const [search] = useSearchParams();
  if (!session) return <Navigate to="/login" replace />;
  return (
    <WorkspaceProvider
      client={client}
      userId={session.user.id}
      initialOrganizationId={organizationId ?? search.get('organization') ?? ''}
    >
      <ShellContent />
    </WorkspaceProvider>
  );
}

function ShellContent() {
  const { client, session } = useAuth();
  const { selectedOrganizationId } = useWorkspace();
  const { pathname } = useLocation();
  const fullWidth = pathname.startsWith('/app/training') || pathname.startsWith('/report/');
  const organization = useQuery({
    queryKey: ['organization', session?.user.id, selectedOrganizationId],
    enabled: Boolean(selectedOrganizationId && session),
    refetchOnWindowFocus: true,
    queryFn: ({ signal }) =>
      apiRequest<OrganizationDetail>(client, `/organizations/${selectedOrganizationId}`, {
        signal,
      }),
  });
  const permissions = new Set<string>(organization.isSuccess ? organization.data.permissions : []);
  const management = managementNavigation.filter((item) => permissions.has(item.permission));

  const [logoutError, setLogoutError] = useState('');
  async function logout() {
    setLogoutError('');
    const { error } = await client.auth.signOut({ scope: 'local' });
    if (error) setLogoutError('No se pudo cerrar la sesión. Inténtalo de nuevo.');
  }
  return (
    <div className="app-shell practice-shell">
      <a className="skip-link" href="#main-content">
        Saltar al contenido
      </a>
      <Sidebar management={management} />
      <div className="app-frame">
        <TopBar />
        {logoutError && (
          <p role="alert" className="shell-alert">
            {logoutError}
          </p>
        )}
        <main
          className={fullWidth ? 'app-content app-content-wide' : 'app-content'}
          id="main-content"
        >
          <Outlet context={{ logout }} />
        </main>
      </div>
      <MobileNavigation management={management} />
    </div>
  );
}
