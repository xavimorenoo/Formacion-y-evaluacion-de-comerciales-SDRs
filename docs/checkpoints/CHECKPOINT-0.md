# Checkpoint 0 — Registro histórico

> Registro del estado entregado en el Checkpoint 0. Xavier validó la arquitectura y autorizó el Checkpoint 1 el 2026-09-09, tras confirmar Clean Architecture y SOLID. Las comprobaciones de 13 documentos corresponden a aquella fase; el estado actual se registra en ../PROGRESS.md.

## Estado en el momento de la entrega

- Fecha: 2026-09-09.
- Fase: Checkpoint 0 — Discovery y arquitectura.
- Entrega: documentación y comprobaciones documentales completadas; validación manual de Xavier pendiente.
- Checkpoints 1-25: no iniciados. Consultar [ROADMAP](../ROADMAP.md).
- No se ha inicializado aplicación, instalado dependencias, configurado Supabase, creado migraciones, hecho commits ni desplegado.
- Próxima acción autorizable: `CONTINUAR CHECKPOINT 1` tras revisar esta entrega.

## Discovery

Repositorio inicialmente sin aplicación: solo `README.md` y `.git`. Rama `main`, commit de partida `ea8e5b6` (`Initial commit`), sin cambios locales. Se inspeccionaron inventario completo de archivos del proyecto, archivos versionados, estado/historial y posibles `AGENTS.md` del proyecto/ascendientes; no se encontraron instrucciones adicionales ni manifests.

Se leyó la especificación adjunta completa y se respetó su instrucción de empezar exclusivamente por documentación. La guía de interfaces web se consultó antes de conocer esa restricción; su flujo de diseño/implementación no se aplica a esta fase. La guía de Supabase se utilizó solo para contrastar decisiones arquitectónicas.

## Entregado

Arquitectura modular y dependencias, estructura futura, mapa de contextos, límites de API/WS/frontend/PWA, dominio sellado y reglas, flujo de turno, reintentos y concurrencia, ramas/rewind, evaluación híbrida, modelo de base de datos con relaciones/índices, seguridad, cinco ADRs y roadmap completo.

El Checkpoint 0 propone garantías y pruebas futuras; no afirma que existan ya controles de runtime. La estructura creada es únicamente `docs/` y `docs/decisions/`, además de actualizar el README.

## Archivos exactos

Modificado:

- `README.md` — nombre legible, estado y navegación de la documentación.

Creados:

- `docs/ARCHITECTURE.md` — discovery, módulos, capas, diagramas, stack y estructura futura.
- `docs/DOMAIN.md` — agregados, facts, motor, tiempo, rewind, scoring y criterios de prueba.
- `docs/DATABASE.md` — modelo lógico, ER, constraints, índices y evolución de migraciones.
- `docs/AI_ARCHITECTURE.md` — responsabilidades IA, ports, barrera factual y trazabilidad.
- `docs/SECURITY.md` — aislamiento, RBAC, sesión, almacenamiento y privacidad.
- `docs/ROADMAP.md` — checkpoints 0-25 y commits sugeridos.
- `docs/PROGRESS.md` — este registro de entrega y validación.
- `docs/decisions/ADR-001-modular-monolith.md` — monolito modular.
- `docs/decisions/ADR-002-supabase.md` — frontera de Supabase y migraciones.
- `docs/decisions/ADR-003-ai-provider-abstraction.md` — IA por ports y salida factual controlada.
- `docs/decisions/ADR-004-redis-jobs.md` — worker, outbox, idempotencia y recuperación.
- `docs/decisions/ADR-005-sealed-scenarios-and-rewind.md` — versiones, eventos y ramas.

## Verificaciones de esta entrega

Resultados obtenidos:

