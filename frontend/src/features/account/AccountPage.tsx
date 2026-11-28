import { type FormEvent } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Link, useOutletContext } from 'react-router';
import { apiRequest } from '../../shared/api/client';
import { useAuth } from '../auth/context';
import { accountQueryKey, useWorkspace } from '../workspace/context';
import { ProfilePanel } from './ProfilePanel';
import { OrganizationPanel } from './OrganizationPanel';
import { SupportPanel } from './SupportPanel';
import type { Organization } from './types';

export function AccountPage() {
  const { client, session } = useAuth();
  const { logout } = useOutletContext<{ logout: () => Promise<void> }>();
  const { profile, organizations, selectedOrganizationId, selectOrganization } = useWorkspace();
  const queries = useQueryClient();
  const userId = session?.user.id ?? '';
  const create = useMutation({
    mutationFn: (data: { name: string; slug: string }) =>
      apiRequest<Organization>(client, '/organizations', {
        method: 'POST',
        body: JSON.stringify(data),
      }),
    onSuccess: async (org) => {
      await queries.invalidateQueries({ queryKey: accountQueryKey(userId) });
      selectOrganization(org.id);
    },
  });
  function newOrganization(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    create.mutate({ name: String(data.get('name')), slug: String(data.get('slug')) });
  }
  return (
    <>
      <title>Pein · Mi espacio</title>
      <header className="content-heading account-heading">
        <div>
          <h1>Tu cuenta, tu equipo.</h1>
          <p>Gestiona tu perfil y el acceso a tus organizaciones.</p>
        </div>
        <button className="secondary-button mobile-account-logout" onClick={() => void logout()}>
          Cerrar sesión
        </button>
      </header>
      <div className="account-grid">
        <section className="access-card">
          <h2>Pein en tu dispositivo</h2>
          <p>La ayuda se abre en otra pestaña para conservar tu sesión y tu trabajo actual.</p>
          <Link to="/install" target="_blank" rel="noopener noreferrer">
            Instalar y conexión (nueva pestaña)
          </Link>
        </section>
        <ProfilePanel profile={profile} />
        <section className="access-card">
          <h2>Mis organizaciones</h2>
          {organizations.length ? (
            <label>
              Organización activa
              <select
                value={selectedOrganizationId}
                onChange={(event) => selectOrganization(event.target.value)}
              >
                {organizations.map((organization) => (
                  <option value={organization.id} key={organization.id}>
                    {organization.name}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <p className="muted">
              Todavía no perteneces a una organización. Puedes crear una o compartir tu
              identificador con su administrador.
            </p>
          )}
          <details>
            <summary>Crear una organización</summary>
            <form className="form-stack" onSubmit={newOrganization}>
              <label>
                Nombre de la organización
                <input name="name" required maxLength={100} />
              </label>
              <label>
                Identificador de la organización
                <input
                  name="slug"
                  required
                  maxLength={80}
                  pattern="[a-z0-9]+(-[a-z0-9]+)*"
                  placeholder="mi-equipo"
                />
              </label>
              <small>Usa letras minúsculas, números y guiones.</small>
              <button disabled={create.isPending}>Crear organización</button>
              {create.error && (
                <p role="alert" className="form-error">
                  {create.error.message}
                </p>
              )}
            </form>
          </details>
        </section>
      </div>
      {selectedOrganizationId && (
        <OrganizationPanel
          key={selectedOrganizationId}
          organizationId={selectedOrganizationId}
          userId={userId}
        />
      )}
      {profile.platform_roles.includes('SuperAdmin') && <SupportPanel />}
    </>
  );
}
