import { useState, type FormEvent } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ArrowLeft, Sparkles } from 'lucide-react';
import { Link, useNavigate } from 'react-router';
import { ErrorState } from '../../shared/ui/ErrorState';
import { EmptyState } from '../../shared/ui/EmptyState';
import { LoadingState } from '../../shared/ui/LoadingState';
import type { components } from '../../shared/api/schema';
import { useAuth } from '../auth/context';
import { useWorkspace } from '../workspace/context';
import { generateScenarioDraft, getScenarioCatalog, scenarioKeys } from './api';
import './generation.css';

export function ScenarioGeneratorPage() {
  const { client, session } = useAuth();
  const { selectedOrganizationId } = useWorkspace();
  const user = session?.user.id ?? '';
  const query = useQuery({
    queryKey: scenarioKeys.catalog(user, selectedOrganizationId),
    enabled: Boolean(selectedOrganizationId),
    gcTime: 0,
    retry: false,
    queryFn: ({ signal }) => getScenarioCatalog(client, selectedOrganizationId, signal),
  });
  if (!selectedOrganizationId)
    return (
      <EmptyState
        icon={Sparkles}
        title="Selecciona una organización"
        description="El borrador se guardará en su biblioteca privada."
      />
    );
  if (query.isPending) return <LoadingState label="Abriendo generador…" />;
  if (query.error)
    return (
      <ErrorState
        title="No podemos abrir el generador"
        description={query.error.message}
        retry={() => void query.refetch()}
      />
    );
  if (!query.data.permissions.includes('scenario.manage'))
    return (
      <EmptyState
        icon={Sparkles}
        title="Necesitas permiso para crear escenarios"
        description="Un administrador o responsable comercial puede generar y revisar borradores."
      />
    );
  return (
    <GeneratorForm
      key={`${user}:${selectedOrganizationId}`}
      user={user}
      organization={selectedOrganizationId}
    />
  );
}

function GeneratorForm({ user, organization }: { user: string; organization: string }) {
  const { client } = useAuth();
  const navigate = useNavigate();
  const queries = useQueryClient();
  const [description, setDescription] = useState('');
  const [difficulty, setDifficulty] =
    useState<components['schemas']['GenerationRequest']['difficulty']>('MEDIUM');
  const generation = useMutation({
    retry: false,
    mutationFn: () =>
      generateScenarioDraft(client, organization, { description: description.trim(), difficulty }),
    onSuccess: async (created) => {
      queries.setQueryData(scenarioKeys.detail(user, organization, created.id), created);
      await queries.invalidateQueries({ queryKey: scenarioKeys.catalog(user, organization) });
      await navigate(`/app/scenarios/${created.id}`);
    },
  });
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!generation.isPending && description.trim().length >= 20) generation.mutate();
  }
  return (
    <div className="scenario-generation">
      <title>Pein · Generar escenario</title>
      <Link className="quiet-link" to="/app/scenarios">
        <ArrowLeft aria-hidden="true" size={17} /> Volver a escenarios
      </Link>
      <header className="content-heading">
        <p className="eyebrow">De una idea a una práctica</p>
        <h1>Prepara el próximo escenario.</h1>
        <p>
          Describe una situación comercial. Obtendrás un borrador para revisar, editar y publicar
          cuando esté listo.
        </p>
      </header>
      <div className="generation-grid">
        <form className="builder-section" onSubmit={submit}>
          <h2>Describe el caso</h2>
          <label htmlFor="generation-description">Situación comercial</label>
          <textarea
            id="generation-description"
            rows={9}
            minLength={20}
            maxLength={3000}
            required
            value={description}
            disabled={generation.isPending}
            onChange={(event) => setDescription(event.target.value)}
            placeholder="Un equipo vende software de planificación a una empresa industrial. Queremos practicar el descubrimiento del proceso actual, sus problemas y su impacto antes de ofrecer una reunión."
            aria-describedby="generation-help"
          />
          <small id="generation-help">
            Incluye sector, producto, objetivo de la llamada y perfil del prospecto. Entre 20 y 3000
            caracteres.
          </small>
          <label htmlFor="generation-difficulty">Dificultad del escenario</label>
          <select
            id="generation-difficulty"
            value={difficulty}
            disabled={generation.isPending}
            onChange={(event) => setDifficulty(event.target.value as typeof difficulty)}
          >
            <option value="EASY">Fácil</option>
            <option value="MEDIUM">Media</option>
            <option value="HARD">Difícil</option>
          </select>
          <button disabled={generation.isPending || description.trim().length < 20}>
            <Sparkles aria-hidden="true" size={18} />{' '}
            {generation.isPending ? 'Generando borrador…' : 'Generar borrador'}
          </button>
          {generation.isPending ? (
            <p role="status">Estamos preparando el borrador. Puede tardar hasta un minuto.</p>
          ) : null}
          {generation.error ? (
            <p className="form-error" role="alert">
              {generation.error.message}
            </p>
          ) : null}
        </form>
        <aside className="builder-section generation-guide">
          <p className="eyebrow">Tú decides qué se publica</p>
          <h2>Una propuesta para trabajar.</h2>
          <ol>
            <li>Genera un borrador privado.</li>
            <li>Revisa el brief, prospecto, hechos SPIN, dependencias y objeciones.</li>
            <li>Edita los supuestos y guarda los cambios.</li>
            <li>Confirma la revisión y publica una versión.</li>
          </ol>
          <p>
            La propuesta se comprueba para detectar referencias imposibles y desequilibrios. La
            coherencia del caso requiere tu revisión.
          </p>
          <p>
            Con el modo de prueba recibirás un ejemplo ficticio. Con un proveedor real, tu
            descripción se enviará al proveedor configurado.
          </p>
        </aside>
      </div>
    </div>
  );
}