| Comprobación ejecutada | Resultado |
| --- | --- |
| Comprobador documental temporal con Node (`node --input-type=module -e $docCheck`) | PASS: 13 archivos; UTF-8 válido, salto final, sin espacios finales, un H1 por archivo y bloques de código balanceados con lenguaje |
| Enlaces locales y tablas | PASS: 30 destinos internos existentes, 16 tablas con columnas consistentes |
| Diagramas | 6 bloques Mermaid presentes y correctamente delimitados; no se ha ejecutado un renderizador Mermaid |
| Roadmap e inventario | PASS: checkpoints 0-25 una vez cada uno; los 13 archivos enumerados; cinco ADRs propuestos |
| `git -c core.excludesFile= -c core.autocrlf=false diff --check` | PASS, exit 0; complementado por el comprobador que incluye archivos nuevos no versionados |
| `git -c core.excludesFile= status --short --untracked-files=all` | Un README modificado y 12 documentos nuevos; ningún archivo de aplicación |

El comprobador Node se ejecutó como script temporal en el comando, sin agregar un runner o dependencias al proyecto. Para repetir las comprobaciones básicas de documentos y enlaces se puede ejecutar este bloque completo en PowerShell desde la raíz:

```powershell
$ErrorActionPreference = 'Stop'
$docFiles = @(Get-Item -LiteralPath .\README.md) + @(Get-ChildItem -LiteralPath .\docs -Recurse -File)
if ($docFiles.Count -ne 13) { throw 'El inventario debe contener 13 documentos.' }
$docLinkCount = 0
foreach ($docFile in $docFiles) {
    if ($docFile.Extension -ne '.md') { throw "Archivo fuera de alcance: $($docFile.Name)" }
    $docText = [System.IO.File]::ReadAllText($docFile.FullName, [System.Text.UTF8Encoding]::new($false, $true))
    if (-not $docText.EndsWith("`n")) { throw "Falta salto final: $($docFile.Name)" }
    if ($docText -match '(?m)[^\S\r\n]+$') { throw "Espacios finales: $($docFile.Name)" }
    $docFences = [regex]::Matches($docText, '(?m)^```[^\r\n]*\r?$')
    if ($docFences.Count % 2 -ne 0) { throw "Bloques sin cerrar: $($docFile.Name)" }
    $docProse = [regex]::Replace($docText, '(?ms)^```[^\r\n]*\r?\n.*?^```\r?$', '')
    foreach ($docLink in [regex]::Matches($docProse, '\[[^\]\n]+\]\(([^)]+)\)')) {
        $docTarget = $docLink.Groups[1].Value
        if ($docTarget -match '^(https?:|#)') { continue }
        $docDestination = Join-Path $docFile.DirectoryName ($docTarget.Split('#')[0])
        if (-not (Test-Path -LiteralPath $docDestination -PathType Leaf)) { throw "Enlace roto: $docDestination" }
        $docLinkCount++
    }
}
$docRoadmap = Get-Content -LiteralPath .\docs\ROADMAP.md -Raw -Encoding utf8
$docCheckpointIds = @([regex]::Matches($docRoadmap, '(?m)^\| (\d+) \|') | ForEach-Object { [int]$_.Groups[1].Value })
if (($docCheckpointIds -join ',') -ne ((0..25) -join ',')) { throw 'Roadmap incompleto o desordenado.' }
Write-Output "PASS: $($docFiles.Count) documentos, $docLinkCount enlaces internos y 26 checkpoints."
```

Las comprobaciones pertinentes son formato y coherencia documental, enlaces locales, codificación, bloques de código, inventario y cobertura del roadmap. pytest/Ruff/mypy, Vitest/ESLint/build y E2E no son aplicables aún: no hay código, paquetes ni configuración de esas herramientas. No se crean suites artificiales para simular su ejecución.

Los diagramas se entregan en Mermaid. Su revisión visual en un visor compatible forma parte del checklist manual; no se sustituirá por afirmar que una aplicación ha sido probada.

## Cómo revisarlo manualmente

En PowerShell desde la raíz del proyecto:

```powershell
Get-Content -LiteralPath .\README.md -Raw -Encoding utf8
Get-Content -LiteralPath .\docs\ARCHITECTURE.md -Raw -Encoding utf8
Get-Content -LiteralPath .\docs\DOMAIN.md -Raw -Encoding utf8
Get-Content -LiteralPath .\docs\DATABASE.md -Raw -Encoding utf8
Get-Content -LiteralPath .\docs\SECURITY.md -Raw -Encoding utf8
Get-Content -LiteralPath .\docs\PROGRESS.md -Raw -Encoding utf8
git -c core.excludesFile= -c core.autocrlf=false diff --check
git -c core.excludesFile= status --short --untracked-files=all
```

Los parámetros `-c` solo se aplican a ese comando; no modifican configuración Git. `core.excludesFile=` evita el archivo de ignore global inaccesible en este entorno; `core.autocrlf=false` evita la advertencia de conversión LF/CRLF durante la lectura del diff. Un primer intento de usar `NUL` como ignore falló y se sustituyó por el valor vacío, verificado con exit 0. No se ha cambiado el formato global del repositorio.

Abrir primero el README en vista Markdown y seguir sus enlaces. Revisar los diagramas de arquitectura, dependencias, facts, secuencia y relaciones. Los archivos nuevos todavía no aparecen en `git diff` hasta añadirlos; se pueden leer sin añadir ni confirmar nada. No hay comando `dev` disponible en este checkpoint.

## Checklist para Xavier

- [ ] Confirmar que backend y worker comparten un monolito modular y el dominio no depende de proveedores.
- [ ] Validar los módulos, incluyendo `hiring` separado para selección y «equipo = organización» inicialmente.
- [ ] Revisar snapshots de escenario, FK por tenant/versión y protección de contenido sellado.
- [ ] Validar la diferencia entre fact elegible, revelado, descubierto y ofrecido.
- [ ] Revisar el plan factual restringido y su compromiso de naturalidad, en ADR-003.
- [ ] Validar rewind por ramas, point of no return y diferenciación de resultados asistidos.
- [ ] Revisar tiempo activo, pausas del coach y comportamiento ante desconexión.
- [ ] Revisar permisos de Coach/Candidate y política de resultados de selección.
- [ ] Valorar sesión frontend en memoria: recargar requeriría autenticarse de nuevo.
- [ ] Revisar coeficiente provisional 0,25 para hechos ofrecidos; los pesos finales quedan por calibrar.
- [ ] Abrir los diagramas Mermaid y comprobar que el modelo se entiende.
- [ ] Validar el Checkpoint 0 antes de autorizar el 1.

## Decisiones, límites y deuda conocida

Todos los ADRs están propuestos. Las decisiones de producto que necesitan revisión son explícitas; no bloquean terminar esta documentación. Las garantías de publicación/tenant/rewind/IA requerirán implementación y tests en sus fases. El esquema es lógico, no una migración completa.

El bootstrap fijará versiones/lockfiles. Docker y servicios no se han arrancado ni validado. Se consultaron fuentes oficiales de Supabase, SQLAlchemy y Dramatiq; los enlaces de soporte están junto a las decisiones correspondientes. El índice `changelog.md` no pudo recuperarse (tipo de contenido no admitido por el lector web y red del shell restringida); se consultó la [página HTML del changelog](https://supabase.com/changelog) como alternativa. La compatibilidad exacta se volverá a verificar antes de configurar Supabase en el Checkpoint 2.

No hay app ejecutable ni pruebas de UI en este checkpoint. No se generó un diseño visual anticipando el Checkpoint 4. No hay refactors de arquitectura existente porque no había implementación.

## Commit recomendado, no ejecutado

Después de la revisión manual:

```powershell
git add -- README.md docs
git commit -m "docs: define initial Pein architecture and domain"
```

La siguiente fase seguirá pendiente hasta recibir autorización explícita de Xavier.
