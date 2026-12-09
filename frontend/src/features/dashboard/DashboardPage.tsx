import { useQuery } from '@tanstack/react-query';
import { BookOpenText, ChartNoAxesCombined, FileCheck2 } from 'lucide-react';
import { useState } from 'react';
import { Link, useLocation, useSearchParams } from 'react-router';
import { EmptyState } from '../../shared/ui/EmptyState';
import { ErrorState } from '../../shared/ui/ErrorState';
import { LoadingState } from '../../shared/ui/LoadingState';
import { useAuth } from '../auth/context';
import { useWorkspace } from '../workspace/context';
import { getDashboard, dashboardKey } from './api';
import { AssignedScenarios } from './AssignedScenarios';
import { AttemptHistory } from './AttemptHistory';
import { DashboardFilters } from './DashboardFilters';
import { PerformanceReview } from './PerformanceReview';
import { readFilters } from './types';
import './dashboard.css';

export function DashboardPage() {
  const { client, session } = useAuth();
  const { selectedOrganizationId, profile } = useWorkspace();
  const [search, setSearch] = useSearchParams();
  const { pathname } = useLocation();
  const [calendarDate] = useState(() => new Date());
  const filters = readFilters(search, calendarDate);
  const view = pathname.endsWith('/history')
    ? 'history'
    : pathname.endsWith('/analytics')
      ? 'analytics'
      : 'home';
  const query = useQuery({
    queryKey: dashboardKey(session?.user.id ?? '', selectedOrganizationId, filters),
    queryFn: ({ signal }) => getDashboard(client, selectedOrganizationId, filters, signal),
    enabled: Boolean(selectedOrganizationId),
    gcTime: 0,
    retry: false,
  });
  const firstName = profile.display_name.trim().split(/\s+/)[0] ?? '';
  const name = firstName && firstName.length <= 24 ? firstName : 'Equipo';
  function paginate(page: number) {
    const next = new URLSearchParams(search);
    next.set('page', String(page));
    void setSearch(next);
  }
  const title =
    view === 'history'
      ? 'Mi historial'
      : view === 'analytics'
        ? 'Mi evolución'
        : `Buenos días, ${name}.`;
  const data = query.error ? undefined : query.data;
  return (
    <>
      <title>{`Pein · ${view === 'home' ? 'Inicio' : view === 'history' ? 'Historial' : 'Analítica'}`}</title>
      <header className="content-heading dashboard-heading">
        <div>
          <h1>{title}</h1>
          <p>
            Tu progreso empieza en cada conversación. Revisa tus intentos y prepara la siguiente
            práctica.
          </p>
        </div>
        <Link className="button-link" to="/app/training">
          <BookOpenText size={17} aria-hidden="true" /> Entrenar
        </Link>
      </header>
      {!selectedOrganizationId ? (
        <EmptyState
          icon={FileCheck2}
          title="Tu espacio está preparado"
          description="Crea o selecciona una organización desde Cuenta para empezar a practicar."
        >
          <Link className="quiet-link" to="/app/account">
            Ir a Cuenta →
          </Link>
        </EmptyState>
      ) : (
        <>
          <DashboardFilters
            key={`${selectedOrganizationId}-${search.toString()}`}
            filters={filters}
            scenarios={data?.scenarios ?? []}
            apply={(next) => void setSearch(next)}
          />
          {query.isPending ? (
            <LoadingState label="Cargando tu progreso…" />
          ) : query.error ? (
            <ErrorState
              title="No hemos podido cargar tu dashboard"
              description={query.error.message}
              retry={() => void query.refetch()}
            />
          ) : data ? (
            <div className="dashboard-content">
              <div className="dashboard-stats" aria-label="Resumen de mis prácticas">
                <article>
                  <span>Intentos en el intervalo</span>
                  <strong>{data.total_attempts}</strong>
                </article>
                <article>
                  <span>Evaluadas en la muestra</span>
                  <strong>
                    {data.series.reduce((sum, item) => sum + item.evaluated_attempts, 0)}
                  </strong>
                </article>
                <article>
                  <span>Asignaciones pendientes</span>
                  <strong>
                    {data.assignments.filter((item) => !item.completed_attempts).length}
                  </strong>
                </article>
              </div>
              {data.sample_truncated ? (
                <p role="status">
                  Las tendencias y comparaciones usan las {data.sample_limit} prácticas más
                  recientes del intervalo. El histórico incluye los {data.total_attempts} intentos.
                  Reduce el intervalo para analizar otra muestra.
                </p>
              ) : null}
              <nav className="dashboard-view-links" aria-label="Secciones de mi progreso">
                <Link
                  to={`/app/history?${search}`}
                  aria-current={view === 'history' ? 'page' : undefined}
                >
                  Ver historial
                </Link>
                <Link
                  to={`/app/analytics?${search}`}
                  aria-current={view === 'analytics' ? 'page' : undefined}
                >
                  Ver evolución
                </Link>
                <Link to="/app/benchmarks">Mis benchmarks</Link>
                <button
                  className="secondary-button"
                  onClick={() => void query.refetch()}
                  disabled={query.isFetching}
                >
                  Actualizar
                </button>
              </nav>
              {view !== 'analytics' ? (
                <AttemptHistory
                  data={data}
                  organization={selectedOrganizationId}
                  paginate={paginate}
                />
              ) : null}
              {view !== 'history' ? (
                <>
                  {data.series.length ? (
                    data.series.map((series) => (
                      <PerformanceReview
                        key={JSON.stringify([
                          series.assisted,
                          series.rubric_version,
                          series.semantic_status,
                          series.provider,
                          series.model,
                        ])}
                        series={series}
                        organization={selectedOrganizationId}
                      />
                    ))
                  ) : (
                    <EmptyState
                      icon={ChartNoAxesCombined}
                      title="Aún no hay puntuaciones para analizar"
                      description="Finaliza una llamada y abre su informe para preparar la evaluación. Las llamadas pendientes o fallidas no aportan puntuaciones."
                    />
                  )}
                  <AssignedScenarios assignments={data.assignments} asOf={query.dataUpdatedAt} />
                  <p className="dashboard-method">
                    Las medias generales pueden incluir escenarios distintos. Las comparaciones usan
                    la misma versión. El SPIN muestra extracción de hechos; N/A indica ausencia de
                    datos puntuables. La práctica asistida y los evaluadores se presentan en series
                    separadas. Umbral orientativo de práctica: 60/100.
                  </p>
                </>
              ) : null}
            </div>
          ) : null}
        </>
      )}
    </>
  );
}
