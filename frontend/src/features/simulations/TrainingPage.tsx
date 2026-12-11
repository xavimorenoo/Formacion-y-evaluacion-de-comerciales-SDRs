import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { ArrowLeft, BookOpenText, Library, Search } from 'lucide-react';
import { Link, useParams, useSearchParams } from 'react-router';
import { EmptyState } from '../../shared/ui/EmptyState';
import { ErrorState } from '../../shared/ui/ErrorState';
import { LoadingState } from '../../shared/ui/LoadingState';
import { useAuth } from '../auth/context';
import { useWorkspace } from '../workspace/context';
import { getTrainingCatalog, trainingKeys } from './api';
import { BriefingPage } from './BriefingPage';
import { difficultyLabels, trainingInitials } from './types';
import './practice.css';

export function TrainingPage() {
  const { selectedOrganizationId: organizationId } = useWorkspace();
  const [params] = useSearchParams();
  const requestedOrganization = params.get('organization');

  if (requestedOrganization && requestedOrganization !== organizationId) {
    return (
      <EmptyState
        icon={Library}
        title="Organización no disponible"
        description="Elige una organización a la que tengas acceso."
      />
    );
  }
  if (!organizationId) {
    return (
      <EmptyState
        icon={Library}
        title="Crea primero una organización"
        description="Las prácticas pertenecen a una organización y respetan sus permisos."
      />
    );
  }
  return <TrainingCatalog key={organizationId} organizationId={organizationId} />;
}

function TrainingCatalog({ organizationId }: { organizationId: string }) {
  const { client, session } = useAuth();
  const { scenarioId } = useParams();
  const [params] = useSearchParams();
  const versionId = params.get('version') ?? '';
  const [search, setSearch] = useState('');
  const [sector, setSector] = useState('');
  const [difficulty, setDifficulty] = useState('');
  const query = useQuery({
    queryKey: trainingKeys.catalog(session?.user.id ?? '', organizationId),
    queryFn: ({ signal }) => getTrainingCatalog(client, organizationId, signal),
  });

  const scenarios = query.data?.scenarios ?? [];
  const sectors = [...new Set(scenarios.map((scenario) => scenario.sector).filter(Boolean))].sort(
    (left, right) => left.localeCompare(right, 'es'),
  );
  const text = searchable(search.trim());
  const activeSector = sectors.includes(sector) ? sector : '';
  const filtered = scenarios.filter(
    (scenario) =>
      (!activeSector || scenario.sector === activeSector) &&
      (!difficulty || scenario.difficulty === difficulty) &&
      [scenario.title, scenario.company_name, scenario.prospect_role].some((value) =>
        searchable(value).includes(text),
      ),
  );
  const selected = scenarioId ?? filtered[0]?.scenario_id;
  const organizationQuery = params.has('organization')
    ? `?organization=${encodeURIComponent(organizationId)}`
    : '';
  const catalogUrl = `/app/training${organizationQuery}`;
  function reset() {
    setSearch('');
    setSector('');
    setDifficulty('');
  }

  return (
    <div className={`training-workspace${scenarioId ? ' training-workspace-selected' : ''}`}>
      <title>Pein · Entrenamiento</title>
      <section className="training-catalog" aria-label="Catálogo de prácticas">
        <h1>Entrenar</h1>
        <label className="training-search">
          <Search size={22} aria-hidden="true" />
          <span className="visually-hidden">Buscar escenarios</span>
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Buscar escenarios"
          />
        </label>
        <div className="training-filters">
          <label>
            <span className="visually-hidden">Sector</span>
            <select value={activeSector} onChange={(event) => setSector(event.target.value)}>
              <option value="">Sector</option>
              {sectors.map((value) => (
                <option key={value}>{value}</option>
              ))}
            </select>
          </label>
          <label>
            <span className="visually-hidden">Dificultad</span>
            <select value={difficulty} onChange={(event) => setDifficulty(event.target.value)}>
              <option value="">Dificultad</option>
              {Object.entries(difficultyLabels).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        </div>
        {query.isPending ? (
          <LoadingState label="Preparando tus prácticas…" />
        ) : query.error ? (
          <ErrorState
            title="No hemos podido cargar el entrenamiento"
            description={query.error.message}
            retry={() => void query.refetch()}
          />
        ) : filtered.length ? (
          <ul className="training-results" aria-label="Prácticas disponibles">
            {filtered.map((scenario) => (
              <li key={scenario.scenario_id}>
                <Link
                  to={`/app/training/${scenario.scenario_id}${organizationQuery}`}
                  aria-current={selected === scenario.scenario_id ? 'true' : undefined}
                  aria-label={`Preparar llamada: ${scenario.title}`}
                  className="training-result"
                >
                  <span className="training-initials" aria-hidden="true">
                    {trainingInitials(scenario.company_name)}
                  </span>
                  <span>
                    <strong>{scenario.title}</strong>
                    <small>
                      {[
                        scenario.prospect_role,
                        scenario.sector,
                        difficultyLabels[scenario.difficulty],
                      ]
                        .filter(Boolean)
                        .join(' · ')}
                    </small>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        ) : scenarios.length ? (
          <div className="training-no-results" role="status">
            <p>No hay escenarios que coincidan con tus filtros.</p>
            <button type="button" className="training-quiet" onClick={reset}>
              Limpiar filtros
            </button>
          </div>
        ) : (
          <EmptyState
            icon={BookOpenText}
            title="No hay prácticas publicadas"
            description="Publica un escenario activo para que aparezca en Entrenar."
          />
        )}
      </section>
      {selected && (
        <section className="training-brief" aria-label="Preparar llamada" key={organizationId}>
          <Link className="training-back" to={catalogUrl}>
            <ArrowLeft size={17} aria-hidden="true" /> Volver al catálogo
          </Link>
          <BriefingPage
            key={`${selected}:${versionId}`}
            organizationId={organizationId}
            scenarioId={selected}
            versionId={versionId}
          />
        </section>
      )}
    </div>
  );
}

function searchable(text: string): string {
  return text
    .toLocaleLowerCase('es')
    .normalize('NFD')
    .replace(/\p{Diacritic}/gu, '');
}
