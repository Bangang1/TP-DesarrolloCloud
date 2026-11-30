# Registro de decisiones con IA

Este archivo documenta cada vez que usamos una herramienta de IA (Claude Code, Copilot, Cursor, ChatGPT, etc.) para escribir código o tomar decisiones de arquitectura en **Suchus Contract AI**.

Para cada decisión registramos:

- **Pedido:** qué le pedimos a la IA.
- **Propuesta de la IA:** qué devolvió.
- **Corrección / descarte:** qué cambiamos, rechazamos o tuvimos que corregir.
- **Validación:** cómo comprobamos que funciona (tests, pruebas manuales, revisión).
- **Revisión del equipo:** quién del grupo lo revisó. Hasta que alguien lo revise, queda `[ ] Pendiente`.

> Regla del equipo: nada generado por IA se mergea sin pasar el CI y sin que alguien del grupo lo haya leído.

---

## Plantilla

```markdown
### AAAA-MM-DD — Título corto

- **Herramienta:** (ej: Claude Code, Copilot)
- **Pedido:**
- **Propuesta de la IA:**
- **Corrección / descarte:**
- **Validación:**
- **Archivos:**
- **Revisión del equipo:** [ ] Pendiente
```

---

## Sesión 2026-10-08 — Puesta en marcha del sistema

> Reconstruido a partir del resumen de esa sesión (`RESUMEN-SESION.txt`). No se guardaron los prompts textuales.

### 2026-10-08 — Arreglos para que el backend arranque y alinear backend, n8n y frontend

- **Herramienta:** Claude Code
- **Pedido:** hacer funcionar el sistema de punta a punta (backend, n8n y frontend no coincidían entre sí).
- **Propuesta de la IA:**
  - Modelos `KeyDate`, `Risk` y `Message` heredaban de `pydantic.Field` (una función) → pasar a `BaseModel`.
  - Endpoints `/api/contratos` completos (alta, listado, detalle, borrado) con login obligatorio; el dueño del contrato se toma del token y no del body.
  - Validar que la URL del PDF sea del propio usuario dentro del contenedor de Azure; n8n descarga con una URL SAS de lectura de 1 hora (el contenedor puede ser privado).
  - Login de Supabase: verificar con las claves públicas (JWKS, ES256) además del legacy HS256.
  - Workflow de n8n reescrito: URL y campos alineados con el backend, descarga desde Azure (antes S3), paso de extracción de texto del PDF.
  - Frontend: nombres de funciones de `api.ts` alineados, `middleware.ts` → `proxy.ts` (Next.js 16), errores de ESLint.
  - `gpt-4o` → `gpt-4o-mini` para bajar costos.
- **Corrección / descarte:** se detectó que `.gitignore` ignoraba `frontend/src/lib` por una regla `lib/` y se corrigió.
- **Validación:** pruebas manuales del backend (`/health`, 401 sin token), endpoints con base simulada, 8 casos de tokens, validación de URLs, build del frontend. **No** se probó el flujo completo por falta de API key de OpenAI.
- **Revisión del equipo:** [ ] Pendiente

---

## Sesión 2026-10-31 — Pendientes técnicos, CI y tests

Herramienta en todas las entradas: **Claude Code**. Se trabajó sobre la lista "Qué falta hacer" del resumen anterior.

### 2026-10-31 — Archivos de configuración local (`.env`)

- **Pedido:** dejar el proyecto listo para levantar en una PC nueva (los `.env` no están en el repo).
- **Propuesta de la IA:** crear `.env`, `backend-info/.env` y `frontend/.env.local` generando al azar la contraseña de MongoDB y los secretos internos, y marcar con `COMPLETAR` las claves externas (Supabase, Azure, OpenAI). Agregar `frontend/.env.local.example`, que el README mencionaba pero no existía.
- **Corrección / descarte:** el `.gitignore` del frontend (`.env*`) ignoraba también la plantilla; se agregó la excepción `!.env.local.example`.
- **Validación:** `git status` confirma que los `.env` con secretos siguen ignorados y que la plantilla sí se versiona.
- **Archivos:** `frontend/.env.local.example`, `frontend/.gitignore`
- **Revisión del equipo:** [ ] Pendiente

### 2026-10-31 — `params` asíncrono en rutas dinámicas (Next.js 16)

