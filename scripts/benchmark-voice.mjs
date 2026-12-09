import { execFileSync, spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { chromium } from "@playwright/test";

const originArgument = process.argv[2] ?? "";
const origin = URL.parse(originArgument);
if (
  !origin ||
  origin.protocol !== "https:" ||
  !origin.hostname.endsWith(".ts.net") ||
  !origin.port ||
  origin.origin !== originArgument
) {
  throw new Error("Indica únicamente el origen HTTPS de Tailscale del piloto aislado.");
}

const utterances = [
  "Buenos días. ¿Puedo hacerle una pregunta sobre cómo planifican sus compras?",
  "¿Cómo gestionan actualmente las reposiciones cuando sube la demanda?",
  "¿Quién revisa los pedidos antes de enviarlos a los proveedores?",
  "¿Qué información necesitan para dar por cerrado un pedido?",
  "¿Qué tareas les llevan más tiempo en una semana normal?",
  "¿En qué situaciones aparece un retraso en el abastecimiento?",
  "¿Podría darme un ejemplo de un pedido que haya costado coordinar?",
  "¿Qué ocurre cuando cambian la fecha acordada con un proveedor?",
  "¿Qué parte de la coordinación depende de llamadas o correos?",
  "¿Dónde detecta su equipo las diferencias entre pedido y entrega?",
  "Cuando se retrasa una entrega, ¿quién se ocupa de avisar al cliente?",
  "¿Qué consecuencias tiene un cambio de último minuto para el almacén?",
  "¿Cómo influye esa incertidumbre en las previsiones de su equipo?",
  "¿Qué sucede con las otras tareas cuando hay que resolver una incidencia?",
  "¿Qué coste tiene repetir ese proceso varias veces al mes?",
  "¿Qué información le ayudaría a anticipar un pedido urgente?",
  "¿Qué valoraría más para revisar todos los pedidos pendientes de un vistazo?",
  "¿Cómo sabría que una mejora está ahorrando tiempo de verdad?",
  "¿Qué parte del proceso conservaría tal como está?",
  "¿Qué tendría que comprobar antes de recomendar un cambio a su equipo?",
  "¿Hay algún plazo de compra que deba tener en cuenta?",
  "¿Qué criterio utiliza para comparar propuestas de distintos proveedores?",
  "¿Hay alguien más que necesite entender bien las condiciones?",
  "¿Qué objeción cree que pondría primero la persona que aprueba el pedido?",
  "¿Qué ejemplo de su trabajo me ayudaría a preparar una propuesta concreta?",
  "¿Qué información debería aparecer primero en nuestro resumen?",
  "¿Cómo prefiere que documentemos los puntos que hemos hablado?",
  "¿Qué le parece si comprobamos el alcance sobre un caso sencillo?",
  "¿Qué dato le gustaría validar antes de plantear un paso siguiente?",
  "¿Tiene sentido revisar ese caso en una conversación breve la semana que viene?",
];

const prepareAudio = `
import base64, json, ssl, sys, urllib.request

context = ssl.create_default_context(cafile="/run/pein-voice/ca.pem")
client = urllib.request.build_opener(
    urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=context)
)
results = []
for text in json.load(sys.stdin):
    payload = json.dumps({
        "model": "piper", "voice": "es_ES-davefx-medium", "input": text,
        "response_format": "wav",
    }).encode()
    request = urllib.request.Request(
        "https://voice-provider:8443/v1/audio/speech", data=payload,
        headers={"Content-Type": "application/json"},
    )
    with client.open(request, timeout=15) as response:
        audio = response.read(1048577)
    if len(audio) > 1048576:
        raise ValueError("Synthetic voice sample is too large")
    results.append(base64.b64encode(audio).decode("ascii"))
json.dump(results, sys.stdout)
`;

function docker(args, options = {}) {
  return execFileSync("docker", args, {
    encoding: "utf8",
    stdio: ["pipe", "pipe", "ignore"],
    ...options,
  }).trim();
}

const project = "label=com.docker.compose.project=pein-hp-voice";
const services = [
  "api",
  "worker",
  "voice-provider",
  "voice-whisper",
  "voice-llama",
  "voice-piper",
];
const containers = Object.fromEntries(
  services.map((name) => {
    const id = docker([
      "ps", "--filter", project, "--filter", `label=com.docker.compose.service=${name}`,
      "--format", "{{.ID}}",
    ]);
    if (!/^[\da-f]{12,64}$/.test(id)) throw new Error(`Servicio del piloto no disponible: ${name}.`);
    return [name, id];
  }),
);
const configuredOrigin = docker([
  "exec", containers.api, "python", "-c",
  "import os; print(os.environ['PEIN_SUPABASE_URL'])",
]);
if (configuredOrigin !== origin.origin) {
  throw new Error("El origen indicado no pertenece al proyecto aislado activo.");
}

console.log("Generando 30 muestras ficticias en memoria con la voz del piloto.");
const audioFiles = JSON.parse(docker(
  ["exec", "-i", containers.api, "python", "-c", prepareAudio],
  { input: JSON.stringify(utterances), maxBuffer: 32 * 1024 * 1024 },
));

function monitorUsage() {
  const usage = Object.fromEntries(
    services.map((name) => [name, { samples: 0, peakCpuPercent: 0, peakMemoryMiB: 0 }]),
  );
  const process = spawn(
    "docker", ["stats", "--format", "{{json .}}", ...Object.values(containers)],
    { windowsHide: true, stdio: ["ignore", "pipe", "ignore"] },
  );
  // A missing producer leaves samples at zero and fails the measurement gate.
  process.on("error", () => {});
  const lines = createInterface({ input: process.stdout });
  lines.on("line", (line) => {
    try {
      // Docker may prefix an ANSI terminal refresh sequence to each observation.
      const { ID, CPUPerc, MemUsage } = JSON.parse(line.slice(line.indexOf("{")));
      const name = services.find((key) => containers[key].startsWith(ID));
      const memory = /^([\d.]+)\s*(B|KiB|MiB|GiB)\b/.exec(MemUsage);
      const cpu = Number.parseFloat(CPUPerc);
      if (!name || !memory || !Number.isFinite(cpu)) return;
      const memoryMiB = Number(memory[1]) * { B: 1 / 1048576, KiB: 1 / 1024, MiB: 1, GiB: 1024 }[memory[2]];
      usage[name].samples += 1;
      usage[name].peakCpuPercent = Math.max(usage[name].peakCpuPercent, cpu);
      usage[name].peakMemoryMiB = Math.max(usage[name].peakMemoryMiB, memoryMiB);
    } catch (error) {
      if (!(error instanceof SyntaxError)) throw error;
    }
  });
  return {
    usage,
    stop() {
      lines.close();
      process.kill();
    },
  };
}

async function benchmarkInBrowser({ token, audioFiles, organization, simulation, expectedOrigin }) {
  if (location.origin !== expectedOrigin) return { durations: [], error: "origin" };
  const socketUrl = new URL(`/api/v1/organizations/${organization}/simulations/${simulation}/voice/live`, location.origin);
  socketUrl.protocol = "wss:";
  let socket;
  const queue = [];
  let wake;
  const wakeReader = () => wake?.();
  const command = (message) => socket.send(JSON.stringify(message));
  const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

  async function next() {
    while (!queue.length) {
      if (socket.readyState !== WebSocket.OPEN) throw new Error("connection");
      await new Promise((resolve, reject) => {
        const timer = setTimeout(() => reject(new Error("timeout")), 30000);
        wake = () => {
          clearTimeout(timer);
          wake = undefined;
          resolve();
        };
      });
    }
    const entry = queue.shift();
    if (typeof entry !== "string") return entry;
    const parsed = JSON.parse(entry);
    if (parsed.type === "error") throw new Error("provider");
    return parsed;
  }

  const audio = new AudioContext();
  const durations = [];
  let stage = "audio";
  try {
    await Promise.race([audio.resume(), delay(3000).then(() => { throw new Error("audio"); })]);
    // Measure the media pipeline in the browser with known end-of-speech audio fixtures.
    const fixtures = [];
    for (const encoded of audioFiles) {
      const bytes = Uint8Array.from(atob(encoded), (byte) => byte.charCodeAt(0));
      const decoded = await audio.decodeAudioData(bytes.buffer);
      const offline = new OfflineAudioContext(1, Math.ceil(decoded.duration * 16000), 16000);
      const source = offline.createBufferSource();
      source.buffer = decoded;
      source.connect(offline.destination);
      source.start();
      const samples = (await offline.startRendering()).getChannelData(0);
      let end = samples.length;
      while (end > 0 && Math.abs(samples[end - 1]) < 0.008) end -= 1;
      if (!end || end > 16000 * 15) throw new Error("fixture");
      const pcm = new ArrayBuffer(end * 2);
      const view = new DataView(pcm);
      for (let i = 0; i < end; i += 1) {
        view.setInt16(i * 2, Math.max(-32768, Math.min(32767, samples[i] * 32768)), true);
      }
      fixtures.push(pcm);
    }

    stage = "connection";
    socket = new WebSocket(socketUrl);
    socket.binaryType = "arraybuffer";
    socket.addEventListener("message", (event) => {
      queue.push(event.data);
      wakeReader();
    });
    socket.addEventListener("close", wakeReader);
    await Promise.race([
      new Promise((resolve, reject) => {
        socket.addEventListener("open", resolve, { once: true });
        socket.addEventListener("error", reject, { once: true });
      }),
      delay(7000).then(() => { throw new Error("connection"); }),
    ]);
    command({ type: "authenticate", access_token: token });
    const ready = await next();
    if (ready.type !== "ready" || ready.input_sample_rate !== 16000) throw new Error("contract");
    let revision = ready.revision;
    let ended = false;

    for (const pcm of fixtures) {
      stage = "capture";
      const started = performance.now();
      for (let offset = 0; offset < pcm.byteLength; offset += 1280) {
        const end = Math.min(offset + 1280, pcm.byteLength);
        await delay(Math.max(0, started + (end / 32) - performance.now()));
        socket.send(pcm.slice(offset, end));
      }
      const endOfSpeech = performance.now();
      // The app confirms 560 ms of silence before submitting an utterance.
      for (let frame = 1; frame <= 14; frame += 1) {
        await delay(Math.max(0, endOfSpeech + frame * 40 - performance.now()));
        socket.send(new ArrayBuffer(1280));
      }
      const id = crypto.randomUUID();
      command({ type: "turn", command_id: id, expected_revision: revision });
      stage = "reply";
      let message = await next();
      while (message.type === "state") message = await next();
      if (
        message.type !== "reply" || message.command_id !== id || message.mime_type !== "audio/wav"
        || !Number.isInteger(message.byte_count) || message.byte_count <= 0
        || message.byte_count > 10 * 1024 * 1024
      ) {
        throw new Error("reply");
      }
      const data = new Uint8Array(message.byte_count);
      let cursor = 0;
      message = await next();
      while (message instanceof ArrayBuffer) {
        data.set(new Uint8Array(message), cursor);
        cursor += message.byteLength;
        message = await next();
      }
      if (cursor !== data.byteLength || message.type !== "reply_end" || message.command_id !== id) {
        throw new Error("reply");
      }

      stage = "playback";
      const decoded = await audio.decodeAudioData(data.buffer);
      const signal = decoded.getChannelData(0);
      const firstSample = signal.findIndex((value) => Math.abs(value) >= 0.008);
      if (firstSample === -1) throw new Error("silent");
      const player = audio.createBufferSource();
      player.buffer = decoded;
      player.connect(audio.destination);
      const start = audio.currentTime + 0.03;
      await new Promise((resolve) => {
        player.onended = resolve;
        player.start(start);
      });
      const output = audio.getOutputTimestamp();
      if (!output.performanceTime) throw new Error("playback_timestamp");
      const firstOutput = output.performanceTime
        + 1000 * (start + firstSample / decoded.sampleRate - output.contextTime);
      const duration = firstOutput - endOfSpeech;
      if (!Number.isFinite(duration) || duration <= 0) throw new Error("invalid_timing");

      stage = "commit";
      command({ type: "playback", command_id: id, completed: true });
      const committed = await next();
      if (committed.type !== "session" || !Number.isInteger(committed.session.revision)) {
        throw new Error("commit");
      }
      durations.push(duration);
      revision = committed.session.revision;
      ended = committed.session.status === "ENDED";
      if (ended && durations.length < fixtures.length) {
        return { durations, error: "call_ended" };
      }
    }
    if (!ended) {
      stage = "hangup";
      command({ type: "hangup" });
      const final = await next();
      if (final.type !== "session" || final.session.status !== "ENDED") throw new Error("hangup");
    }
    return { durations, error: null };
  } catch {
    return { durations, error: stage };
  } finally {
    socket?.close();
    await audio.close();
  }
}

const browser = await chromium.launch({
  channel: process.env.PEIN_BENCHMARK_BROWSER || "msedge",
  headless: false,
});
let monitor;
try {
  const page = await browser.newPage();
  const bearer = page.waitForRequest(
    async (request) => new URL(request.url()).origin === origin.origin
      && new URL(request.url()).pathname.startsWith("/api/v1/")
      && Boolean((await request.headerValue("authorization"))?.startsWith("Bearer ")),
    { timeout: 180000 },
  );
  const opened = page.waitForURL(/\/simulation\/[\da-f-]{36}\/[\da-f-]{36}(?:[?#]|$)/i, {
    timeout: 180000,
  });
  console.log("Entra con una cuenta ficticia e inicia una práctica por texto en el navegador.");
  const [request] = await Promise.all([bearer, opened, page.goto(new URL("/login", origin).href)]);
  const active = new URL(page.url());
  const authorization = await request.headerValue("authorization");
  if (active.origin !== origin.origin || !authorization?.startsWith("Bearer ")) {
    throw new Error("La sesión de pruebas no coincide con el origen aislado.");
  }
  const [, , organization, simulation] = active.pathname.split("/");
  monitor = monitorUsage();
  const measured = await page.evaluate(benchmarkInBrowser, {
    token: authorization.slice(7), audioFiles, organization, simulation, expectedOrigin: origin.origin,
  });
  const ordered = measured.durations.toSorted((a, b) => a - b);
  const middle = Math.floor(ordered.length / 2);
  const median = ordered.length % 2 ? ordered[middle] : (ordered[middle - 1] + ordered[middle]) / 2;
  const p95 = ordered[Math.ceil(0.95 * ordered.length) - 1];
  const passed = !measured.error && ordered.length === 30 && median <= 1500 && p95 <= 3000
    && Object.values(monitor.usage).every(({ samples }) => samples > 0);
  console.log(JSON.stringify({
    turns: ordered.length,
    medianMs: ordered.length ? Math.round(median) : null,
    p95Ms: ordered.length ? Math.round(p95) : null,
    errorStage: measured.error,
    usage: monitor.usage,
    passed,
  }, null, 2));
  if (!passed) process.exitCode = 1;
} catch {
  console.error("La medición no terminó. Comprueba el acceso del piloto y la sesión de práctica.");
  process.exitCode = 1;
} finally {
  monitor?.stop();
  await browser.close();
}
