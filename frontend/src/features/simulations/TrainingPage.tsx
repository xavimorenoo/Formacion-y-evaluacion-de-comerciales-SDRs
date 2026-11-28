import { useQuery } from '@tanstack/react-query';
import { ArrowRight, BookOpenText, Clock3, Gauge, Library } from 'lucide-react';
import { Link } from 'react-router';
import { EmptyState } from '../../shared/ui/EmptyState';
import { ErrorState } from '../../shared/ui/ErrorState';
import { LoadingState } from '../../shared/ui/LoadingState';
import { useAuth } from '../auth/context';
import { useWorkspace } from '../workspace/context';
import { getTrainingCatalog, trainingKeys } from './api';
import { difficultyLabels, durationLabel } from './types';

export function TrainingPage() {
  const { client, session } = useAuth();
  const { selectedOrganizationId } = useWorkspace();
  const userId = session?.user.id ?? '';
  const query = useQuery({
    queryKey: trainingKeys.catalog(userId, selectedOrganizationId),
    enabled: Boolean(selectedOrganizationId),
    queryFn: ({ signal }) => getTrainingCatalog(client, selectedOrganizationId, signal),
  });
  if (!selectedOrganizationId) {
    return (
      <EmptyState
        icon={Library}
        title="Crea primero una organización"
        description="Las prácticas pertenecen a una organización y respetan sus permisos."
      />
    );
  }
  if (query.isPending) return <LoadingState label="Preparando tus prácticas…" />;
  if (query.error) {
    return (
      <ErrorState
        title="No hemos podido cargar el entrenamiento"
        description={query.error.message}
        retry={() => void query.refetch()}
      />
    );
  }
  return (
    <>
      <title>Pein · Entrenamiento</title>
      <header className="content-heading training-heading">
        <h1>Entrena conversaciones reales.</h1>
        <p>Elige un escenario publicado, prepara tu hipótesis y practica la llamada por texto.</p>
        <Link className="button-link" to="/app/learning">
          Biblioteca del equipo
        </Link>
        <Link className="button-link" to="/app/benchmarks">
          Mis benchmarks
        </Link>
      </header>
      {query.data.scenarios.length ? (
        <section className="practice-list" aria-label="Prácticas disponibles">
          {query.data.scenarios.map((scenario) => (
            <article className="practice-row" key={scenario.scenario_id}>
              <div className="practice-symbol" aria-hidden="true">
                <BookOpenText size={22} />
              </div>
              <div className="practice-copy">
                <h2>{scenario.title}</h2>
                <p>{scenario.description}</p>
                <dl className="practice-metadata">
                  <div>
                    <dt>Empresa</dt>
                    <dd>{scenario.company_name}</dd>
                  </div>
                  <div>
                    <dt>
                      <Gauge size={15} aria-hidden="true" /> Dificultad
                    </dt>
                    <dd>{difficultyLabels[scenario.difficulty]}</dd>
                  </div>
                  <div>
                    <dt>
                      <Clock3 size={15} aria-hidden="true" /> Tiempo
                    </dt>
                    <dd>{durationLabel(scenario.time_limit_seconds)}</dd>
                  </div>
                </dl>
              </div>
              <Link className="practice-action" to={`/app/training/${scenario.scenario_id}`}>
                Preparar llamada <ArrowRight size={17} aria-hidden="true" />
              </Link>
            </article>
          ))}
        </section>
      ) : (
        <EmptyState
          icon={BookOpenText}
          title="No hay prácticas publicadas"
          description="Publica un escenario activo para que aparezca en Entrenamiento."
        />
      )}
    </>
  );
}