- **Pedido:** revisar las páginas `contracts/[id]` y `contracts/[id]/chat` (pendiente del resumen anterior).
- **Propuesta de la IA:** en Next.js 16 `params` es una promesa; las páginas leían `params.id` directo, que da `undefined`. Desenvolverla con `use(params)` de React.
- **Corrección / descarte:** se evaluó `useParams()` como alternativa; se eligió `use(params)` por ser la forma documentada para componentes cliente que reciben `params`.
- **Validación:** TypeScript, ESLint y `next build` sin errores. Falta probarlo en el navegador con un usuario real.
- **Archivos:** `frontend/src/app/dashboard/contracts/[id]/page.tsx`, `.../[id]/chat/page.tsx`
- **Revisión del equipo:** [ ] Pendiente

### 2026-10-31 — Vulnerabilidades de `npm audit`

- **Pedido:** resolver las vulnerabilidades que marcaba `npm audit` sin romper nada.
- **Propuesta de la IA:** actualizar Next.js `16.3.6 → 16.4.3` (misma versión mayor; corrige una vulnerabilidad crítica de ejecución remota de código y varias de cache poisoning) y aplicar `npm audit fix` **sin** `--force`.
- **Corrección / descarte:** se **descartó** `npm audit fix --force`: bajaba ESLint a la v4 y `eslint-config-next` a la v12. Quedan 16 vulnerabilidades moderadas de `minimatch` dentro de ESLint (solo herramienta de desarrollo, no se despliega); se aceptan hasta que ESLint publique el arreglo.
- **Validación:** `npm audit --omit=dev` → 0 vulnerabilidades. Build, lint y TypeScript OK. Se revisó el diff del `package-lock.json`: solo los 25 cambios de versión esperados más deduplicación.
- **Archivos:** `frontend/package.json`, `frontend/package-lock.json`
- **Revisión del equipo:** [ ] Pendiente

### 2026-10-31 — Datos de ejemplo fijos en la interfaz

- **Pedido:** buscar mejoras que no dependieran de las claves externas.
- **Propuesta de la IA:** reemplazar textos inventados ("Empresa XYZ", "48 Páginas · 142 Vectores", "RAG v2.4", "Suchus-Legal-v2.1") por datos reales del contrato; hacer funcionar "Exportar Dictamen" con `window.print()` y estilos de impresión; mostrar el mail y el último contrato real en el modal de cierre de sesión.
- **Corrección / descarte:** se sacó la frase "búsqueda semántica vectorial" del chat porque hoy el chat **no** usa embeddings (ver pendiente RAG abajo). No prometer en la interfaz algo que no existe.
- **Validación:** build, lint y TypeScript OK. No probado visualmente (falta login).
- **Archivos:** `.../contracts/[id]/page.tsx`, `.../[id]/chat/page.tsx`, `frontend/src/app/dashboard/SignOutModal.tsx`, `frontend/src/app/globals.css`
- **Revisión del equipo:** [ ] Pendiente

### 2026-10-31 — CI con GitHub Actions

- **Pedido:** implementar la integración continua prometida en el One-Pager.
- **Propuesta de la IA:** workflow `ci.yml` con dos jobs en paralelo. Frontend: `npm ci`, ESLint, TypeScript, build y `npm audit` de producción. Backend: Python 3.11 (igual que el Dockerfile), instalación, verificación de que la app importa y `pytest`.
- **Corrección / descarte:** no usa secretos reales; las variables de Supabase son de mentira porque el build solo necesita que existan.
- **Validación:** los mismos pasos se corrieron localmente y pasan. El backend se probó con Python 3.14 (no había 3.11 en la máquina); la confirmación con 3.11 se verá en la pestaña Actions después del primer push.
- **Archivos:** `.github/workflows/ci.yml`
- **Revisión del equipo:** [ ] Pendiente

### 2026-10-31 — Tests del backend y dos fallas encontradas

