import { useState } from 'react';
import { Navigate, Outlet } from 'react-router';
import { useAuth } from '../../features/auth/context';
import { WorkspaceProvider } from '../../features/workspace/WorkspaceProvider';
import { MobileNavigation } from './MobileNavigation';
import { Sidebar } from './Sidebar';
import { TopBar } from './TopBar';

export function AppShell() {
  const { client, session } = useAuth();
  if (!session) return <Navigate to="/login" replace />;
  return (
    <WorkspaceProvider client={client} userId={session.user.id}>
      <ShellContent />
    </WorkspaceProvider>
  );
}

function ShellContent() {
  const { client } = useAuth();
  const [logoutError, setLogoutError] = useState('');
  async function logout() {
    setLogoutError('');
    const { error } = await client.auth.signOut({ scope: 'local' });
    if (error) setLogoutError('No se pudo cerrar la sesión. Inténtalo de nuevo.');
  }
  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        Saltar al contenido
      </a>
      <Sidebar logout={() => void logout()} />
      <div className="app-frame">
        <TopBar />
        {logoutError && (
          <p role="alert" className="shell-alert">
            {logoutError}
          </p>
        )}
        <main className="app-content" id="main-content">
          <Outlet context={{ logout }} />
        </main>
      </div>
      <MobileNavigation />
    </div>
  );
}
