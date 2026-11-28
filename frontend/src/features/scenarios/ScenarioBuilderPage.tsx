import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  Archive,
  ArrowLeft,
  Check,
  Eye,
  FileText,
  GitBranch,
  Plus,
  Save,
  Send,
  Trash2,
  UserRound,
} from 'lucide-react';
import { Link, useParams } from 'react-router';
import { ErrorState } from '../../shared/ui/ErrorState';
import { LoadingState } from '../../shared/ui/LoadingState';
import { useAuth } from '../auth/context';
import { useWorkspace } from '../workspace/context';
import {
  getScenario,
  publishScenario,
  saveScenarioDraft,
  scenarioKeys,
  setScenarioArchived,
} from './api';
import {
  editableDraft,
  spinLabels,
  statusLabels,
  type Difficulty,
  type Fact,
  type Objection,
  type ScenarioBuilder,
  type ScenarioDraftUpdate,
} from './types';
import { validateDraft } from './validation';
import { GenerationReview } from './GenerationReview';

type BuilderTab = 'brief' | 'prospect' | 'facts' | 'rules' | 'preview';

const tabs: Array<{ id: BuilderTab; label: string; icon: typeof FileText }> = [
  { id: 'brief', label: 'Brief', icon: FileText },
  { id: 'prospect', label: 'Prospecto', icon: UserRound },
  { id: 'facts', label: 'Facts y SPIN', icon: Check },
  { id: 'rules', label: 'Grafo y dificultad', icon: GitBranch },
  { id: 'preview', label: 'Preview', icon: Eye },
];

const difficultyPresets: Record<Exclude<Difficulty['preset'], 'CUSTOM'>, Difficulty> = {
  EASY: {
    preset: 'EASY',
    public_information_level: 80,
    initial_patience: 80,
    time_limit_seconds: null,
    resistance: 25,
    required_discovery_depth: 1,
    maximum_objections: 1,
    unlock_threshold: 35,
    maximum_noise_facts: 1,
    minimum_unlockable_facts: 1,
  },
  MEDIUM: {
    preset: 'MEDIUM',
    public_information_level: 55,
    initial_patience: 60,
    time_limit_seconds: 600,
    resistance: 50,
    required_discovery_depth: 2,
    maximum_objections: 2,
    unlock_threshold: 55,
    maximum_noise_facts: 3,
    minimum_unlockable_facts: 2,
  },
  HARD: {
    preset: 'HARD',
    public_information_level: 30,
    initial_patience: 40,
    time_limit_seconds: 300,
    resistance: 80,
    required_discovery_depth: 3,
    maximum_objections: 4,
    unlock_threshold: 70,
    maximum_noise_facts: 6,
    minimum_unlockable_facts: 3,
  },
};

export function ScenarioBuilderPage() {
  const { scenarioId = '' } = useParams();
  const { client, session } = useAuth();
  const { selectedOrganizationId } = useWorkspace();
  const userId = session?.user.id ?? '';
  const query = useQuery({
    queryKey: scenarioKeys.detail(userId, selectedOrganizationId, scenarioId),
    enabled: Boolean(selectedOrganizationId && scenarioId),
    queryFn: ({ signal }) => getScenario(client, selectedOrganizationId, scenarioId, signal),
  });
  if (query.isPending) return <LoadingState label="Abriendo el builder…" />;
  if (query.error) {
    return (
      <ErrorState
        title="No hemos podido abrir el escenario"
        description={query.error.message}
        retry={() => void query.refetch()}
      />
    );
  }
  return (
    <BuilderEditor
      key={`${userId}:${selectedOrganizationId}:${scenarioId}`}
      initial={query.data}
      organizationId={selectedOrganizationId}
      scenarioId={scenarioId}
      userId={userId}
    />
  );
}