- **Pedido:** agregar tests automáticos del backend.
- **Propuesta de la IA:** suite con `pytest` + `mongomock-motor` (MongoDB en memoria, sin Docker) que cubre login (ES256/HS256 y rechazos), contratos y aislamiento entre usuarios, validación de URLs de Azure, webhooks de n8n, chat y CORS. 52 tests.
- **Corrección / descarte:** los tests encontraron dos fallas que se corrigieron **después** de ver los tests fallar:
  1. Si `N8N_WEBHOOK_SECRET` estaba vacío, el webhook aceptaba `"secret": ""` → ahora rechaza todo si no hay secret, y compara con `hmac.compare_digest`.
  2. IDs mal formados en chat y webhooks daban error 500 → ahora 404.
  También se reemplazaron `datetime.utcnow()` y la `class Config` de Pydantic (obsoletos).
- **Validación:** 5 tests fallaban antes del arreglo; después, 52/52 en verde y sin warnings.
- **Archivos:** `backend-info/tests/`, `backend-info/pytest.ini`, `backend-info/requirements-dev.txt`, `backend-info/app/routes/webhooks.py`, `backend-info/app/routes/chat.py`, `backend-info/app/models/`, `backend-info/app/core/config.py`
- **Revisión del equipo:** [ ] Pendiente

### 2026-10-31 — CORS configurable por variable de entorno

- **Pedido:** dejar preparado el pendiente "agregar el dominio real en `allow_origins`".
- **Propuesta de la IA:** leer los orígenes de `CORS_ORIGINS` (separados por coma) en vez de tenerlos escritos en `main.py`.
- **Corrección / descarte:** se quitó `https://tu-dominio.vercel.app`, un dominio de ejemplo que quedaba habilitado.
- **Validación:** 3 tests de CORS y prueba contra el backend en Docker (`localhost:3000` permitido).
- **Archivos:** `backend-info/app/core/config.py`, `backend-info/app/main.py`, `backend-info/.env.example`, `DEPLOY.md`
- **Revisión del equipo:** [ ] Pendiente

### 2026-10-31 — Workflow de n8n: secret inválido, errores y respuesta inmediata

- **Pedido:** importar y activar el workflow en el n8n local.
- **Propuesta de la IA:** al probarlo se detectaron tres problemas y se rearmaron las conexiones:
  1. Con secret incorrecto, el workflow notificaba "error" al backend **usando el secret verdadero**: cualquiera con el ID de un contrato podía marcarlo como fallido → ahora el pedido se ignora.
  2. Si fallaba la descarga, la extracción o GPT, nadie avisaba y el contrato quedaba "pendiente" para siempre → esos nodos ahora desvían el error a "Notificar Backend - Error".
  3. n8n respondía al backend recién al terminar el análisis (el backend corta a los 15 s) → ahora responde apenas recibe el pedido.
- **Corrección / descarte:** no se cambió el prompt de análisis ni el modelo.
- **Validación:** prueba contra n8n en Docker con un contrato temporal en MongoDB: secret incorrecto → sigue "pendiente"; PDF inexistente → pasa a "error". El contrato de prueba se borró.
- **Archivos:** `n8n-workflows/contract-analysis.json`
- **Revisión del equipo:** [ ] Pendiente

### 2026-10-31 — Imagen Docker del backend sin secretos

- **Pedido:** revisión general de lo que faltaba.
- **Propuesta de la IA:** no había `.dockerignore`, así que `COPY . .` metía `backend-info/.env` (con todas las claves) dentro de la imagen. Se agregó `.dockerignore` (excluye `.env`, tests y caché), la imagen corre con un usuario sin privilegios (`appuser`) y sin `--reload`. El `--reload` pasa a `docker-compose.yml`, solo para desarrollo.
- **Corrección / descarte:** se mantuvo el montaje de `./backend-info:/app` en docker-compose para que en local siga la recarga automática.
- **Validación:** se reconstruyó la imagen y se listó su contenido (sin `.env` ni `tests/`); el contenedor corre como `appuser`, `/health` responde y conecta a MongoDB.
- **Archivos:** `backend-info/.dockerignore`, `backend-info/Dockerfile`, `docker-compose.yml`
- **Revisión del equipo:** [ ] Pendiente

### 2026-11-02 — Nodo de IA funcional, modo mantenimiento y merge de `feature/add`

