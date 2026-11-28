import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Archive, ArrowRight, Library, Plus, Sparkles } from 'lucide-react';
import { Link, useNavigate } from 'react-router';
import { ErrorState } from '../../shared/ui/ErrorState';
import { EmptyState } from '../../shared/ui/EmptyState';
import { LoadingState } from '../../shared/ui/LoadingState';
import { useAuth } from '../auth/context';
import { useWorkspace } from '../workspace/context';
import { createScenario, getScenarioCatalog, scenarioKeys } from './api';
import { statusLabels } from './types';

const dateFormatter = new Intl.DateTimeFormat('es-ES', {
  day: '2-digit',
  month: 'short',
  year: 'numeric',
});

export function ScenariosPage() {
  const { client, session } = useAuth();
  const { selectedOrganizationId } = useWorkspace();
  const userId = session?.user.id ?? '';
  const query = useQuery({
    queryKey: scenarioKeys.catalog(userId, selectedOrganizationId),
    enabled: Boolean(selectedOrganizationId),
    queryFn: ({ signal }) => getScenarioCatalog(client, selectedOrganizationId, signal),
  });
  if (!selectedOrganizationId) {
    return (
      <EmptyState
        icon={Library}
        title="Crea primero una organización"
        description="Los escenarios pertenecen a una organización y respetan sus permisos."
      />
    );
  }
  if (query.isPending) return <LoadingState label="Cargando escenarios…" />;
  if (query.error) {
    return (
      <ErrorState
        title="No hemos podido cargar los escenarios"
        description={query.error.message}
        retry={() => void query.refetch()}
      />
    );
  }
  const canManage = query.data.permissions.includes('scenario.manage');
  return (
    <>
      <title>Pein · Escenarios</title>
      <header className="content-heading scenario-heading">
        <div>
          <p className="eyebrow">Biblioteca</p>
          <h1>Escenarios de práctica.</h1>
          <p>Crea, revisa y publica situaciones comerciales para tu equipo.</p>
        </div>
        {canManage ? (
          <div className="inline-actions">
            <Link className="secondary-button" to="/app/scenarios/generate">
              <Sparkles aria-hidden="true" size={18} /> Generar con IA
            </Link>
            <CreateScenario
              key={`${userId}:${selectedOrganizationId}`}
              organizationId={selectedOrganizationId}
              userId={userId}
            />
          </div>
        ) : null}
      </header>
      {query.data.scenarios.length ? (
        <section className="scenario-library" aria-label="Escenarios">
          {query.data.scenarios.map((scenario) => (
            <article className="scenario-card" key={scenario.id}>
              <div className="scenario-card-topline">
                <span className={`status-badge status-${scenario.status.toLowerCase()}`}>
                  {scenario.status === 'ARCHIVED' ? <Archive size={14} /> : null}
                  {statusLabels[scenario.status]}
                </span>
                {scenario.latest_version_number ? (
                  <span className="scenario-version">v{scenario.latest_version_number}</span>
                ) : null}
              </div>
              <h2>{scenario.title}</h2>
              <p>{scenario.description}</p>
              <div className="scenario-card-footer">
                <small>
                  {scenario.latest_published_at
                    ? `Publicada ${dateFormatter.format(new Date(scenario.latest_published_at))}`
                    : 'Sin versiones publicadas'}
                </small>
                {canManage ? (
                  <Link className="quiet-link" to={`/app/scenarios/${scenario.id}`}>
                    Abrir builder <ArrowRight aria-hidden="true" size={17} />
                  </Link>
                ) : null}
              </div>
            </article>
          ))}
        </section>
      ) : (
        <EmptyState
          icon={Library}
          title="La biblioteca está vacía"
          description={
            canManage
              ? 'Crea el primer escenario y conviértelo en una versión lista para practicar.'
              : 'Todavía no hay escenarios disponibles para esta organización.'
          }
        />
      )}
    </>
  );
}

function CreateScenario({ organizationId, userId }: { organizationId: string; userId: string }) {
  const { client } = useAuth();
  const navigate = useNavigate();
  const queries = useQueryClient();
  const [open, setOpen] = useState(false);
  const create = useMutation({
    mutationFn: (input: { title: string; description: string }) =>
      createScenario(client, organizationId, input),
    onSuccess: async (scenario) => {
      await queries.invalidateQueries({ queryKey: scenarioKeys.catalog(userId, organizationId) });
      await navigate(`/app/scenarios/${scenario.id}`);
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    create.mutate({
      title: String(values.get('title')).trim(),
      description: String(values.get('description')).trim(),
    });
  }
  if (!open) {
    return (
      <button className="heading-action" type="button" onClick={() => setOpen(true)}>
        <Plus aria-hidden="true" size={18} /> Nuevo escenario
      </button>
    );
  }
  return (
    <form className="quick-create" onSubmit={submit}>
      <label>
        Título
        <input name="title" required maxLength={160} autoFocus />
      </label>
      <label>
        Objetivo del escenario
        <textarea name="description" required maxLength={2000} rows={3} />
      </label>
      <div className="inline-actions">
        <button disabled={create.isPending}>Crear borrador</button>
        <button className="secondary-button" type="button" onClick={() => setOpen(false)}>
          Cancelar
        </button>
      </div>
      {create.error ? (
        <p className="form-error" role="alert">
          {create.error.message}
        </p>
      ) : null}
    </form>
  );
}
