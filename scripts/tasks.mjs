import { spawn, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createInfrastructureTasks } from './infra.mjs';

const root = fileURLToPath(new URL('../', import.meta.url));
const backendDirectory = path.join(root, 'backend');
const localUv = path.join(
  root,
  '.tools',
  'uv',
  'bin',
  process.platform === 'win32' ? 'uv.exe' : 'uv',
);
const uv = process.env.PEIN_UV_EXECUTABLE ?? (existsSync(localUv) ? localUv : 'uv');
const children = new Set();
let stopping = false;

function stopChildren() {
  stopping = true;
  for (const child of children) {
    if (!child.pid) continue;
    if (process.platform === 'win32') {
      spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'], {
        stdio: 'ignore',
        windowsHide: true,
      });
    } else {
      child.kill('SIGTERM');
    }
  }
}

process.once('SIGINT', stopChildren);
process.once('SIGTERM', stopChildren);

function run(command, args, cwd = root, options = {}) {
  if (stopping) return Promise.resolve();
  const runtimeTemp = path.join(root, '.cache', 'runtime-temp');
  if (command === uv) mkdirSync(runtimeTemp, { recursive: true });
  return new Promise((resolve, reject) => {
    const child = spawn(command, args, {
      cwd,
      stdio: options.capture ? ['ignore', 'pipe', 'inherit'] : 'inherit',
      windowsHide: true,
      env: {
        ...process.env,
        UV_CACHE_DIR: path.join(root, '.cache', 'uv'),
        NPM_CONFIG_CACHE: path.join(root, '.cache', 'npm'),
        PYTHONUTF8: '1',
        PYTHONIOENCODING: 'utf-8',
        ...(command === uv ? { TEMP: runtimeTemp, TMP: runtimeTemp, TMPDIR: runtimeTemp } : {}),
        ...options.env,
      },
    });
    children.add(child);
    let output = '';
    child.stdout?.on('data', (chunk) => {
      output += chunk.toString();
    });
    child.once('error', (error) => {
      children.delete(child);
      reject(new Error(`No se pudo ejecutar ${command}: ${error.message}`));
    });
    child.once('exit', (code) => {
      children.delete(child);
      if (code === 0 || stopping) resolve(output.trim());
      else
        reject(
          Object.assign(new Error(`${path.basename(command)} terminó con código ${code}.`), {
            output,
          }),
        );
    });
  });
}

const backend = (...args) => run(uv, ['run', '--locked', ...args], backendDirectory);
const backendTests = (...args) =>
  run(uv, ['run', '--locked', 'python', '-m', 'pytest', ...args], backendDirectory, {
    env: {
      PEIN_LLM_PROVIDER: 'fake',
      PEIN_STT_PROVIDER: 'fake',
      PEIN_TTS_PROVIDER: 'fake',
    },
  });
const infrastructure = createInfrastructureTasks({
  root,
  run,
  backend: (args, env) => run(uv, ['run', '--locked', ...args], backendDirectory, { env }),
});

function npm(...args) {
  const npmCli = process.env.npm_execpath;
  if (!npmCli) throw new Error('Ejecuta las tareas desde npm run para usar el npm del proyecto.');
  return run(process.execPath, [npmCli, ...args]);
}

const frontend = (task) => npm('run', task, '--workspace', '@pein/frontend');
const lint = async () => {
  await run(process.execPath, ['--check', 'scripts/tasks.mjs']);
  await run(process.execPath, ['--check', 'scripts/infra.mjs']);
  await run(process.execPath, ['--check', 'scripts/local-network.mjs']);
  await run(process.execPath, ['--check', 'scripts/admin-local.mjs']);
  await run(process.execPath, ['--check', 'scripts/security-scan.mjs']);
  await run(process.execPath, ['--check', 'scripts/security-scan.test.mjs']);
  await backend('ruff', 'check', '.');
  await frontend('lint');
};
const formatCheck = async () => {
  await backend('ruff', 'format', '--check', '.');
  await frontend('format:check');
};
const typecheck = async () => {
  await backend('python', '-m', 'mypy');
  await frontend('typecheck');
};
const test = async () => {
  await run(process.execPath, ['--test', 'scripts/security-scan.test.mjs']);
  await backendTests();
  await frontend('test');
};
const serveBackend = () =>
  backend(
    'python',
    '-m',
    'uvicorn',
    'app.bootstrap.application:create_app',
    '--factory',
    '--host',
    '127.0.0.1',
    '--port',
    '8000',
    '--reload',
    '--reload-dir',
    'app',
    '--no-access-log',
    '--no-proxy-headers',
    '--ws-max-size',
    '65536',
    '--ws-max-queue',
    '8',
  );

const tasks = {
  setup: async () => {
    await run(uv, ['sync', '--locked'], backendDirectory);
    await npm('ci');
  },
  backend: serveBackend,
  'infra-up': infrastructure.up,
  'infra-down': infrastructure.down,
  'infra-status': infrastructure.status,
  'infra-verify': infrastructure.verify,
  'seed-local': infrastructure.seed,
  migrate: () => backend('python', '-m', 'alembic', 'upgrade', 'head'),
  'migration-check': () => backend('python', '-m', 'alembic', 'check'),
  'api-types': async () => {
    await backend('python', '-m', 'app.bootstrap.export_openapi');
    await run(process.execPath, [path.join(root, 'node_modules/openapi-typescript/bin/cli.js'),
      '.cache/openapi.json', '-o', 'frontend/src/shared/api/schema.d.ts']);
    await run(process.execPath, [path.join(root, 'node_modules/prettier/bin/prettier.cjs'),
      '--write', 'frontend/src/shared/api/schema.d.ts']);
  },
  'test-integration': () => backendTests('-m', 'integration'),
  'llm-smoke': () => backend('python', '-m', 'app.bootstrap.llm_smoke', ...process.argv.slice(3)),
  'analysis-demo': () => backend('python', '-m', 'app.bootstrap.analysis_demo', ...process.argv.slice(3)),
  'evaluation-demo': () => backend('python', '-m', 'app.bootstrap.evaluation_demo', ...process.argv.slice(3)),
  'telemetry-prune': () => backend('python', '-m', 'app.bootstrap.telemetry_maintenance', ...process.argv.slice(3)),
  dev: async () => {
    const servers = [serveBackend(), frontend('dev')];
    try {
      await Promise.race(servers);
    } finally {
      stopChildren();
      await Promise.allSettled(servers);
    }
  },
  lint,
  typecheck,
  test,
  'format-check': formatCheck,
  format: async () => {
    await backend('ruff', 'format', '.');
    await frontend('format');
  },
  check: async () => {
    await lint();
    await formatCheck();
    await typecheck();
    await test();
    await frontend('build');
  },
};

const selected = process.argv[2];
if (!Object.hasOwn(tasks, selected ?? '')) {
  console.error(`Tarea desconocida. Opciones: ${Object.keys(tasks).join(', ')}`);
  process.exitCode = 1;
} else {
  try {
    await tasks[selected]();
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    stopChildren();
    process.exitCode = 1;
  }
}