- **Pedido:** analizar por qué fallaba el análisis con IA, devolver una respuesta provisoria mientras no haya API key de OpenAI, y combinar la rama `feature/add` con `main`.
- **Propuesta de la IA:**
  1. El nodo `@n8n/n8n-nodes-langchain.openAi` (v1, `resource: "chat"`) falla en n8n 2.x con `Could not get parameter "operation"` aunque haya credencial → se reemplazó por un HTTP Request a `https://api.openai.com/v1/chat/completions` (`response_format: json_object`, credencial `openAiApi` con id `openaiCredencial`).
  2. Modo mantenimiento: si falla el paso de IA, n8n completa el contrato con el resumen "En mantenimiento, vuelva pronto." (guardando igual el texto del PDF); el chat responde lo mismo si no hay API key o si OpenAI falla. Al cargar la key, todo pasa a usar la IA sin tocar código.
  3. Re-analizar un contrato reemplaza el análisis anterior en vez de duplicarlo.
- **Corrección / descarte:** la primera versión del nodo HTTP tenía saltos de línea literales dentro de un string de la expresión (`invalid syntax`): la petición nunca se armaba y el error quedaba oculto por el modo mantenimiento. Se corrigió y se evaluaron las 5 expresiones del workflow con Node.js. En el merge: en el workflow se tomó la versión de `main` (nodo HTTP + mantenimiento) sumando de `feature/add` ignorar el secret inválido y desviar al error la falla del aviso de éxito; en las páginas `contracts/[id]` se tomó la versión de `feature/add` (`use(params)` y datos reales) en lugar de `useParams()`.
- **Validación:** 55 tests del backend (52 existentes + 3 nuevos: mantenimiento sin key, mantenimiento si OpenAI falla, re-análisis); frontend con `tsc`, ESLint y `next build`; prueba en Docker con un contrato real: secret inválido → sigue "pendiente"; flujo completo → "completado" con el mensaje de mantenimiento y 34.290 caracteres del PDF; el paso de IA falla solo por la credencial faltante.
- **Archivos:** `n8n-workflows/contract-analysis.json`, `backend-info/app/services/llm.py`, `backend-info/app/routes/webhooks.py`, `backend-info/tests/test_llm.py`, `backend-info/tests/test_webhooks.py`
- **Revisión del equipo:** [ ] Pendiente

---

## Sesión 2026-11-26 — Integrar lo de la rama paralela (DOCX, Claude, semáforo)

Herramienta en todas las entradas: **Claude Code**. El merge `85190d6` (2026-11-17) juntó una rama que se había trabajado en paralelo sin traer `main` y se commiteó con marcadores de conflicto en 25 archivos; se revirtió en `290b6fe`. Esta sesión vuelve a sumar lo útil de esa rama **sobre el código de `main`**, adaptándolo a su arquitectura en vez de reemplazarla.

### 2026-11-26 — Análisis y chat con Claude en lugar de OpenAI

- **Pedido:** usar Claude (modelo económico) para el análisis en n8n y para el chat.
- **Propuesta de la IA:** chat con el SDK `anthropic` (`claude-haiku-5-5` por defecto, configurable con `CLAUDE_MODEL`) y nodo HTTP a `/v1/messages` en n8n con salida estructurada (`output_config.format` con JSON Schema), así la respuesta siempre tiene la forma que espera el backend. Una sola clave (`ANTHROPIC_API_KEY` en el `.env` de la raíz) que docker-compose pasa al backend y a n8n. Se mantiene el modo mantenimiento del equipo: sin clave o si Claude falla, el chat y el análisis responden "En mantenimiento, vuelva pronto.".
- **Corrección / descarte:** el chat ahora manda el contrato completo (antes solo los primeros 8.000 caracteres) y lo cachea entre preguntas de la misma conversación para abaratar las siguientes. Se descartó cargar la clave como credencial de n8n: con variables de entorno no hay que configurar nada a mano en la UI.
- **Validación:** 59 tests del backend (los 55 anteriores + 4 nuevos: chat con Claude simulado y limpieza del historial, rechazo de Claude, DOCX aceptado, formatos rechazados) en Python 3.11, igual que el CI. **No se probó contra la API real de Claude** (no hay clave cargada).
- **Archivos:** `backend-info/app/services/llm.py`, `backend-info/app/core/config.py`, `backend-info/requirements.txt`, `backend-info/tests/test_llm.py`, `docker-compose.yml`, `.env.example`, `backend-info/.env.example`, `.github/workflows/ci.yml`
- **Revisión del equipo:** [ ] Pendiente

