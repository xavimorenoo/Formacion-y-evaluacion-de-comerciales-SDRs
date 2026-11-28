import { describe, expect, it } from 'vitest';
import type { ScenarioDraftUpdate } from './types';
import { validateDraft } from './validation';

function draft(): ScenarioDraftUpdate {
  return {
    revision: 1,
    title: 'Descubrimiento industrial',
    description: 'Descubrir el problema antes de proponer una solución.',
    public_brief: {
      company_name: 'Acme',
      sector: 'Industria',
      prospect_name: 'Ana',
      prospect_role: 'Operaciones',
      description: 'Empresa industrial.',
      offered_product: 'Formación',
      public_information: [],
      context: [],
    },
    persona: {
      name: 'Ana',
      personality: 'Analítica',
      response_style: 'ANALYTICAL',
      initial_patience: 60,
      skepticism: 50,
      verbosity: 50,
      pitch_sensitivity: 50,
      interruption_tolerance: 50,
      technical_level: 50,
      economic_focus: 50,
      resistance: 50,
    },
    difficulty: {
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
    facts: [
      {
        id: '00000000-0000-4000-8000-000000000001',
        key: 'problem',
        name: 'Problema',
        description: 'Problema principal.',
        spin_layer: 'PROBLEM',
        weight: 10,
        category: 'need',
        is_noise: false,
        is_public: false,
        unlock_condition: { type: 'always' },
        allowed_disclosure: 'ANSWER_WHEN_ELIGIBLE',
      },
      {
        id: '00000000-0000-4000-8000-000000000002',
        key: 'impact',
        name: 'Impacto',
        description: 'Impacto económico.',
        spin_layer: 'IMPLICATION',
        weight: 20,
        category: 'economic',
        is_noise: false,
        is_public: false,
        unlock_condition: { type: 'always' },
        allowed_disclosure: 'ANSWER_WHEN_ELIGIBLE',
      },
    ],
    dependencies: [
      {
        fact_key: 'impact',
        prerequisite_fact_key: 'problem',
        required_provenance: 'DISCOVERED',
      },
    ],
    objections: [],
  };
}

describe('scenario draft graph validation', () => {
  it('accepts an acyclic graph that reaches the configured depth', () => {
    expect(validateDraft(draft())).toEqual([]);
  });

  it('reports cycles and missing facts before publication', () => {
    const value = draft();
    value.dependencies.push(
      {
        fact_key: 'problem',
        prerequisite_fact_key: 'impact',
        required_provenance: 'DISCOVERED',
      },
      {
        fact_key: 'missing',
        prerequisite_fact_key: 'problem',
        required_provenance: 'REVEALED',
      },
    );
    expect(validateDraft(value)).toEqual(
      expect.arrayContaining([
        'El grafo de facts contiene un ciclo.',
        'Todas las dependencias deben apuntar a facts existentes.',
      ]),
    );
  });
});