function BuilderEditor({
  initial,
  organizationId,
  scenarioId,
  userId,
}: {
  initial: ScenarioBuilder;
  organizationId: string;
  scenarioId: string;
  userId: string;
}) {
  const { client } = useAuth();
  const queries = useQueryClient();
  const firstDraft = editableDraft(initial.draft);
  const [draft, setDraft] = useState<ScenarioDraftUpdate>(() => firstDraft);
  const [baseline, setBaseline] = useState(() => JSON.stringify(firstDraft));
  const [tab, setTab] = useState<BuilderTab>('brief');
  const [notice, setNotice] = useState('');
  const [reviewedFingerprint, setReviewedFingerprint] = useState('');
  const fingerprint = JSON.stringify(draft);
  const dirty = fingerprint !== baseline;
  const generation = initial.draft.generation;
  const reviewed = reviewedFingerprint === fingerprint;
  const queryKey = scenarioKeys.detail(userId, organizationId, scenarioId);
  const cached = queries.getQueryData<ScenarioBuilder>(queryKey) ?? initial;
  const issues = [
    ...new Set([
      ...validateDraft(draft, Boolean(generation)),
      ...(!dirty ? cached.draft.validation_issues : []),
    ]),
  ];

  const save = useMutation({
    mutationFn: () => saveScenarioDraft(client, organizationId, scenarioId, draft),
    onSuccess: async (updated) => {
      const next = editableDraft(updated.draft);
      setDraft(next);
      setBaseline(JSON.stringify(next));
      setNotice('Borrador guardado.');
      queries.setQueryData(queryKey, updated);
      await queries.invalidateQueries({ queryKey: scenarioKeys.catalog(userId, organizationId) });
    },
  });
  const publish = useMutation({
    mutationFn: async () => {
      await publishScenario(client, organizationId, scenarioId, draft.revision, reviewed);
      return getScenario(client, organizationId, scenarioId);
    },
    onSuccess: async (updated) => {
      setNotice(`Versión ${updated.versions[0]?.number ?? ''} publicada y sellada.`);
      queries.setQueryData(queryKey, updated);
      await queries.invalidateQueries({ queryKey: scenarioKeys.catalog(userId, organizationId) });
    },
  });
  const archive = useMutation({
    mutationFn: (archived: boolean) =>
      setScenarioArchived(client, organizationId, scenarioId, archived),
    onSuccess: async (updated) => {
      setNotice(updated.status === 'ARCHIVED' ? 'Escenario archivado.' : 'Escenario restaurado.');
      queries.setQueryData(queryKey, updated);
      await queries.invalidateQueries({ queryKey: scenarioKeys.catalog(userId, organizationId) });
    },
  });
  const current = queries.getQueryData<ScenarioBuilder>(queryKey) ?? initial;
  const archived = current.status === 'ARCHIVED';
  const error = save.error ?? publish.error ?? archive.error;

  function requestPublish() {
    setNotice('');
    if (window.confirm('¿Publicar una nueva versión inmutable con este borrador?'))
      publish.mutate();
  }

  function requestArchive() {
    setNotice('');
    const action = archived ? 'restaurar' : 'archivar';
    if (window.confirm(`¿Quieres ${action} este escenario?`)) archive.mutate(!archived);
  }

  return (
    <>
      <title>Pein · {draft.title}</title>
      <div className="builder-backline">
        <Link className="quiet-link" to="/app/scenarios">
          <ArrowLeft aria-hidden="true" size={17} /> Volver a escenarios
        </Link>
        <span className={`status-badge status-${current.status.toLowerCase()}`}>
          {statusLabels[current.status]}
        </span>
      </div>
      <header className="builder-heading">
        <div>
          <p className="eyebrow">Scenario Builder</p>
          <h1>{draft.title}</h1>
          <p>
            Revisión {draft.revision} · {current.versions.length} versiones publicadas
          </p>
        </div>
        <div className="builder-actions">
          <button
            className="secondary-button"
            type="button"
            disabled={!dirty || save.isPending || archived}
            onClick={() => {
              setNotice('');
              save.mutate();
            }}
          >
            <Save aria-hidden="true" size={17} /> Guardar
          </button>
          <button
            type="button"
            disabled={
              dirty ||
              issues.length > 0 ||
              publish.isPending ||
              archived ||
              Boolean(generation && !reviewed)
            }
            onClick={requestPublish}
          >
            <Send aria-hidden="true" size={17} /> Publicar versión
          </button>
          <button className="text-button archive-action" type="button" onClick={requestArchive}>
            <Archive aria-hidden="true" size={16} /> {archived ? 'Restaurar' : 'Archivar'}
          </button>
        </div>
      </header>
      {notice ? (
        <p className="builder-notice" role="status">
          {notice}
        </p>
      ) : null}
      {error ? (
        <p className="form-error builder-error" role="alert">
          {error.message}
        </p>
      ) : null}
      {dirty ? (
        <p className="unsaved-note" role="status">
          Hay cambios sin guardar. Guarda antes de publicar.
        </p>
      ) : null}
      {generation ? (
        <GenerationReview
          generation={generation}
          checked={reviewed}
          disabled={dirty || archived || publish.isPending}
          onChange={(checked) => setReviewedFingerprint(checked ? fingerprint : '')}
        />
      ) : null}
      <nav className="builder-tabs" aria-label="Secciones del escenario">
        {tabs.map(({ id, label, icon: Icon }) => (
          <button
            className={tab === id ? 'is-active' : ''}
            type="button"
            aria-current={tab === id ? 'page' : undefined}
            onClick={() => setTab(id)}
            key={id}
          >
            <Icon aria-hidden="true" size={17} /> {label}
          </button>
        ))}
      </nav>
      <div className="builder-workspace">
        <div className="builder-main">
          {tab === 'brief' ? <BriefSection draft={draft} setDraft={setDraft} /> : null}
          {tab === 'prospect' ? <ProspectSection draft={draft} setDraft={setDraft} /> : null}
          {tab === 'facts' ? <FactsSection draft={draft} setDraft={setDraft} /> : null}
          {tab === 'rules' ? <RulesSection draft={draft} setDraft={setDraft} /> : null}
          {tab === 'preview' ? <PreviewSection draft={draft} /> : null}
        </div>
        <aside className="builder-inspector" aria-label="Validación del escenario">
          <h2>Listo para publicar</h2>
          {issues.length ? (
            <>
              <p className="muted">Corrige estos puntos y guarda de nuevo.</p>
              <ul className="issue-list">
                {issues.map((issue) => (
                  <li key={issue}>
                    <AlertTriangle aria-hidden="true" size={16} /> {issue}
                  </li>
                ))}
              </ul>
            </>
          ) : (
            <p className="validation-ok">
              <Check aria-hidden="true" size={18} /> El borrador cumple las reglas de publicación.
            </p>
          )}
          {current.versions.length ? (
            <div className="version-history">
              <h3>Versiones selladas</h3>
              <ol>
                {current.versions.map((version) => (
                  <li key={version.id}>
                    <strong>v{version.number}</strong>
                    <small title={version.content_hash}>{version.content_hash.slice(0, 10)}…</small>
                  </li>
                ))}
              </ol>
            </div>
          ) : null}
        </aside>
      </div>
    </>
  );
}

