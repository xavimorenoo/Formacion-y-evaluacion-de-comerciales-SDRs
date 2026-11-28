import { existsSync, readFileSync, writeFileSync } from 'node:fs';
import { randomBytes, randomUUID } from 'node:crypto';
import { parseEnv } from 'node:util';
import path from 'node:path';
import { reportLocalBindings } from './local-network.mjs';

const project = 'pein-local';

export function createInfrastructureTasks({ root, run, backend }) {
  const environmentFile = path.join(root, 'infra', '.env.local');
  const cli = path.join(root, 'node_modules', 'supabase', 'dist', 'supabase.js');
  const composeArgs = [
    'compose',
    '--project-name',
    project,
    '--env-file',
    environmentFile,
    '-f',
    path.join(root, 'infra', 'compose.yaml'),
  ];
  const supabase = async (...args) => {
    try {
      return await run(
        process.execPath,
        [cli, ...args, '--workdir', path.join(root, 'infra')],
        root,
        { capture: true },
      );
    } catch (error) {
      const diagnostic = String(error.output ?? '')
        .replace(
          /\b(?:postgres(?:ql)?(?:\+psycopg)?|rediss?):\/\/[^\s"'<>]+/gi,
          '<connection redacted>',
        )
        .replace(/eyJ[A-Za-z0-9_.-]+/g, '<JWT redacted>')
        .replace(/sb_(?:secret|publishable)_[A-Za-z0-9_-]+/g, '<key redacted>');
      throw new Error('Supabase: ' + diagnostic.slice(-3000), { cause: error });
    }
  };
  const compose = (...args) => run('docker', [...composeArgs, ...args]);

  function ensureEnvironment() {
    if (existsSync(environmentFile)) {
      const existing = parseEnv(readFileSync(environmentFile, 'utf8'));
      if (!existing.PEIN_WORKER_DATABASE_URL) {
        const workerPassword = randomBytes(32).toString('hex');
        writeFileSync(environmentFile, readFileSync(environmentFile, 'utf8').trimEnd() + '\n' +
          'PEIN_WORKER_DATABASE_URL=postgresql+psycopg://pein_worker:' + workerPassword +
          '@127.0.0.1:15432/postgres\nPEIN_LOCAL_WORKER_DB_PASSWORD=' + workerPassword + '\n', { mode: 0o600 });
      }
      return;
    }
    const runtime = randomBytes(32).toString('hex');
    const migrator = randomBytes(32).toString('hex');
    const redis = randomBytes(32).toString('hex');
    const workerPassword = randomBytes(32).toString('hex');
    writeFileSync(
      environmentFile,
      [
        '# Generated once for this local stack. Keep private; do not commit.',
        'PEIN_DATABASE_URL=postgresql+psycopg://pein_runtime:' +
          runtime +
          '@127.0.0.1:15432/postgres',
        'PEIN_MIGRATION_DATABASE_URL=postgresql+psycopg://pein_migrator:' +
          migrator +
          '@127.0.0.1:15432/postgres',
        'PEIN_REDIS_URL=redis://:' + redis + '@127.0.0.1:16379/0',
        'PEIN_LOCAL_REDIS_PASSWORD=' + redis,
        'PEIN_WORKER_DATABASE_URL=postgresql+psycopg://pein_worker:' + workerPassword + '@127.0.0.1:15432/postgres',
        'PEIN_LOCAL_WORKER_DB_PASSWORD=' + workerPassword,
        '',
      ].join('\n'),
      { flag: 'wx', mode: 0o600 },
    );
  }

  async function ensureNetwork() {
    const networks = await run('docker', ['network', 'ls', '--format', '{{.Name}}'], root, {
      capture: true,
    });
    if (!networks.split(/\r?\n/).includes(project)) {
      await run('docker', [
        'network',
        'create',
        '--driver',
        'bridge',
        '--opt',
        'com.docker.network.bridge.host_binding_ipv4=127.0.0.1',
        project,
      ]);
    }
  }

  async function localStatus() {
    return JSON.parse(await supabase('status', '-o', 'json'));
  }

  async function up() {
    await run('docker', ['info', '--format', '{{.OSType}} {{.ServerVersion}}']);
    ensureEnvironment();
    await ensureNetwork();
    console.log(
      'Starting the local Supabase services. The first download may take several minutes.',
    );
    await supabase('start', '--network-id', project);
    const services = await localStatus();
    if (typeof services.DB_URL !== 'string')
      throw new Error('Supabase did not return a local database URL.');
    await backend(['python', '-m', 'app.bootstrap.provision_local'], {
      PEIN_LOCAL_ADMIN_DATABASE_URL: services.DB_URL,
    });
    await run('docker', [
      'exec', 'supabase_db_' + project, 'psql', '-U', 'supabase_admin',
      '-d', 'postgres', '-v', 'ON_ERROR_STOP=1', '-c',
      readFileSync(path.join(root, 'infra', 'pein-auth-access.sql'), 'utf8'),
    ]);
    if (typeof services.API_URL !== 'string' || typeof services.ANON_KEY !== 'string')
      throw new Error('Supabase did not return the public authentication configuration.');
    const localEnvironment = readFileSync(environmentFile, 'utf8')
      .split(/\r?\n/).filter((line) => !/^PEIN_SUPABASE_(URL|PUBLISHABLE_KEY)=/.test(line));
    localEnvironment.push('PEIN_SUPABASE_URL=' + services.API_URL);
    localEnvironment.push('PEIN_SUPABASE_PUBLISHABLE_KEY=' + services.ANON_KEY, '');
    writeFileSync(environmentFile, localEnvironment.join('\n'), { mode: 0o600 });
    await backend(['python', '-m', 'alembic', 'upgrade', 'head']);
    await compose('up', '-d', '--build', '--wait', '--wait-timeout', '120');
    await reportLocalBindings(run, root, project);
    console.log(
      'Pein infrastructure is ready. API: 15421; PostgreSQL: 15432; Studio: 15423; mail: 15424; Redis: 16379.',
    );
  }

  async function down() {
    if (existsSync(environmentFile)) await compose('down');
    await supabase('stop', '--project-id', project);
    console.log('Pein containers stopped. Persistent volumes are retained.');
  }

  async function status() {
    const services = await localStatus();
    // Supabase status also contains administrative credentials: print only public URLs.
    for (const key of ['API_URL', 'STUDIO_URL', 'INBUCKET_URL']) {
      if (services[key]) console.log(key + ': ' + services[key]);
    }
    await compose('ps');
    await reportLocalBindings(run, root, project);
  }

  async function verify() {
    const token = randomUUID();
    const environment = parseEnv(readFileSync(environmentFile, 'utf8'));
    const services = await localStatus();
    const testEnvironment = {
      ...environment,
      PEIN_TEST_SUPABASE_URL: services.API_URL,
      PEIN_TEST_SUPABASE_SECRET: services.SERVICE_ROLE_KEY,
    };
    let verificationError;
    try {
      await backend(['python', '-m', 'tests.infra_probe', 'prepare', token], testEnvironment);
      await down();
      await up();
      await backend(['python', '-m', 'tests.infra_probe', 'verify', token], testEnvironment);
      await backend(['python', '-m', 'pytest', '-m', 'integration'], testEnvironment);
      await compose('exec', '-T', 'worker', 'python', '-m', 'app.bootstrap.worker_health');
    } catch (error) {
      verificationError = error;
      throw error;
    } finally {
      try {
        await backend(['python', '-m', 'tests.infra_probe', 'cleanup', token], testEnvironment);
      } catch (cleanupError) {
        if (!verificationError) throw cleanupError;
        console.error('Verification data cleanup also failed. Recovery token: ' + token);
      }
    }
  }

  async function seed() {
    const services = await localStatus();
    if (services.API_URL !== 'http://127.0.0.1:15421')
      throw new Error('Demo data requires local Pein Supabase.');
    await backend(['python', '-m', 'app.bootstrap.seed_local'], {
      PEIN_LOCAL_SUPABASE_SECRET: services.SERVICE_ROLE_KEY,
    });
  }

  return { up, down, status, verify, seed };
}
