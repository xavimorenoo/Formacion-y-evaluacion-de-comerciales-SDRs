import { spawnSync } from 'node:child_process';

const [operation, userId] = process.argv.slice(2);
if (!['grant-superadmin', 'revoke-superadmin'].includes(operation) ||
    !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(userId ?? '')) {
  console.error('Uso: npm run admin:local -- grant-superadmin|revoke-superadmin UUID_DEL_PERFIL');
  process.exitCode = 1;
} else {
  const action = operation === 'grant-superadmin' ?
    `INSERT INTO pein.platform_user_roles (user_id, role_code) VALUES ('${userId}', 'SuperAdmin') ON CONFLICT DO NOTHING;` :
    `DELETE FROM pein.platform_user_roles WHERE user_id = '${userId}' AND role_code = 'SuperAdmin';`;
  const statement = `BEGIN;
    DO $check$ BEGIN
      IF NOT EXISTS (SELECT 1 FROM pein.users p JOIN auth.users a ON a.id = p.auth_subject
        WHERE p.id = '${userId}' AND p.active AND a.email_confirmed_at IS NOT NULL) THEN
        RAISE EXCEPTION 'El perfil no existe, no está confirmado o está inactivo';
      END IF;
    END $check$;
    ${action}
    COMMIT;`;
  const result = spawnSync('docker', [
    'exec', '-i', 'supabase_db_pein-local', 'psql', '-U', 'supabase_admin',
    '-d', 'postgres', '-v', 'ON_ERROR_STOP=1', '-q',
  ], { input: statement, encoding: 'utf8', windowsHide: true });
  if (result.error || result.status !== 0) {
    console.error('No se pudo actualizar el rol local. Comprueba el UUID y que Pein está iniciado.');
    process.exitCode = 1;
  } else console.log(`Rol local actualizado: ${operation}, perfil ${userId}.`);
}