function BriefSection({
  draft,
  setDraft,
}: {
  draft: ScenarioDraftUpdate;
  setDraft: React.Dispatch<React.SetStateAction<ScenarioDraftUpdate>>;
}) {
  const brief = draft.public_brief;
  function updateBrief(changes: Partial<typeof brief>) {
    setDraft((current) => ({
      ...current,
      public_brief: { ...current.public_brief, ...changes },
    }));
  }
  return (
    <section className="builder-section">
      <div className="section-heading">
        <p className="eyebrow">01 · Brief</p>
        <h2>Contexto visible antes de la llamada</h2>
        <p>Esta información es pública para quien realice la simulación.</p>
      </div>
      <div className="field-grid">
        <label className="field-span-2">
          Título interno
          <input
            value={draft.title}
            maxLength={160}
            onChange={(event) => setDraft((item) => ({ ...item, title: event.target.value }))}
          />
        </label>
        <label className="field-span-2">
          Objetivo interno
          <textarea
            value={draft.description}
            maxLength={2000}
            rows={3}
            onChange={(event) => setDraft((item) => ({ ...item, description: event.target.value }))}
          />
        </label>
        <label>
          Empresa
          <input
            value={brief.company_name}
            maxLength={160}
            onChange={(event) => updateBrief({ company_name: event.target.value })}
          />
        </label>
        <label>
          Sector
          <input
            value={brief.sector}
            maxLength={120}
            onChange={(event) => updateBrief({ sector: event.target.value })}
          />
        </label>
        <label>
          Prospecto
          <input
            value={brief.prospect_name}
            maxLength={160}
            onChange={(event) => updateBrief({ prospect_name: event.target.value })}
          />
        </label>
        <label>
          Cargo
          <input
            value={brief.prospect_role}
            maxLength={160}
            onChange={(event) => updateBrief({ prospect_role: event.target.value })}
          />
        </label>
        <label>
          Web
          <input
            type="url"
            value={brief.website ?? ''}
            placeholder="https://empresa.example"
            onChange={(event) => updateBrief({ website: event.target.value || null })}
          />
        </label>
        <label>
          País
          <input
            value={brief.country ?? ''}
            maxLength={100}
            onChange={(event) => updateBrief({ country: event.target.value || null })}
          />
        </label>
        <label>
          Número de empleados
          <input
            type="number"
            min={1}
            value={brief.employee_count ?? ''}
            onChange={(event) =>
              updateBrief({
                employee_count: event.target.value ? Number(event.target.value) : null,
              })
            }
          />
        </label>
        <label>
          Producto ofrecido
          <input
            value={brief.offered_product}
            maxLength={500}
            onChange={(event) => updateBrief({ offered_product: event.target.value })}
          />
        </label>
        <label className="field-span-2">
          Descripción de la empresa y situación
          <textarea
            value={brief.description}
            maxLength={2000}
            rows={4}
            onChange={(event) => updateBrief({ description: event.target.value })}
          />
        </label>
        <label className="field-span-2">
          Contexto previo, una línea por elemento
          <textarea
            value={(brief.context ?? []).join('\n')}
            rows={3}
            onChange={(event) => updateBrief({ context: lines(event.target.value).slice(0, 50) })}
          />
        </label>
      </div>
      <RepeaterHeader
        title="Información pública atribuible"
        addLabel="Añadir dato público"
        onAdd={() =>
          updateBrief({
            public_information: [
              ...(brief.public_information ?? []),
              { key: `public_${(brief.public_information?.length ?? 0) + 1}`, statement: '' },
            ],
          })
        }
      />
      <div className="builder-list">
        {(brief.public_information ?? []).map((item, index) => (
          <article className="builder-item compact-item" key={`${item.key}-${index}`}>
            <div className="field-grid three-columns">
              <label>
                Clave
                <input
                  value={item.key}
                  maxLength={80}
                  onChange={(event) =>
                    updateBrief({
                      public_information: replaceAt(brief.public_information ?? [], index, {
                        ...item,
                        key: keyValue(event.target.value),
                      }),
                    })
                  }
                />
              </label>
              <label>
                Información
                <input
                  value={item.statement}
                  maxLength={1000}
                  onChange={(event) =>
                    updateBrief({
                      public_information: replaceAt(brief.public_information ?? [], index, {
                        ...item,
                        statement: event.target.value,
                      }),
                    })
                  }
                />
              </label>
              <label>
                Fuente
                <input
                  type="url"
                  value={item.source_url ?? ''}
                  onChange={(event) =>
                    updateBrief({
                      public_information: replaceAt(brief.public_information ?? [], index, {
                        ...item,
                        source_url: event.target.value || null,
                      }),
                    })
                  }
                />
              </label>
            </div>
            <RemoveButton
              label="Eliminar dato público"
              onClick={() =>
                updateBrief({
                  public_information: (brief.public_information ?? []).filter(
                    (_, itemIndex) => itemIndex !== index,
                  ),
                })
              }
            />
          </article>
        ))}
      </div>
    </section>
  );
}

