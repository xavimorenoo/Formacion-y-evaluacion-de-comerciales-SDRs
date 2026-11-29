# Pein

**Español** · [English](README.en.md)

Pein es una aplicación web instalable para practicar conversaciones comerciales, formar equipos y evaluar candidatos mediante simulaciones de llamadas. El comercial conversa con un prospecto simulado y recibe un informe con evidencias de su propia práctica.

[Acceso e instalación](#acceso-e-instalación) · [Funcionalidades](#funcionalidades) · [Stack y arquitectura](#stack-y-arquitectura) · [Mantenimiento y seguridad](#mantenimiento-y-seguridad)

![Práctica de una llamada comercial en Pein con un prospecto simulado y el historial de la conversación](docs/images/pein-practice.png)

*Captura de una práctica con datos ficticios. La interfaz indica cuándo las respuestas son simuladas.*

## Acceso e instalación

1. Pide al administrador el enlace HTTPS de Pein y el acceso a la red de Tailscale de la instancia oficial.
2. Conecta tu dispositivo a Tailscale y abre el enlace. Regístrate o entra con el correo autorizado. Si es tu primera vez, confirma el correo. Selecciona tu organización en **Mi espacio**. Si aún no aparece, pide al administrador que te añada.
3. Para instalar Pein como PWA, abre **Instalar Pein y ayuda de conexión** en la pantalla de acceso o **Instalar y conexión** en **Cuenta**. También puedes abrir la ruta `/install` en la misma dirección.

| Dispositivo | Instalar |
| --- | --- |
| iPhone y iPad | En Safari, abre **Compartir → Añadir a pantalla de inicio**. Activa **Abrir como app web** si aparece. |
| Android | En Chrome u otro navegador compatible, abre el menú y pulsa **Instalar app** o **Añadir a pantalla de inicio**. |
| Ordenador | En Chrome o Edge, usa el icono **Instalar** de la barra de direcciones o la opción equivalente en el menú. |

Puedes usar Pein en el navegador sin instalarlo. La instalación añade un icono y una ventana propia. El inicio de sesión, las prácticas y los informes requieren conexión al servidor. Si pierdes el acceso a tu cuenta, contacta con el administrador para recuperarla. [Guía de la PWA](docs/PWA.md) · [Manual de uso](docs/INSTALLATION_AND_USER_GUIDE.md#4-uso-cotidiano-por-perfil)

## Funcionalidades

| Área | Qué puedes hacer |
| --- | --- |
| **Práctica comercial** | Preparar una hipótesis de dolor, practicar una llamada con un prospecto simulado por texto o por turnos de voz y recuperar el historial de la conversación. |
| **Escenarios** | Diseñar un prospecto, su contexto, los hechos que puede revelar y sus objeciones. Revisar y publicar versiones inmutables para que cada intento conserve su contexto. La generación asistida propone borradores para revisión. |
| **Coaching e informes** | Consultar intervenciones de coaching durante la práctica y volver a un punto de la llamada cuando el modo lo permite. Revisar la rúbrica, las evidencias, el marco SPIN y la transcripción después de finalizar. |
| **Equipos y progreso** | Organizar miembros y roles, asignar prácticas, consultar el progreso propio o del equipo según permisos y comparar intentos de la misma versión del escenario. |
| **Aprendizaje compartido** | Publicar replays y momentos de aprendizaje revisados para que los miembros autorizados de la organización los consulten. |
| **Selección de candidatos** | Preparar baterías de dos o tres pruebas y generar enlaces de invitación asociados al correo de cada candidato. El responsable decide qué resultados comparte al completar la batería. |

![Informe de una llamada en Pein con la puntuación global y el desglose SPIN](docs/images/pein-report.png)

*Captura de un informe de prueba generado por el worker. Los valores de la simulación ilustran la interfaz.*

Los proveedores predeterminados simulan la conversación, la transcripción, la voz y la evaluación. El operador puede configurar endpoints compatibles para funciones de IA y voz con credenciales del servidor. [Arquitectura de IA y voz](docs/AI_ARCHITECTURE.md)

## Stack y arquitectura

Pein usa un **monolito modular**. La API y el worker ejecutan el mismo backend en procesos separados. Los casos de uso coordinan las reglas de dominio y usan interfaces para acceder a persistencia, trabajos y proveedores. Los adaptadores implementan esas interfaces.

| Capa | Tecnologías y responsabilidades |
| --- | --- |
| **Frontend** | React 19, TypeScript, Vite, React Router y TanStack Query. Workbox genera el service worker de la PWA y limita su caché a los recursos estáticos públicos. |
| **API y tiempo real** | Python 3.12, FastAPI, Pydantic y Uvicorn. El contrato OpenAPI de la API REST permite generar los tipos del cliente. WebSocket transporta los turnos y eventos de las prácticas. |
| **Identidad y datos** | Supabase Auth y Storage autoalojados, PostgreSQL 17, SQLAlchemy asíncrono, psycopg y Alembic. Los datos de negocio se consultan a través de la API y las políticas RLS de PostgreSQL refuerzan el aislamiento entre organizaciones. |
| **Procesamiento en segundo plano** | Redis y Dramatiq gestionan la cola. El worker procesa las evaluaciones y guarda su resultado en PostgreSQL para que el informe esté disponible al consultar la práctica. |
| **Infraestructura** | Docker Compose ejecuta los servicios. Nginx sirve la PWA y enruta API, WebSocket y Auth. Tailscale Serve ofrece el acceso HTTPS a la instancia del servidor. |

```mermaid
flowchart LR
    Device["Navegador / PWA"] -->|"HTTPS autorizado"| Serve["Tailscale Serve"]
    Serve --> Proxy["Nginx"]
    Proxy -->|"Recursos estáticos"| Web["React y Workbox"]
    Proxy -->|"REST y WebSocket"| API["FastAPI"]
    Proxy -->|"Identidad"| Auth["Supabase Auth"]
    API --> DB[("PostgreSQL")]
    API --> Queue[("Redis")]
    Queue --> Worker["Dramatiq"]
    Worker --> DB
    Auth --> DB
    API --> Storage["Supabase Storage"]
    Storage --> DB
```

[Arquitectura del sistema](docs/ARCHITECTURE.md) · [Modelo de datos](docs/DATABASE.md) · [Observabilidad](docs/OBSERVABILITY.md)

## Mantenimiento y seguridad

Los próximos desarrollos parten de `main` en este repositorio. El propietario autoriza las contribuciones y fusiona las *pull requests* que pasan CI. El entorno local queda en la guía de infraestructura para el mantenimiento autorizado. [Infraestructura de desarrollo](infra/README.md) · [CI](.github/workflows/ci.yml)

El servidor se gestiona con el paquete de Docker Compose para el HP. El administrador distribuye el enlace de Tailscale por un canal autorizado y guarda credenciales, datos y copias fuera de Git. La base de datos, Redis y las rutas administrativas quedan en la red interna. El repositorio aplica escaneo de secretos y protección de `main`. [Paquete del servidor](infra/hp) · [Auditoría de seguridad](docs/SECURITY_AUDIT.md) · [Permiso de uso](LICENSE)