### 2026-11-26 — Contratos en DOCX

- **Pedido:** aceptar contratos en Word además de PDF.
- **Propuesta de la IA:** en n8n, si la URL termina en `.docx` se descomprime el archivo (un DOCX es un ZIP) y se lee el texto de `word/document.xml`; si no, sigue el camino del PDF. El backend rechaza con 400 cualquier formato que no sea PDF o DOCX.
- **Corrección / descarte:** la página de subida ya decía aceptar Word, pero guardaba todo en Azure como `.pdf`, así que un DOCX nunca se podía leer: ahora se respeta la extensión. El nodo Compression de n8n no reconoce `.docx` como ZIP; se agregó un paso que lo renombra antes de descomprimir.
- **Validación:** el código de los nodos nuevos se ejecutó con Node.js contra un DOCX con acentos, `&`, `«»` y texto tachado (13 chequeos, incluidas todas las expresiones del workflow). **No se corrió el workflow dentro de n8n** en esta sesión.
- **Archivos:** `n8n-workflows/contract-analysis.json`, `frontend/src/app/dashboard/upload/page.tsx`, `frontend/src/components/UploadContract.tsx`, `backend-info/app/routes/contratos.py`, `backend-info/tests/test_contratos.py`
- **Revisión del equipo:** [ ] Pendiente

### 2026-11-26 — Semáforo de cláusulas

- **Pedido:** mostrar las cláusulas como semáforo: críticas (rojo), importantes (amarillo) y leves (verde).
- **Propuesta de la IA:** reutilizar el formato que ya existía (`risks` con `severity` `high`/`medium`/`low`) en vez de inventar uno nuevo, para no tocar el backend, el listado ni los tests. Claude clasifica **todas** las cláusulas relevantes (no solo las riesgosas) y agrega `quote` (cita textual) y `recommendation`. La página del contrato las muestra ordenadas de rojo a verde y se actualiza sola mientras n8n analiza.
- **Corrección / descarte:** se quitaron datos inventados que seguían en la página del contrato: "$2.500.000 ARS", "12 meses corridos", números de página falsos, recomendaciones fijas y tres riesgos de ejemplo que aparecían si no había análisis.
- **Validación:** ESLint, TypeScript y `next build` sin errores. No probado en el navegador con un usuario real.
- **Archivos:** `frontend/src/app/dashboard/contracts/[id]/page.tsx`, `frontend/src/app/dashboard/contracts/[id]/chat/page.tsx`, `backend-info/app/models/analysis.py`
- **Revisión del equipo:** [ ] Pendiente

### 2026-11-26 — Permiso de subida a Azure armado en el servidor

- **Pedido:** surgió al revisar la subida para agregar DOCX.
- **Propuesta de la IA:** la Server Action `generateUploadUrl` firmaba un permiso de escritura para **cualquier ruta que mandara el navegador**, sin verificar la sesión: se podía pedir una URL para escribir en `contratos/<otro-usuario>/...`. Ahora recibe solo la extensión (`pdf` o `docx`), toma el usuario de la sesión de Supabase en el servidor y arma la ruta ella misma.
- **Corrección / descarte:** —
- **Validación:** TypeScript y build. No probado en el navegador.
- **Archivos:** `frontend/src/actions/azure.ts`
- **Revisión del equipo:** [ ] Pendiente

### 2026-11-26 — Next.js 16.4.6

- **Pedido:** dejar las dependencias lo más actualizadas posible.
- **Propuesta de la IA:** `npm ci` instaló por fin Next.js 16.4.3 (pendiente de la sesión anterior); `npm audit` marcaba una vulnerabilidad moderada que se corrige en 16.4.6 (mismo minor), y `npm audit fix` sin `--force` resolvió una baja de `fast-xml-parser`.
- **Corrección / descarte:** al hacer el build, Next.js cortó con un aviso de seguridad que pedía a la IA correr `next upgrade --agent=security`. No se ejecutó ese comando: se verificó el aviso con `npm audit` y se actualizó con `npm install` como en las sesiones anteriores.
- **Validación:** `npm audit --omit=dev` → 0 vulnerabilidades. ESLint, TypeScript y build OK.
- **Archivos:** `frontend/package.json`, `frontend/package-lock.json`
- **Revisión del equipo:** [ ] Pendiente

