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

export function TopBar() {
  const { profile, organizations, selectedOrganizationId, selectOrganization } = useWorkspace();
  return (
    <header className="app-topbar">
      <div className="mobile-brand">
        <Brand to="/app" />
      </div>
      <label className="organization-switcher">
        <span className="visually-hidden">Organización activa</span>
        <select
          value={selectedOrganizationId}
          onChange={(event) => selectOrganization(event.target.value)}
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
      <div className="user-summary" title={profile.email}>
        <span className="user-avatar" aria-hidden="true">
          {initials(profile.display_name) || 'P'}
        </span>
        <span className="user-name">{profile.display_name}</span>
      </div>
    </header>
  );
}
