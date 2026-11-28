import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Repeat2 } from 'lucide-react';
import { Link, useParams } from 'react-router';
import { EmptyState } from '../../shared/ui/EmptyState';
import { ErrorState } from '../../shared/ui/ErrorState';
import { LoadingState } from '../../shared/ui/LoadingState';
import { useAuth } from '../auth/context';
import { date, evaluationLabels } from '../dashboard/types';
import { criterionLabels, score, semanticLabels } from '../reports/types';
import { useWorkspace } from '../workspace/context';
import { benchmarkKey, getBenchmark, getVersions, type Series } from './api';
import './benchmarks.css';

const labels: Record<string, string> = {
  ...criterionLabels,
  Overall: 'Global',
  'Information Extraction': 'Descubrimiento',
  'Meeting Quality': 'Calidad de reunión',
  SITUATION: 'Situación',
  PROBLEM: 'Problema',
  IMPLICATION: 'Implicación',
  NEED_PAYOFF: 'Need-payoff',
  TEXT: 'Texto',
  VOICE: 'Voz',
  MIXED: 'Texto y voz',
  UNKNOWN: 'Modalidad no verificable',
};

export function BenchmarkPage() {
  const { selectedOrganizationId: org } = useWorkspace();
  const { versionId = '' } = useParams();
  if (!org)
    return (
      <EmptyState
        icon={Repeat2}
        title="Selecciona una organización"
        description="Tu progreso pertenece a una organización y a una versión concreta."
      />
    );
  return <BenchmarkContent key={`${org}/${versionId}`} org={org} version={versionId} />;
}

function BenchmarkContent({ org, version }: { org: string; version: string }) {
  const { client, session } = useAuth();
  const [page, setPage] = useState(1);
  const key = benchmarkKey(session?.user.id ?? '', org);
  const catalog = useQuery({
    queryKey: [...key, 'versions'],
    enabled: !version,
    queryFn: ({ signal }) => getVersions(client, org, signal),
    gcTime: 0,
    retry: false,
  });
  const detail = useQuery({
    queryKey: [...key, version, page],
    enabled: Boolean(version),
    queryFn: ({ signal }) => getBenchmark(client, org, version, page, signal),
    gcTime: 0,
    retry: false,
    refetchInterval: 10_000,
  });
  const result = version ? detail : catalog;
  const data = detail.error ? undefined : detail.data;
  return (
    <>
      <title>Pein · Benchmarking</title>
      <header className="content-heading benchmark-heading">
        <p className="eyebrow">Una versión. Tu evolución.</p>
        <h1>
          {data
            ? `${data.version.title} · Versión ${data.version.version_number}`
            : 'Mis benchmarks'}
        </h1>
        <p>Repite el mismo escenario sellado y revisa qué cambia entre tus intentos.</p>
        <div className="benchmark-actions">
          <Link className="button-link" to="/app/training">
            Entrenamiento
          </Link>
          {version ? (
            <Link className="button-link" to="/app/benchmarks">
              Todos mis benchmarks
            </Link>
          ) : null}
          {data?.version.available ? (
            <Link
              className="button-link"
              to={`/app/training/${data.version.scenario_id}?version=${data.version.scenario_version_id}`}
            >
              Repetir esta versión
            </Link>
          ) : null}
        </div>
      </header>
      <p className="benchmark-note">
        Las series separan asistencia, modo coach, modalidad, motor, rúbrica y configuraciones
        observadas del analizador y evaluador. Describe progreso observado; no demuestra una mejora
        causal ni equivale a una certificación.
      </p>
      {result.error ? (
        <ErrorState
          title="No hemos podido abrir el benchmark"
          description={result.error.message}
          retry={() => void result.refetch()}
        />
      ) : result.isPending ? (
        <LoadingState label="Revisando tus intentos…" />
      ) : !version ? (
        <>
          <p>Hasta 100 versiones con prácticas propias, ordenadas por actividad reciente.</p>
          {catalog.data?.length ? (
            <section className="benchmark-grid" aria-label="Versiones de benchmark">
              {catalog.data.map((item) => (
                <article className="benchmark-card" key={item.scenario_version_id}>
                  <span className="eyebrow">Versión {item.version_number}</span>
                  <h2>{item.title}</h2>
                  <p>
                    {item.total_attempts} {item.total_attempts === 1 ? 'intento' : 'intentos'}
                  </p>
                  <Link className="button-link" to={`/app/benchmarks/${item.scenario_version_id}`}>
                    Ver evolución
                  </Link>
                </article>
              ))}
            </section>
          ) : (
            <EmptyState
              icon={Repeat2}
              title="Tu primer benchmark empieza con una práctica"
              description="Abre un escenario en Entrenamiento. Después podrás repetir esa misma versión y comparar."
            />
          )}
        </>
      ) : data ? (
        <>
          {!data.version.available ? (
            <p role="status" className="benchmark-note">
              Escenario archivado. Puedes revisar su histórico; para repetirlo debe restaurarlo un
              manager.
            </p>
          ) : null}
          <p>
            {data.total_attempts} {data.total_attempts === 1 ? 'intento' : 'intentos'} · Evolución
            de los {data.sample_limit} más recientes como máximo.
            {data.sample_truncated
              ? ' La muestra está limitada; las diferencias usan el primer y último intento dentro de ella.'
              : ''}
          </p>
          {data.series.length ? (
            <section aria-label="Evolución por condiciones" className="benchmark-series">
              {data.series.map((series, i) => (
                <Progress key={i} series={series} index={i + 1} org={org} />
              ))}
            </section>
          ) : (
            <EmptyState
              icon={Repeat2}
              title="Aún no hay resultados comparables"
              description="Finaliza una llamada y abre su informe para solicitar la evaluación. Los intentos sin resultado válido permanecen en el histórico."
            />
          )}
          <section className="benchmark-card" aria-label="Intentos de esta versión">
            <h2>Intentos de esta versión</h2>
            <p>Más recientes primero · fechas UTC. Abre el informe para revisar la evidencia.</p>
            {data.history.length ? (
              <ol className="benchmark-history">
                {data.history.map((item) => (
                  <li key={item.simulation_id}>
                    <div>
                      <h3>Intento {item.number}</h3>
                      <p>{date(item.started_at)} UTC</p>
                      <p>{evaluationLabels[item.evaluation_status] ?? item.evaluation_status}</p>
                      {item.conditions ? (
                        <p>
                          {item.conditions.assisted ? 'Asistida' : 'Sin asistencia'} ·{' '}
                          {labels[item.conditions.modality]}
                        </p>
                      ) : null}
                      {item.exclusion ? <p>{item.exclusion}</p> : null}
                    </div>
                    <strong>{score(item.overall)} / 100</strong>
                    <Link
                      className="button-link"
                      to={`/${item.status === 'ENDED' && !item.needs_coach_resolution ? 'report' : 'simulation'}/${org}/${item.simulation_id}`}
                    >
                      {item.status === 'ENDED' && !item.needs_coach_resolution
                        ? 'Ver informe'
                        : 'Retomar llamada'}
                    </Link>
                  </li>
                ))}
              </ol>
            ) : (
              <p>Todavía no has practicado esta versión.</p>
            )}
            {data.total_attempts > data.page_size ? (
              <nav className="benchmark-actions" aria-label="Páginas de intentos">
                <button type="button" disabled={page === 1} onClick={() => setPage(page - 1)}>
                  Anterior
                </button>
                <span>Página {page}</span>
                <button
                  type="button"
                  disabled={page * data.page_size >= data.total_attempts}
                  onClick={() => setPage(page + 1)}
                >
                  Siguiente
                </button>
              </nav>
            ) : null}
          </section>
        </>
      ) : null}
    </>
  );
}