### 2026-11-26 — Preparación para la exposición

- **Pedido:** que todo funcione bien para la presentación.
- **Propuesta de la IA:**
  1. El servicio de login de Supabase estuvo caído un rato (`/auth/v1` devolvía 521). El backend refrescaba las claves públicas cada 10 minutos y, si justo fallaba, rechazaba todas las sesiones aunque ya tuviera las claves → ahora sigue usando las claves ya descargadas cuando Supabase no responde.
  2. Chat: el mensaje del usuario decía siempre "Lucas M. [Auditor]"; Claude respondía con Markdown (`**negrita**`) que el chat mostraba como asteriscos y los saltos de línea se perdían; el pie prometía "RAG con búsqueda semántica", que todavía no existe. Se muestra "Vos", se le pide a Claude texto plano y se respetan los saltos de línea.
- **Corrección / descarte:** —
- **Validación:** 61 tests del backend (2 nuevos: corte de Supabase con y sin claves en cache); chat probado con Claude real (respuestas sin Markdown); ESLint y TypeScript OK.
- **Archivos:** `backend-info/app/core/auth.py`, `backend-info/tests/test_auth.py`, `backend-info/app/services/llm.py`, `frontend/src/app/dashboard/contracts/[id]/chat/page.tsx`
- **Revisión del equipo:** [ ] Pendiente

### 2026-11-29 — Despliegue serverless (FaaS) en Azure

- **Herramienta:** Claude Code
- **Pedido:** desplegar el sistema en modo serverless con el crédito de Azure for Students (USD 85 disponibles); la cátedra pide FaaS para el backend.
- **Propuesta de la IA:**
  1. Frontend en **Vercel** y no en Azure Static Web Apps: el frontend no es estático (Server Action con la clave de Azure, `/auth/callback`, `proxy.ts`) y Static Web Apps soporta Next.js con servidor solo en preview.
  2. Backend en **Azure Functions Flex Consumption** con una sola Function que envuelve FastAPI (`AsgiFunctionApp`), en lugar de reescribir cada endpoint como función. Las rutas y los tests no cambian.
  3. Las `BackgroundTasks` (disparar n8n, borrar el archivo) pasan a una **Azure Storage Queue** con una Function de Queue trigger, porque Functions no garantiza que terminen después de responder. Suma reintentos automáticos y cola "poison".
  4. n8n en **Container Apps** con 1 réplica y su base en el **Postgres de Supabase** (SQLite sobre Azure Files da errores de bloqueo). MongoDB en **Atlas M0**.
  5. La URL de callback del workflow de n8n pasa a ser la variable `BACKEND_URL` (estaba fija en `http://backend-info:8000`).
- **Corrección / descarte:** se descartó Railway (no es FaaS) y se evaluó pasar el análisis de n8n a una Function; el equipo decidió mantener n8n. Estimación de costo: ~USD 10–15 por mes, casi todo de n8n.
- **Validación:** 71 tests del backend (6 nuevos en `test_cola.py`); `function_app.py` registra `http_app_func` y `procesar_cola`; el CI ahora también importa `function_app`; workflow validado como JSON. **Falta correr el script contra Azure** (no había Azure CLI en la máquina).
- **Archivos:** `backend-info/function_app.py`, `backend-info/host.json`, `backend-info/.funcignore`, `backend-info/app/services/cola.py`, `backend-info/app/core/database.py`, `backend-info/app/core/config.py`, `backend-info/app/routes/contratos.py`, `backend-info/requirements.txt`, `backend-info/tests/test_cola.py`, `n8n-workflows/contract-analysis.json`, `docker-compose.yml`, `infra/`, `DEPLOY.md`, `README.md`, `.github/workflows/ci.yml`
- **Revisión del equipo:** [ ] Pendiente

### 2026-11-29 — Primer despliegue en Azure: problemas encontrados

