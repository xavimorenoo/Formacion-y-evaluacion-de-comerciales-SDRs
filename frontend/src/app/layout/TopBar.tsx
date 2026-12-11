import { useLocation, useNavigate } from 'react-router';
import { useWorkspace } from '../../features/workspace/context';
import { Brand } from '../../shared/ui/Brand';

function initials(name: string) {
  return name
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join('');
}

export function OrganizationSwitcher() {
  const { organizations, selectedOrganizationId, selectOrganization } = useWorkspace();
  const { pathname, search } = useLocation();
  const navigate = useNavigate();

  function changeOrganization(organizationId: string) {
    selectOrganization(organizationId);
    if (
      pathname.startsWith('/app/training/') ||
      pathname.startsWith('/report/') ||
      (pathname === '/app/training' && new URLSearchParams(search).has('organization'))
    ) {
      void navigate(`/app/training?organization=${encodeURIComponent(organizationId)}`, {
        replace: true,
      });
    }
  }
  return (
    <label className="organization-switcher">
      <span className="visually-hidden">Organización activa</span>
      <select
        value={selectedOrganizationId}
        onChange={(event) => changeOrganization(event.target.value)}
        disabled={!organizations.length}
      >
        {!organizations.length && <option value="">Sin organización</option>}
        {organizations.map((organization) => (
          <option value={organization.id} key={organization.id}>
            {organization.name}
          </option>
        ))}
      </select>
    </label>
  );
}

export function TopBar() {
  const { profile } = useWorkspace();
  return (
    <header className="app-topbar">
      <div className="mobile-brand">
        <Brand to="/app" />
      </div>
      <OrganizationSwitcher />
      <div className="user-summary" title={profile.email}>
        <span className="user-avatar" aria-hidden="true">
          {initials(profile.display_name) || 'P'}
        </span>
        <span className="user-name">{profile.display_name}</span>
      </div>
    </header>
  );
}
