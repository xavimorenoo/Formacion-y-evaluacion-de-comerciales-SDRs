import { execFileSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import { expect, type APIRequestContext } from '@playwright/test';

const root = fileURLToPath(new URL('../../', import.meta.url));
export function localAuth() {
  const result = JSON.parse(
    execFileSync(
      process.execPath,
      [
        path.join(root, 'node_modules/supabase/dist/supabase.js'),
        'status',
        '-o',
        'json',
        '--workdir',
        path.join(root, 'infra'),
      ],
      { encoding: 'utf8', windowsHide: true, stdio: ['ignore', 'pipe', 'ignore'] },
    ),
  ) as Record<string, string>;
  if (result.API_URL !== 'http://127.0.0.1:15421') throw new Error('E2E requires local Pein Auth.');
  if (!result.SERVICE_ROLE_KEY) throw new Error('Local test administration key is unavailable.');
  return {
    url: result.API_URL,
    headers: {
      apikey: result.SERVICE_ROLE_KEY,
      Authorization: `Bearer ${result.SERVICE_ROLE_KEY}`,
    },
  };
}

export async function account(request: APIRequestContext) {
  const auth = localAuth();
  const email = `pein-e2e-${randomBytes(10).toString('hex')}@example.test`;
  const password = randomBytes(24).toString('base64url');
  const created = await request.post(`${auth.url}/auth/v1/admin/users`, {
    headers: auth.headers,
    data: { email, password, email_confirm: true },
  });
  expect(created.status()).toBe(200);
  const { id } = (await created.json()) as { id: string };
  return { email, password, id };
}

export function cleanup(subject: string) {
  if (!/^[0-9a-f-]{36}$/.test(subject)) throw new Error('Invalid cleanup identifier.');
  const users = `SELECT id FROM pein.users WHERE auth_subject = '${subject}'::uuid`;
  const orgs = `SELECT id FROM pein.organizations WHERE created_by IN (${users})`;
  execFileSync(
    'docker',
    [
      'exec',
      '-i',
      'supabase_db_pein-local',
      'psql',
      '-U',
      'supabase_admin',
      '-d',
      'postgres',
      '-v',
      'ON_ERROR_STOP=1',
      '-q',
    ],
    {
      windowsHide: true,
      stdio: ['pipe', 'pipe', 'pipe'],
      encoding: 'utf8',
      input: `BEGIN;
      SET LOCAL app.allow_sealed_scenario_cleanup = 'true';
      DELETE FROM pein.candidate_slots WHERE organization_id IN (${orgs});
      DELETE FROM pein.candidate_assessments WHERE organization_id IN (${orgs});
      DELETE FROM pein.simulations WHERE organization_id IN (${orgs});
      DELETE FROM pein.scenario_assignments WHERE organization_id IN (${orgs});
      DELETE FROM pein.scenario_objections WHERE organization_id IN (${orgs});
      DELETE FROM pein.scenario_fact_dependencies WHERE organization_id IN (${orgs});
      DELETE FROM pein.scenario_facts WHERE organization_id IN (${orgs});
      DELETE FROM pein.scenario_versions WHERE organization_id IN (${orgs});
      DELETE FROM pein.scenario_drafts WHERE organization_id IN (${orgs});
      DELETE FROM pein.scenarios WHERE organization_id IN (${orgs});
      DELETE FROM pein.audit_events WHERE organization_id IN (${orgs});
      DELETE FROM pein.membership_roles WHERE organization_id IN (${orgs});
      DELETE FROM pein.organization_memberships WHERE organization_id IN (${orgs});
      DELETE FROM pein.organizations WHERE id IN (${orgs});
      DELETE FROM pein.platform_user_roles WHERE user_id IN (${users});
      DELETE FROM pein.users WHERE id IN (${users});
      DELETE FROM auth.users WHERE id = '${subject}'::uuid;
      COMMIT;`,
    },
  );
}

export function cleanupEmail(email: string) {
  if (!/^pein-e2e-[0-9a-f]+@example\.test$/.test(email)) throw new Error('Invalid cleanup email.');
  const result = execFileSync(
    'docker',
    [
      'exec',
      '-i',
      'supabase_db_pein-local',
      'psql',
      '-U',
      'supabase_admin',
      '-d',
      'postgres',
      '-At',
      '-v',
      'ON_ERROR_STOP=1',
    ],
    {
      windowsHide: true,
      encoding: 'utf8',
      input: `SELECT id FROM auth.users WHERE email = '${email}';`,
    },
  ).trim();
  if (result) cleanup(result);
}