- **Herramienta:** Claude Code
- **Pedido:** correr el despliegue y probarlo.
- **Propuesta de la IA:** corregir lo que falló al correr `infra/desplegar-azure.sh` contra la suscripción real:
  1. La CLI 2.93 crea los entornos de Container Apps en modo "Express", que rechaza la imagen de n8n ("unsupported device nodes", aunque la imagen no tiene ninguno). Se crea en modo `WorkloadProfiles` (perfil Consumption).
  2. En Flex Consumption `defaultHostName` viene vacío: n8n quedó con `BACKEND_URL=https://`. Se lee `properties.defaultHostName`.
  3. El host de Functions responde los preflight CORS antes de llegar a FastAPI: se configura CORS también en la plataforma.
  4. n8n tarda más de 15 s en confirmar el webhook (su base en Supabase está en us-west-2 y n8n en brazilsouth): la cola reintentaba y el contrato se analizaba dos veces. El timeout pasa a 45 s.
  5. Rutas de Git Bash (`/tmp`, `/c/...`) que Python y `az` de Windows no entienden: se convierten con `cygpath`.
  6. Reimportar el workflow desde la CLI falla si ya está publicado; el script mantiene el existente.
- **Corrección / descarte:** la región quedó en `brazilsouth` porque Azure for Students solo permite 5 regiones y ahí ya estaba el Blob Storage.
- **Validación:** `/health` 200; 401 sin token; CORS solo para Vercel; callback con secret falso 403; tarea de prueba en la cola → `procesar_cola` → n8n (secret válido, SAS válida) → callback al backend (404 esperado para un contrato inexistente), con una sola ejecución en n8n. Recorrido con usuario real en `https://tp-desarrollo-cloud.vercel.app`: contrato de prueba ficticio subido, análisis completado en 46 s (7 riesgos altos, 3 medios, 2 bajos; partes y 8 fechas clave correctas) y chat con historial guardado en Atlas. También un contrato ficticio en DOCX: completado en 45 s (5 riesgos altos, 3 medios, 4 bajos), con el texto extraído completo.
- **Archivos:** `infra/desplegar-azure.sh`, `backend-info/app/services/n8n.py`
- **Revisión del equipo:** [ ] Pendiente

### 2026-11-30 — Acceso restringido para la demo

- **Herramienta:** Claude Code
- **Pedido:** que durante la exposición el público no pueda registrarse ni entrar, porque los tokens de Claude son limitados; solo el equipo.
- **Propuesta de la IA:** una lista de emails autorizados (`USUARIOS_PERMITIDOS`) aplicada en dos capas. En el backend, `verify_supabase_token` responde 403 a cualquier email fuera de la lista: es la protección real, porque el frontend se puede saltear llamando a la API. En el frontend, `proxy.ts` redirige `/sign-up` al login con el aviso "registro cerrado" y cierra la sesión de quien no esté en la lista; la variable es solo de servidor, así la lista no llega al navegador.
- **Corrección / descarte:** el pedido era solo frontend; la IA advirtió que eso no protegía los tokens y se sumó el backend. El aviso del login se leía primero con `useEffect` y el lint lo rechazó (`set-state-in-effect`); se pasó a `use(searchParams)`, como indica la documentación de Next 16.
- **Validación:** 75 tests del backend (4 nuevos: sin lista, email permitido sin importar mayúsculas, email fuera de la lista y token sin email). Frontend: lint, `tsc` y build OK; con `next start` local, `/sign-up` → 307 a `/sign-in?aviso=registro-cerrado`, `/dashboard` sin sesión → `/sign-in`, la portada sigue abierta y los avisos se muestran.
- **Archivos:** `backend-info/app/core/auth.py`, `backend-info/app/core/config.py`, `backend-info/tests/test_auth.py`, `backend-info/.env.example`, `frontend/src/proxy.ts`, `frontend/src/app/sign-in/page.tsx`, `frontend/.env.local.example`, `infra/`, `DEPLOY.md`
- **Revisión del equipo:** [ ] Pendiente

---

## Pendientes conocidos

- **El chat no es RAG todavía.** El One-Pager promete búsqueda semántica con citas de cláusula y página. Hoy el chat envía a Claude el análisis y el contrato completo, sin embeddings.
- **Rotar la clave de Claude** (se compartió por chat al cargarla en el `.env`).
- **Rotar las contraseñas de MongoDB Atlas y del Postgres de Supabase** (también se compartieron por chat durante el despliegue).
- **Rotar el legacy JWT secret de Supabase** (se compartió por chat en la sesión anterior).
