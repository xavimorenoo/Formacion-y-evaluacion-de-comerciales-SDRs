import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiRequest } from '../../shared/api/client';
import { useAuth } from '../auth/context';
import { roleLabels, type Member, type Role } from './types';

function RoleFields({ roles, onChange }: { roles: Role[]; onChange: (roles: Role[]) => void }) {
  function toggle(role: Role, checked: boolean) {
    if (!checked) return onChange(roles.filter((value) => value !== role));
    onChange(
      role === 'Candidate'
        ? ['Candidate']
        : [...roles.filter((value) => value !== 'Candidate'), role],
    );
  }
  return (
    <fieldset>
      <legend>Roles</legend>
      {(Object.keys(roleLabels) as Role[]).map((role) => (
        <label className="check-label" key={role}>
          <input
            type="checkbox"
            checked={roles.includes(role)}
            onChange={(e) => toggle(role, e.target.checked)}
          />
          {roleLabels[role]}
        </label>
      ))}
    </fieldset>
  );
}

function MemberEditor({
  member,
  save,
  pending,
}: {
  member: Member;
  save: (member: Member) => void;
  pending: boolean;
}) {
  const [roles, setRoles] = useState<Role[]>(member.roles);
  const [active, setActive] = useState(member.active);
  return (
    <details>
      <summary>Editar acceso de {member.display_name}</summary>
      <form
        className="form-stack"
        onSubmit={(event) => {
          event.preventDefault();
          save({ ...member, roles, active });
        }}
      >
        <RoleFields roles={roles} onChange={setRoles} />
        <label className="check-label">
          <input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} />
          Acceso activo
        </label>
        <button disabled={pending || !roles.length}>Guardar acceso</button>
      </form>
    </details>
  );
}

export function MembersPanel({
  organizationId,
  userId,
  canManage,
}: {
  organizationId: string;
  userId: string;
  canManage: boolean;
}) {
  const { client } = useAuth();
  const queries = useQueryClient();
  const path = `/organizations/${organizationId}/members`;
  const key = ['members', userId, organizationId];
  const [roles, setRoles] = useState<Role[]>(['SDR']);
  const members = useQuery({
    queryKey: key,
    staleTime: 0,
    refetchOnWindowFocus: true,
    queryFn: ({ signal }) => apiRequest<Member[]>(client, path, { signal }),
  });
  const refresh = async () => {
    await Promise.all([
      queries.invalidateQueries({ queryKey: key }),
      queries.invalidateQueries({ queryKey: ['organization', userId, organizationId] }),
      queries.invalidateQueries({ queryKey: ['account', userId] }),
    ]);
  };
  const add = useMutation({
    mutationFn: (id: string) =>
      apiRequest<Member>(client, path, {
        method: 'POST',
        body: JSON.stringify({ user_id: id, roles }),
      }),
    onSuccess: refresh,
  });
  const edit = useMutation({
    mutationFn: (member: Member) =>
      apiRequest<Member>(client, `${path}/${member.id}`, {
        method: 'PATCH',
        body: JSON.stringify({ roles: member.roles, active: member.active }),
      }),
    onSuccess: refresh,
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    add.mutate(String(data.get('user_id')).trim());
  }
  return (
    <div className="members-panel">
      <h3>Miembros</h3>
      {members.isPending ? (
        <p role="status">Cargando miembros…</p>
      ) : members.error ? (
        <p role="alert">{members.error.message}</p>
      ) : (
        <ul className="member-list">
          {members.data.map((member) => (
            <li key={member.id}>
              <div>
                <strong>{member.display_name}</strong>
                <p className="muted">
                  {member.roles.map((role) => roleLabels[role]).join(', ')} ·{' '}
                  {member.active ? 'Activo' : 'Desactivado'}
                </p>
              </div>
              {canManage && (
                <MemberEditor
                  key={`${member.id}-${member.active}-${member.roles.join(',')}`}
                  member={member}
                  save={(value) => edit.mutate(value)}
                  pending={edit.isPending}
                />
              )}
            </li>
          ))}
        </ul>
      )}
      {edit.error && (
        <p role="alert" className="form-error">
          {edit.error.message}
        </p>
      )}
      {edit.isSuccess && <p role="status">Acceso actualizado.</p>}
      {canManage && (
        <details>
          <summary>Añadir un miembro</summary>
          <p className="muted">
            La persona debe haber entrado en Pein y compartido el identificador de su perfil.
          </p>
          <form className="form-stack" onSubmit={submit}>
            <label>
              Identificador del usuario
              <input
                name="user_id"
                required
                pattern="[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
              />
            </label>
            <RoleFields roles={roles} onChange={setRoles} />
            <button disabled={add.isPending || !roles.length}>Añadir miembro</button>
            {add.error && (
              <p role="alert" className="form-error">
                {add.error.message}
              </p>
            )}
            {add.isSuccess && <p role="status">Miembro añadido.</p>}
          </form>
        </details>
      )}
    </div>
  );
}
