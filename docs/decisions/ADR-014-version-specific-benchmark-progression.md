# ADR-014 — Benchmarking de una versión sellada

Fecha: 2026-10-16. Estado: implementado en el Checkpoint 20, validado manualmente y aprobado por Xavier. El 19 fue aprobado por Xavier y cerrado en `2c1705d`.

## Contexto

El catálogo de entrenamiento muestra la última versión, mientras briefing/inicio y asignaciones ya aceptan una versión exacta. La analítica de los checkpoints 14-15 ofrece comparaciones iniciales por versión; el 20 necesita un recorrido explícito para repetir esa versión y revisar la evolución específica entre intentos.

Crear otra simulación con la misma versión no es un rewind. Cada llamada conserva identidad, fecha, hipótesis, transcript, evaluación y ramas independientes. Una nueva publicación no debe cambiar el objetivo de un enlace de repetición.

## Decisión

`BenchmarkScenario` es un read model de una versión y de las prácticas propias del participante. No duplica escenarios, asignaciones o resultados ni introduce una tabla mutable de puntuaciones. Se añade dentro del módulo analytics: tipos/agregación puros, caso de uso sobre `BenchmarkReader`, adaptador SQL y API. Bootstrap compone el adaptador. Sin dependencias ni migración nuevas; continúan 33 tablas privadas y head Alembic `975d1408d700`.

Los endpoints autenticados `/organizations/{org}/benchmarks` y `/{version}` usan `simulation.read_own`, membresía vigente y el contexto de RLS existente. El listado ofrece hasta 100 versiones con prácticas propias. Abrir una versión publicada sin intentos permite comenzar desde vacío. Archivar el escenario conserva la lectura histórica y deshabilita repetirlo; el runner vuelve a comprobar estado/permisos al iniciar.

La numeración cuenta todos los intentos de esa versión, en orden cronológico con UUID como desempate. El histórico usa páginas de veinte, más recientes primero; las series usan como máximo los cien intentos más recientes, con aviso de truncamiento. Primera/última significa dentro de esa muestra y de una serie concreta. Una sola observación no produce diferencias; un valor N/A no se convierte en cero. No se inventan resultados de evaluaciones pendientes, fallidas o incompatibles.

## Condiciones observadas

Sólo se agrupan llamadas finalizadas, sin coach pendiente y con evaluación completada validada contra simulación, rama, revisión, hash de escenario y rúbrica actuales. La clave incluye versión exacta, hash, motor, asistencia, modo coach final, modalidad, perfiles STT/TTS observados, configuraciones observadas de análisis y estado/proveedor/modelo/prompt de evaluación. Una modificación de cualquiera separa las series. Se conservan series asistidas, identificadas explícitamente.

Modalidad `TEXT`, `VOICE` o `MIXED` según cobertura de audio de turnos efectivos confirmados. Una CTE recursiva proyecta los mismos límites de herencia de `effective_replay`: conserva prefijos parentales y excluye turnos/eventos descartados. Lee identificadores y metadatos existentes bajo autorización propia; no calcula nuevas estadísticas de duración ni abre acceso de managers a voz ajena. Los perfiles del analizador usan sólo metadatos de eventos efectivos. No cambia motor, scoring, voz o proveedores.

Se muestran Global, las cuatro capas SPIN y dimensiones existentes con primera/última/diferencia; gráfico por orden de intento y listado de fechas/puntuaciones enlazado a informes. La diferencia describe observaciones, no una mejora causal ni certificación. El seed y la conversación pueden variar. No existe trazabilidad histórica completa del proveedor del prospecto ni una versión temporal independiente para todas las llamadas antiguas; no se afirma igualdad de condiciones no registradas. Las versiones de motor/política deberán evolucionar explícitamente si cambian sus reglas. La trazabilidad ampliada de IA permanece en el 23.

## Integración y alcance del manager

Entrenamiento, briefing, asignaciones, histórico propio e informe enlazan al benchmark. El informe añade el UUID de versión como campo opcional al final de su contrato, conservando compatibilidad de copias antiguas. Repetir utiliza la ruta de briefing existente con `?version=UUID`; el inicio existente crea una simulación independiente de esa versión.

El manager reutiliza las asignaciones del 15 para fijar la misma versión y un plazo, por ejemplo para revisar hoy, dentro de dos semanas y dos meses. Una asignación vigente permite repetirla; para sustituir su plazo existe cancelación y nueva asignación. El plazo no programa liberación futura ni envía recordatorios. No se introduce un scheduler ni comparación entre personas. La nueva vista muestra exclusivamente progreso propio, incluso para cuentas manager; sus permisos de equipo y comparaciones del 15 permanecen intactos.

Frontend carga la pantalla de forma diferida, separa consultas por usuario/organización/versión/página y mantiene datos sólo en memoria, con `gcTime: 0` y HTTP `no-store`. Un error oculta el contenido anterior. El detalle refresca cada diez segundos para recoger evaluaciones/archivo y vuelve a verificar al recuperar foco. Sesión en memoria y caché PWA privada siguen sin cambios.

## Alternativas descartadas

Una entidad persistida de benchmark con calendario/slots duplicaría estado que no necesita el alcance del 20. Una copia de evaluaciones congelaría resultados y exigiría más retención. Comparar sólo por título o por última versión mezclaría mundos distintos. Un único promedio entre modalidades/asistencia/configuraciones ocultaría cambios de condiciones. Se conserva la implementación de asignaciones y el almacenamiento de simulaciones/evaluaciones existentes.

Mejoras de voz/IA siguen aplazadas según Xavier. PWA avanzada, auditoría de producción, performance/trazabilidad y guía completa permanecen en 21-25.
