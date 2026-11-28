import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router';
import { apiRequest } from '../../shared/api/client';
import { useAuth } from '../auth/context';
import { MembersPanel } from './MembersPanel';
import type { OrganizationDetail } from './types';

export function OrganizationPanel({
  organizationId,
  userId,
}: {
  organizationId: string;
  userId: string;
}) {
  const { client } = useAuth();
  const queries = useQueryClient();
  const [name, setName] = useState('');
  const path = `/organizations/${organizationId}`;
  const organization = useQuery({
    queryKey: ['organization', userId, organizationId],
    staleTime: 0,
    refetchOnWindowFocus: true,
    queryFn: ({ signal }) => apiRequest<OrganizationDetail>(client, path, { signal }),
  });
  const rename = useMutation({
    mutationFn: () =>
      apiRequest(client, path, { method: 'PATCH', body: JSON.stringify({ name: name.trim() }) }),
    onSuccess: async () => {
      await Promise.all([
        queries.invalidateQueries({ queryKey: ['organization', userId, organizationId] }),
        queries.invalidateQueries({ queryKey: ['account', userId] }),
      ]);
      setName('');
    },
  });
  function submit(event: FormEvent) {
    event.preventDefault();
    rename.mutate();
  }
  if (organization.isPending) return <p role="status">Cargando organización…</p>;
  if (organization.error)
    return (
      <p role="alert" className="form-error">
        {organization.error.message}
      </p>
    );
  const org = organization.data;
  return (
    <section className="access-card organization-panel">
      <p className="eyebrow">Organización activa</p>
      <h2>{org.name}</h2>
      <p className="muted">{org.slug}</p>
      {org.permissions.includes('hiring.manage') ? (
        <p>
          <Link className="quiet-link" to="/app/hiring">
            Selección de candidatos →
          </Link>
        </p>
      ) : !org.permissions.includes('simulation.read_own') ? (
        <p>
          <Link className="quiet-link" to="/candidate">
            Mis pruebas de selección →
          </Link>
        </p>
      ) : null}
      {org.permissions.includes('analytics.read_team') ? (
        <p>
          <Link className="quiet-link" to="/app/team">
            Ver equipo →
          </Link>
        </p>
      ) : null}
      <details>
        <summary>Identificador de la organización</summary>
        <p className="identifier">{org.id}</p>
      </details>
      {org.permissions.includes('organization.update') && (
        <details>
          <summary>Cambiar nombre</summary>
          <form className="form-stack" onSubmit={submit}>
            <label>
              Nuevo nombre
              <input
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
                maxLength={100}
              />
            </label>
            <button disabled={rename.isPending || !name.trim()}>Guardar nombre</button>
            {rename.error && (
              <p role="alert" className="form-error">
                {rename.error.message}
              </p>
            )}
          </form>
        </details>
      )}
      {org.permissions.includes('members.read') ? (
        <MembersPanel
          organizationId={organizationId}
          userId={userId}
          canManage={org.permissions.includes('members.manage')}
        />
      ) : (
        <p className="muted">Tu acceso a esta organización está activo.</p>
      )}
    </section>
  );
}