function ProspectSection({
  draft,
  setDraft,
}: {
  draft: ScenarioDraftUpdate;
  setDraft: React.Dispatch<React.SetStateAction<ScenarioDraftUpdate>>;
}) {
  const persona = draft.persona;
  function updatePersona(changes: Partial<typeof persona>) {
    setDraft((current) => ({ ...current, persona: { ...current.persona, ...changes } }));
  }
  const traits: Array<{ key: keyof typeof persona; label: string }> = [
    { key: 'initial_patience', label: 'Paciencia inicial' },
    { key: 'skepticism', label: 'Escepticismo' },
    { key: 'verbosity', label: 'Verbosidad' },
    { key: 'pitch_sensitivity', label: 'Sensibilidad al pitch' },
    { key: 'interruption_tolerance', label: 'Tolerancia a interrupciones' },
    { key: 'technical_level', label: 'Nivel técnico' },
    { key: 'economic_focus', label: 'Foco económico' },
    { key: 'resistance', label: 'Resistencia' },
  ];
  return (
    <section className="builder-section">
      <div className="section-heading">
        <p className="eyebrow">02 · Prospecto</p>
        <h2>Comportamiento del interlocutor</h2>
        <p>Estos valores se sellan como snapshot en cada publicación.</p>
      </div>
      <div className="field-grid">
        <label>
          Nombre del perfil
          <input
            value={persona.name}
            maxLength={120}
            onChange={(event) => updatePersona({ name: event.target.value })}
          />
        </label>
        <label>
          Estilo de respuesta
          <select
            value={persona.response_style}
            onChange={(event) =>
              updatePersona({ response_style: event.target.value as typeof persona.response_style })
            }
          >
            <option value="CONCISE">Conciso</option>
            <option value="CONVERSATIONAL">Conversacional</option>
            <option value="ANALYTICAL">Analítico</option>
            <option value="DIRECT">Directo</option>
          </select>
        </label>
        <label className="field-span-2">
          Personalidad
          <textarea
            value={persona.personality}
            rows={4}
            maxLength={1000}
            onChange={(event) => updatePersona({ personality: event.target.value })}
          />
        </label>
      </div>
      <div className="trait-grid">
        {traits.map(({ key, label }) => {
          const value = persona[key] as number;
          return (
            <label className="range-field" key={key}>
              <span>
                {label} <strong>{value}</strong>
              </span>
              <input
                type="range"
                min={0}
                max={100}
                value={value}
                onChange={(event) => updatePersona({ [key]: Number(event.target.value) })}
              />
            </label>
          );
        })}
      </div>
    </section>
  );
}

