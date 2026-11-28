import type { components } from '../../shared/api/schema';

export type ScenarioCatalog = components['schemas']['ScenarioCatalogResponse'];
export type ScenarioSummary = components['schemas']['ScenarioSummaryResponse'];
export type ScenarioBuilder = components['schemas']['ScenarioBuilderResponse'];
export type ScenarioDraft = components['schemas']['DraftResponse'];
export type ScenarioDraftUpdate = components['schemas']['ScenarioDraftUpdate'];
export type Fact = components['schemas']['FactSchema'];
export type Dependency = components['schemas']['DependencySchema'];
export type Objection = components['schemas']['ObjectionSchema'];
export type Difficulty = components['schemas']['DifficultySchema'];
export type ScenarioStatus = components['schemas']['ScenarioStatus'];
export type SpinLayer = components['schemas']['SpinLayer'];
export type AllowedDisclosure = components['schemas']['AllowedDisclosure'];
export type RequiredProvenance = components['schemas']['RequiredProvenance'];
export type ResponseStyle = components['schemas']['ResponseStyle'];

export function editableDraft(draft: ScenarioDraft): ScenarioDraftUpdate {
  return {
    revision: draft.revision,
    title: draft.title,
    description: draft.description,
    public_brief: {
      ...draft.public_brief,
      public_information: draft.public_brief.public_information ?? [],
      context: draft.public_brief.context ?? [],
    },
    persona: { ...draft.persona },
    persona_source_id: draft.persona_source_id,
    difficulty: { ...draft.difficulty },
    facts: draft.facts.map((fact) => ({
      ...fact,
      unlock_condition: fact.unlock_condition ?? { type: 'always' },
      contradicts_public_fact_key: fact.contradicts_public_fact_key ?? null,
    })),
    dependencies: draft.dependencies.map((dependency) => ({ ...dependency })),
    objections: draft.objections.map((objection) => ({
      ...objection,
      trigger_condition: objection.trigger_condition ?? { type: 'always' },
      resolution_condition: objection.resolution_condition ?? { type: 'always' },
    })),
  };
}

export const statusLabels: Record<ScenarioStatus, string> = {
  DRAFT: 'Borrador',
  PUBLISHED: 'Publicado',
  ARCHIVED: 'Archivado',
};

export const spinLabels: Record<SpinLayer, string> = {
  SITUATION: 'Situación',
  PROBLEM: 'Problema',
  IMPLICATION: 'Implicación',
  NEED_PAYOFF: 'Necesidad / beneficio',
};