function Progress({ series, index, org }: { series: Series; index: number; org: string }) {
  const c = series.conditions;
  const points = series.attempts.map(
    (item, i) =>
      `${30 + (i / Math.max(series.attempts.length - 1, 1)) * 540},${140 - item.overall * 1.1}`,
  );
  return (
    <article className="benchmark-card">
      <span className="eyebrow">
        Serie {index} · {series.attempts.length}{' '}
        {series.attempts.length === 1 ? 'intento' : 'intentos'}
      </span>
      <h2>
        {c.assisted ? 'Práctica asistida' : 'Práctica sin asistencia'} · {labels[c.modality]}
      </h2>
      <p>{semanticLabels[c.semantic_status] ?? c.semantic_status}</p>
      <details>
        <summary>Condiciones de comparación</summary>
        <p>
          Coach {c.coach_mode} · Motor {c.engine_version} · Rúbrica {c.rubric_version}.
        </p>
        <p>
          Evaluador: {c.evaluator_provider ?? 'Sin proveedor'} / {c.evaluator_model ?? 'Sin modelo'}
          . Analizador: {c.analysis_profiles.length} configuraciones observadas. Los cambios de
          prompt separan las series.
        </p>
        {c.voice_profiles.length ? <p>Voz: {c.voice_profiles.join(' · ')}</p> : null}
      </details>
      {series.attempts.length < 2 ? (
        <p>Necesitas otro intento con estas condiciones para calcular diferencias.</p>
      ) : null}
      <svg
        className="benchmark-chart"
        viewBox="0 0 600 170"
        role="img"
        aria-label={`Evolución de puntuación de la serie ${index}`}
      >
        <text x="0" y="28">
          100
        </text>
        <text x="6" y="144">
          0
        </text>
        <line x1="30" y1="140" x2="570" y2="140" stroke="#dbe6e1" />
        <polyline points={points.join(' ')} fill="none" stroke="#277955" strokeWidth="3" />
        {series.attempts.map((item, i) => (
          <circle
            key={item.simulation_id}
            cx={30 + (i / Math.max(series.attempts.length - 1, 1)) * 540}
            cy={140 - item.overall * 1.1}
            r="4"
            fill="#174b39"
          />
        ))}
      </svg>
      <p>
        Cada punto es un intento, en orden cronológico. El eje horizontal no representa tiempo
        transcurrido.
      </p>
      <div className="benchmark-table-wrap">
        <table>
          <caption>Primer y último resultado de esta serie · puntos sobre 100</caption>
          <thead>
            <tr>
              <th>Métrica</th>
              <th>Primero</th>
              <th>Último</th>
              <th>Diferencia</th>
            </tr>
          </thead>
          <tbody>
            {series.metrics.map((metric) => (
              <tr key={metric.name}>
                <th scope="row">{labels[metric.name] ?? metric.name}</th>
                <td>{score(metric.first)}</td>
                <td>{score(metric.latest)}</td>
                <td>
                  {metric.delta == null
                    ? '—'
                    : `${metric.delta > 0 ? '+' : ''}${score(metric.delta)}`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <details>
        <summary>Resultados y fechas de la serie</summary>
        <ol>
          {series.attempts.map((item) => (
            <li key={item.simulation_id}>
              <Link to={`/report/${org}/${item.simulation_id}`}>
                {date(item.occurred_at)} UTC · {score(item.overall)} / 100
              </Link>
            </li>
          ))}
        </ol>
      </details>
    </article>
  );
}