function FactsSection({
  draft,
  setDraft,
}: {
  draft: ScenarioDraftUpdate;
  setDraft: React.Dispatch<React.SetStateAction<ScenarioDraftUpdate>>;
}) {
  function updateFact(index: number, changes: Partial<Fact>) {
    setDraft((current) => {
      const fact = current.facts[index];
      if (!fact) return current;
      return {
        ...current,
        facts: replaceAt(current.facts, index, { ...fact, ...changes }),
      };
    });
  }
  function addFact() {
    const number = draft.facts.length + 1;
    setDraft((current) => ({
      ...current,
      facts: [
        ...current.facts,
        {
          id: crypto.randomUUID(),
          key: `fact_${number}`,
          name: 'Nuevo fact',
          description: 'Describe la verdad privada que debe descubrirse.',
          spin_layer: 'PROBLEM',
          weight: 10,
          category: 'general',
          is_noise: false,
          is_public: false,
          unlock_condition: { type: 'always' },
          allowed_disclosure: 'ANSWER_WHEN_ELIGIBLE',
          contradicts_public_fact_key: null,
        },
      ],
    }));
  }
  return (
    <section className="builder-section">
      <div className="section-heading">
        <p className="eyebrow">03 · Facts</p>
        <h2>Verdad privada y estructura SPIN</h2>
        <p>Los facts públicos no puntúan. Los facts de ruido tampoco aportan peso.</p>
      </div>
      <RepeaterHeader
        title={`${draft.facts.length} facts`}
        addLabel="Añadir fact"
        onAdd={addFact}
      />
      <div className="builder-list">
        {draft.facts.map((fact, index) => (
          <article className="builder-item" key={fact.id}>
            <div className="item-titleline">
              <div>
                <span className="spin-badge">{spinLabels[fact.spin_layer]}</span>
                <h3>{fact.name}</h3>
              </div>
              <RemoveButton
                label="Eliminar fact"
                onClick={() =>
                  setDraft((current) => ({
                    ...current,
                    facts: current.facts.filter((item) => item.id !== fact.id),
                    dependencies: current.dependencies.filter(
                      (item) =>
                        item.fact_key !== fact.key && item.prerequisite_fact_key !== fact.key,
                    ),
                  }))
                }
              />
            </div>
            <div className="field-grid three-columns">
              <label>
                Clave estable
                <input
                  value={fact.key}
                  maxLength={80}
                  onChange={(event) => updateFact(index, { key: keyValue(event.target.value) })}
                />
              </label>
              <label>
                Nombre
                <input
                  value={fact.name}
                  maxLength={160}
                  onChange={(event) => updateFact(index, { name: event.target.value })}
                />
              </label>
              <label>
                Categoría
                <input
                  value={fact.category}
                  maxLength={80}
                  onChange={(event) => updateFact(index, { category: event.target.value })}
                />
              </label>
              <label>
                Capa SPIN
                <select
                  value={fact.spin_layer}
                  onChange={(event) =>
                    updateFact(index, { spin_layer: event.target.value as Fact['spin_layer'] })
                  }
                >
                  {Object.entries(spinLabels).map(([value, label]) => (
                    <option value={value} key={value}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Peso
                <input
                  type="number"
                  min={0}
                  max={100}
                  value={fact.weight}
                  disabled={fact.is_public || fact.is_noise}
                  onChange={(event) => updateFact(index, { weight: Number(event.target.value) })}
                />
              </label>
              <label>
                Divulgación
                <select
                  value={fact.allowed_disclosure}
                  disabled={fact.is_public}
                  onChange={(event) =>
                    updateFact(index, {
                      allowed_disclosure: event.target.value as Fact['allowed_disclosure'],
                    })
                  }
                >
                  <option value="ANSWER_WHEN_ELIGIBLE">Responder si procede</option>
                  <option value="MAY_VOLUNTEER_WHEN_ELIGIBLE">Puede ofrecerlo</option>
                  <option value="NEVER_DURING_CALL">Nunca durante la llamada</option>
                  {fact.is_public ? <option value="PUBLIC">Público</option> : null}
                </select>
              </label>
              <label className="field-span-3">
                Descripción
                <textarea
                  value={fact.description}
                  rows={3}
                  maxLength={2000}
                  onChange={(event) => updateFact(index, { description: event.target.value })}
                />
              </label>
              <label className="check-label">
                <input
                  type="checkbox"
                  checked={fact.is_public}
                  onChange={(event) =>
                    updateFact(index, {
                      is_public: event.target.checked,
                      is_noise: false,
                      weight: event.target.checked ? 0 : Math.max(fact.weight, 10),
                      allowed_disclosure: event.target.checked ? 'PUBLIC' : 'ANSWER_WHEN_ELIGIBLE',
                      unlock_condition: { type: 'always' },
                      contradicts_public_fact_key: null,
                    })
                  }
                />
                Información pública
              </label>
              <label className="check-label">
                <input
                  type="checkbox"
                  checked={fact.is_noise}
                  disabled={fact.is_public}
                  onChange={(event) =>
                    updateFact(index, {
                      is_noise: event.target.checked,
                      weight: event.target.checked ? 0 : Math.max(fact.weight, 10),
                    })
                  }
                />
                Fact de ruido
              </label>
              <label>
                Contradice el fact público
                <select
                  value={fact.contradicts_public_fact_key ?? ''}
                  disabled={fact.is_public}
                  onChange={(event) =>
                    updateFact(index, {
                      contradicts_public_fact_key: event.target.value || null,
                    })
                  }
                >
                  <option value="">No contradice</option>
                  {draft.facts
                    .filter((item) => item.is_public && item.id !== fact.id)
                    .map((item) => (
                      <option value={item.key} key={item.id}>
                        {item.name}
                      </option>
                    ))}
                </select>
              </label>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}

function RulesSection({
  draft,
  setDraft,
}: {
  draft: ScenarioDraftUpdate;
  setDraft: React.Dispatch<React.SetStateAction<ScenarioDraftUpdate>>;
}) {
  const difficulty = draft.difficulty;
  function updateDifficulty(changes: Partial<Difficulty>) {
    setDraft((current) => ({
      ...current,
      difficulty: { ...current.difficulty, ...changes },
    }));
  }
  function addDependency() {
    if (draft.facts.length < 2) return;
    setDraft((current) => {
      const [first, second] = current.facts;
      if (!first || !second) return current;
      return {
        ...current,
        dependencies: [
          ...current.dependencies,
          {
            fact_key: second.key,
            prerequisite_fact_key: first.key,
            required_provenance: 'DISCOVERED',
          },
        ],
      };
    });
  }
  function addObjection() {
    const number = draft.objections.length + 1;
    setDraft((current) => ({
      ...current,
      objections: [
        ...current.objections,
        {
          id: crypto.randomUUID(),
          code: `objection_${number}`,
          statement: 'Formula aquí la objeción del prospecto.',
          trigger_condition: { type: 'always' },
          resolution_condition: { type: 'always' },
          allowed_responses: ['Respuesta aceptable'],
          priority: 50,
        },
      ],
    }));
  }
  function updateObjection(index: number, changes: Partial<Objection>) {
    setDraft((current) => {
      const objection = current.objections[index];
      if (!objection) return current;
      return {
        ...current,
        objections: replaceAt(current.objections, index, {
          ...objection,
          ...changes,
        }),
      };
    });
  }
  return (
    <section className="builder-section">
      <div className="section-heading">
        <p className="eyebrow">04 · Reglas</p>
        <h2>Dependencias, objeciones y dificultad</h2>
        <p>El grafo debe ser acíclico y alcanzar la profundidad exigida.</p>
      </div>
      <div className="difficulty-panel">
        <label>
          Preset de dificultad
          <select
            value={difficulty.preset}
            onChange={(event) => {
              const preset = event.target.value as Difficulty['preset'];
              if (preset === 'CUSTOM') updateDifficulty({ preset });
              else setDraft((current) => ({ ...current, difficulty: difficultyPresets[preset] }));
            }}
          >
            <option value="EASY">Fácil</option>
            <option value="MEDIUM">Media</option>
            <option value="HARD">Difícil</option>
            <option value="CUSTOM">Personalizada</option>
          </select>
        </label>
        <div className="metric-grid">
          <MetricInput
            label="Información pública"
            value={difficulty.public_information_level}
            onChange={(value) =>
              updateDifficulty({ public_information_level: value, preset: 'CUSTOM' })
            }
          />
          <MetricInput
            label="Paciencia"
            value={difficulty.initial_patience}
            onChange={(value) => updateDifficulty({ initial_patience: value, preset: 'CUSTOM' })}
          />
          <MetricInput
            label="Resistencia"
            value={difficulty.resistance}
            onChange={(value) => updateDifficulty({ resistance: value, preset: 'CUSTOM' })}
          />
          <MetricInput
            label="Umbral de desbloqueo"
            value={difficulty.unlock_threshold}
            onChange={(value) => updateDifficulty({ unlock_threshold: value, preset: 'CUSTOM' })}
          />
        </div>
        <div className="field-grid three-columns">
          <NumberInput
            label="Profundidad mínima"
            value={difficulty.required_discovery_depth}
            min={1}
            max={20}
            onChange={(value) =>
              updateDifficulty({ required_discovery_depth: value, preset: 'CUSTOM' })
            }
          />
          <NumberInput
            label="Objeciones máximas"
            value={difficulty.maximum_objections}
            min={0}
            max={20}
            onChange={(value) => updateDifficulty({ maximum_objections: value, preset: 'CUSTOM' })}
          />
          <NumberInput
            label="Ruido máximo"
            value={difficulty.maximum_noise_facts}
            min={0}
            max={50}
            onChange={(value) => updateDifficulty({ maximum_noise_facts: value, preset: 'CUSTOM' })}
          />
          <NumberInput
            label="Facts desbloqueables"
            value={difficulty.minimum_unlockable_facts}
            min={1}
            max={100}
            onChange={(value) =>
              updateDifficulty({ minimum_unlockable_facts: value, preset: 'CUSTOM' })
            }
          />
          <label>
            Tiempo máximo
            <select
              value={difficulty.time_limit_seconds ?? ''}
              onChange={(event) =>
                updateDifficulty({
                  time_limit_seconds: event.target.value ? Number(event.target.value) : null,
                  preset: 'CUSTOM',
                })
              }
            >
              <option value="">Sin límite</option>
              <option value="180">3 minutos</option>
              <option value="300">5 minutos</option>
              <option value="600">10 minutos</option>
            </select>
          </label>
        </div>
      </div>
      <RepeaterHeader
        title="Dependencias entre facts"
        addLabel="Añadir dependencia"
        onAdd={addDependency}
        disabled={draft.facts.length < 2}
      />
      <div className="builder-list">
        {draft.dependencies.map((dependency, index) => (
          <article className="builder-item compact-item" key={`${index}-${dependency.fact_key}`}>
            <div className="field-grid three-columns">
              <label>
                Fact dependiente
                <select
                  value={dependency.fact_key}
                  onChange={(event) =>
                    setDraft((current) => ({
                      ...current,
                      dependencies: replaceAt(current.dependencies, index, {
                        ...dependency,
                        fact_key: event.target.value,
                      }),
                    }))
                  }
                >
                  {draft.facts.map((fact) => (
                    <option value={fact.key} key={fact.id}>
                      {fact.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Requiere antes
                <select
                  value={dependency.prerequisite_fact_key}
                  onChange={(event) =>
                    setDraft((current) => ({
                      ...current,
                      dependencies: replaceAt(current.dependencies, index, {
                        ...dependency,
                        prerequisite_fact_key: event.target.value,
                      }),
                    }))
                  }
                >
                  {draft.facts.map((fact) => (
                    <option value={fact.key} key={fact.id}>
                      {fact.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Procedencia
                <select
                  value={dependency.required_provenance}
                  onChange={(event) =>
                    setDraft((current) => ({
                      ...current,
                      dependencies: replaceAt(current.dependencies, index, {
                        ...dependency,
                        required_provenance: event.target
                          .value as typeof dependency.required_provenance,
                      }),
                    }))
                  }
                >
                  <option value="DISCOVERED">Descubierto por pregunta</option>
                  <option value="REVEALED">Revelado por el prospecto</option>
                </select>
              </label>
            </div>
            <RemoveButton
              label="Eliminar dependencia"
              onClick={() =>
                setDraft((current) => ({
                  ...current,
                  dependencies: current.dependencies.filter((_, itemIndex) => itemIndex !== index),
                }))
              }
            />
          </article>
        ))}
      </div>
      <RepeaterHeader title="Objeciones" addLabel="Añadir objeción" onAdd={addObjection} />
      <div className="builder-list">
        {draft.objections.map((objection, index) => (
          <article className="builder-item" key={objection.id}>
            <div className="item-titleline">
              <h3>{objection.statement}</h3>
              <RemoveButton
                label="Eliminar objeción"
                onClick={() =>
                  setDraft((current) => ({
                    ...current,
                    objections: current.objections.filter((item) => item.id !== objection.id),
                  }))
                }
              />
            </div>
            <div className="field-grid">
              <label>
                Código
                <input
                  value={objection.code}
                  maxLength={80}
                  onChange={(event) =>
                    updateObjection(index, { code: keyValue(event.target.value) })
                  }
                />
              </label>
              <label>
                Prioridad
                <input
                  type="number"
                  min={0}
                  max={100}
                  value={objection.priority}
                  onChange={(event) =>
                    updateObjection(index, { priority: Number(event.target.value) })
                  }
                />
              </label>
              <label className="field-span-2">
                Texto de la objeción
                <textarea
                  rows={2}
                  value={objection.statement}
                  maxLength={1000}
                  onChange={(event) => updateObjection(index, { statement: event.target.value })}
                />
              </label>
              <label className="field-span-2">
                Respuestas permitidas, una por línea
                <textarea
                  rows={3}
                  value={objection.allowed_responses.join('\n')}
                  onChange={(event) =>
                    updateObjection(index, { allowed_responses: lines(event.target.value) })
                  }
                />
              </label>
            </div>
          </article>
        ))}
      </div>
    </section>
  );
}

function PreviewSection({ draft }: { draft: ScenarioDraftUpdate }) {
  const brief = draft.public_brief;
  return (
    <section className="builder-section preview-section">
      <div className="section-heading">
        <p className="eyebrow">05 · Preview</p>
        <h2>Lo que verá la persona antes de llamar</h2>
        <p>La verdad privada, los pesos y el grafo no aparecen en este brief.</p>
      </div>
      <article className="brief-preview">
        <div className="brief-preview-hero">
          <div>
            <p className="eyebrow">Pre-call briefing</p>
            <h2>{brief.company_name}</h2>
            <p>
              {brief.sector}
              {brief.country ? ` · ${brief.country}` : ''}
            </p>
          </div>
          <span>
            {draft.difficulty.preset === 'CUSTOM' ? 'Personalizada' : draft.difficulty.preset}
          </span>
        </div>
        <div className="preview-grid">
          <div>
            <small>Tu interlocutor</small>
            <strong>{brief.prospect_name}</strong>
            <p>{brief.prospect_role}</p>
          </div>
          <div>
            <small>Producto</small>
            <strong>{brief.offered_product}</strong>
          </div>
        </div>
        <p className="preview-description">{brief.description}</p>
        {(brief.context ?? []).length ? (
          <div className="preview-block">
            <h3>Contexto</h3>
            <ul>
              {(brief.context ?? []).map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        ) : null}
        {(brief.public_information ?? []).length ? (
          <div className="preview-block">
            <h3>Información disponible</h3>
            <ul>
              {(brief.public_information ?? []).map((item) => (
                <li key={item.key}>{item.statement}</li>
              ))}
            </ul>
          </div>
        ) : null}
      </article>
    </section>
  );
}

function RepeaterHeader({
  title,
  addLabel,
  onAdd,
  disabled = false,
}: {
  title: string;
  addLabel: string;
  onAdd: () => void;
  disabled?: boolean;
}) {
  return (
    <div className="repeater-heading">
      <h3>{title}</h3>
      <button className="secondary-button" type="button" disabled={disabled} onClick={onAdd}>
        <Plus aria-hidden="true" size={16} /> {addLabel}
      </button>
    </div>
  );
}

function RemoveButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button className="remove-button" type="button" aria-label={label} onClick={onClick}>
      <Trash2 aria-hidden="true" size={17} />
    </button>
  );
}

function MetricInput({
  label,
  value,
  onChange,
}: {
  label: string;
  value: number;
  onChange: (value: number) => void;
}) {
  return (
    <label className="range-field">
      <span>
        {label} <strong>{value}</strong>
      </span>
      <input
        type="range"
        min={0}
        max={100}
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
      />
    </label>
  );
}

function NumberInput({
  label,
  value,
  min,
  max,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  onChange: (value: number) => void;
}) {
  return (
    <label>
      {label}
      <input
        type="number"
        min={min}
        max={max}
        value={value}
        onChange={(event) => onChange(Number(event.target.value))}
      />
    </label>
  );
}

function replaceAt<T>(items: T[], index: number, value: T): T[] {
  return items.map((item, itemIndex) => (itemIndex === index ? value : item));
}

function lines(value: string): string[] {
  return value
    .split('\n')
    .map((item) => item.trim())
    .filter(Boolean);
}

function keyValue(value: string): string {
  return value.replace(/[^A-Za-z0-9_]/g, '_');
}
