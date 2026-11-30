# Despliegue serverless en Azure

La cátedra pide FaaS, así que el backend corre en **Azure Functions**. El resto de las piezas también es serverless o administrado:

| Pieza | Dónde corre | Costo estimado |
|---|---|---|
| Frontend (Next.js 16) | **Vercel** (plan Hobby) | Gratis |
| Backend (FastAPI) | **Azure Functions, plan Flex Consumption** (Python 3.11) | Gratis dentro de la cuota mensual |
| Tareas en segundo plano | **Azure Storage Queue** + Function con Queue trigger | Centavos |
| Análisis con IA (n8n) | **Azure Container Apps**, 1 réplica de 0,5 vCPU / 1 GiB | ~USD 10–15 por mes (peor caso ~35) |
| Base de datos de la app | **MongoDB Atlas** (cluster M0) | Gratis |
| Base de datos de n8n | **Postgres de Supabase** (esquema `n8n`) | Gratis |
| Archivos | **Azure Blob Storage** (el que ya usamos) | Centavos |
| Login | **Supabase Auth** | Gratis |
| IA | **API de Claude** | Se cobra aparte en la cuenta de Anthropic, no sale del crédito de Azure |

```
Navegador ──> Vercel (Next.js) ──PUT SAS──> Blob Storage
                    │
                    ▼  JWT de Supabase
        Azure Functions: http_app (toda la API de FastAPI)
           │   │   └── encola ──> Storage Queue ──> Function procesar_cola ──webhook──> n8n (Container Apps)
           │   ▼                                                                         │
           │  MongoDB Atlas  <──────────── resultado del análisis ───────────────────────┘
           ▼
         Claude (chat)
```

## Cómo se adaptó el backend a FaaS

- **Una sola Function para toda la API.** [`backend-info/function_app.py`](backend-info/function_app.py) envuelve la app de FastAPI con `AsgiFunctionApp`. Las rutas no cambian porque [`host.json`](backend-info/host.json) deja el prefijo de rutas vacío (por defecto Functions agrega `/api`).
- **Tareas en segundo plano por cola.** En Functions no hay garantía de que una `BackgroundTask` termine después de responder. Por eso, cuando existe la variable `COLA_TAREAS`, la API encola en Azure Storage Queue el disparo del análisis y el borrado del archivo, y la Function `procesar_cola` los ejecuta ([`app/services/cola.py`](backend-info/app/services/cola.py)). Si n8n no responde, Functions reintenta la tarea hasta 5 veces y después la deja en la cola `tareas-contratos-poison`.
- **Conexión a MongoDB al primer request.** En Functions no hay un arranque garantizado, así que `connect_db()` es idempotente y se llama antes de cada request; solo conecta la primera vez.
- **Local no cambia nada:** `docker compose` sigue usando uvicorn y BackgroundTasks.

## Antes de empezar

1. **Azure CLI**: `winget install Microsoft.AzureCLI`. Cerrá y abrí la terminal, y después `az login` con la cuenta de Azure for Students.
2. **Docker Desktop** abierto: el script lo usa para preparar la base de n8n.
3. **Git Bash** para correr el script (viene con Git para Windows).

## Paso 1. Vercel (frontend)

1. En [vercel.com](https://vercel.com) → *Add New → Project* → importá el repositorio de GitHub.
2. **Root Directory:** `frontend`. Framework: Next.js (lo detecta solo).
3. *Environment Variables* (las mismas que `frontend/.env.local`):
   - `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_ANON_KEY`
   - `AZURE_STORAGE_ACCOUNT_NAME`, `AZURE_STORAGE_ACCOUNT_KEY`, `AZURE_STORAGE_CONTAINER_NAME`
   - `NEXT_PUBLIC_API_URL`: por ahora `http://localhost:8000`. Se cambia en el paso 5, cuando exista el backend.

   Las variables `NEXT_PUBLIC_*` van con tipo **Config**: Vercel no deja guardarlas como *Secret* (van al navegador igual) y una variable *Secret* no se puede pasar a *Config* después, hay que borrarla y crearla de nuevo. Las `AZURE_STORAGE_*` sí van como **Secret**. Cargá cada valor en una sola línea, sin espacios ni saltos al final: un valor mal pegado en `NEXT_PUBLIC_SUPABASE_URL` hace que **todas** las páginas den 500 (`Invalid supabaseUrl`).
4. Deploy. Anotá la URL del proyecto (por ejemplo `https://suchus.vercel.app`).

## Paso 2. MongoDB Atlas

1. En [mongodb.com/atlas](https://www.mongodb.com/atlas) creá un cluster **M0 (Free)**, en una región cercana a la de Azure (por ejemplo AWS us-east-1 si usás `eastus2`).
2. *Database Access*: creá un usuario con contraseña (solo letras y números, porque va dentro de la URL).
3. *Network Access*: agregá `0.0.0.0/0`. Las IPs de salida de Functions cambian, así que no se puede restringir por IP en este plan.
4. *Connect → Drivers*: copiá la cadena `mongodb+srv://…`.

## Paso 3. Datos del Postgres de Supabase (para n8n)

En Supabase → botón **Connect** → pestaña **Session pooler** (no uses la conexión directa: en el plan gratis es solo IPv6 y Azure sale por IPv4). Anotá host, puerto, usuario (`postgres.<project-ref>`) y la contraseña de la base. n8n guarda sus tablas en un esquema propio (`n8n`), separado de las tablas de Supabase.

## Paso 4. Correr el script

```bash
cp infra/azure.env.example infra/azure.env    # completar FRONTEND_URL, ATLAS_MONGODB_URL y N8N_DB_*
bash infra/desplegar-azure.sh
```

El resto de los valores (Supabase, Storage, clave de Claude, secret de n8n) los toma de `backend-info/.env` y del `.env` de la raíz. El script [`infra/desplegar-azure.sh`](infra/desplegar-azure.sh):

1. Crea el grupo `rg-suchus` y un Log Analytics con tope de 0,1 GB por día.
2. Crea la cola `tareas-contratos` y agrega la regla CORS del dominio de Vercel en la Storage Account de los contratos.
3. Crea la Function App (Flex Consumption) y su Storage Account.
4. Crea el esquema `n8n` en Supabase e importa y publica el workflow desde un contenedor local de n8n.
5. Crea el entorno de Container Apps y la app `n8n`, con los secretos guardados como *secrets* de Container Apps.
6. Carga las variables de la Function App, sube el backend (build remoto) y prueba `/health` y n8n.

Se puede volver a correr cuando cambie el código o el workflow: actualiza lo que ya existe. La primera vez genera `SUFIJO` y `N8N_ENCRYPTION_KEY` y los guarda en `infra/azure.env`. **No los borres**: sin la misma clave de cifrado, n8n no puede leer su base.

Si aparece `RequestDisallowedByAzure`, la región no está permitida para Azure for Students: cambiá `UBICACION` y volvé a correrlo. Para ver las regiones permitidas: `az policy assignment list --query "[].parameters.listOfAllowedLocations.value"`. En nuestra suscripción eran `brazilsouth`, `eastus2`, `northcentralus`, `southcentralus` y `southafricanorth`; usamos `brazilsouth`, donde ya estaba el Blob Storage.

Si el workflow de n8n no responde (`/webhook/analizar-contrato` da 404) después de crear la cuenta de administrador, publicalo desde la interfaz de n8n (botón *Publish*) o reiniciá la revisión: `az containerapp revision restart -g rg-suchus -n n8n --revision <nombre>`.

## Paso 5. Lo que queda a mano

Al terminar, el script muestra las URLs. Entonces:

1. **Entrá enseguida a la URL de n8n y creá la cuenta de administrador.** La primera persona que entra la crea.
2. **Vercel:** cambiá `NEXT_PUBLIC_API_URL` por la URL del backend (`https://suchus-api-xxxxxx.azurewebsites.net`) y hacé *Redeploy* sin build cache. Las `NEXT_PUBLIC_*` se graban al compilar: cada vez que cambies una, hace falta un redeploy.
3. **Supabase** → *Authentication → URL Configuration*: *Site URL* = la URL de Vercel; agregá `https://<tu-app>.vercel.app/auth/callback` en *Redirect URLs*.
4. **Presupuesto:** Portal de Azure → *Cost Management → Budgets* → presupuesto mensual de USD 20 con alerta por email al 80 %.

## Paso 6. Probar

- `https://<backend>/health` responde `{"status":"ok"}` y `https://<backend>/docs` muestra Swagger.
- Recorrido completo desde Vercel: registrarse, subir un contrato, esperar a que pase a **Completado** y chatear.
- Si un contrato queda en *Pendiente*:
  - Portal → Function App → *Log stream*: tiene que aparecer la ejecución de `procesar_cola`.
  - Storage Account → *Queues*: si hay mensajes en `tareas-contratos-poison`, n8n no aceptó el análisis.
  - `az containerapp logs show -g rg-suchus -n n8n --follow` y la pestaña *Executions* de n8n.

## Acceso restringido (modo demo)

Para que nadie más se registre ni use los tokens de Claude (por ejemplo, durante una exposición), cargá la lista de emails autorizados, separados por coma, en **dos lugares**:

1. **Backend:** `az functionapp config appsettings set -g rg-suchus -n <function-app> --settings "USUARIOS_PERMITIDOS=vos@mail.com,otro@mail.com"`. Rechaza con 403 a cualquier otro usuario; es lo que protege los tokens, porque el frontend se puede saltear.
2. **Vercel:** variable `USUARIOS_PERMITIDOS` (tipo *Secret*, sin `NEXT_PUBLIC_`) con la misma lista, y *Redeploy*. El registro (`/sign-up`) redirige al login con el aviso "registro cerrado", y si entra alguien que no está en la lista se le cierra la sesión.

Para quitar la restricción, vaciá la variable en los dos lugares y hacé *Redeploy* en Vercel. Opcional: en Supabase → *Authentication → Sign In / Providers* se puede desactivar *Allow new users to sign up* para que ni siquiera se creen cuentas.

## Apagar para no gastar crédito

Lo único que cuesta mientras nadie lo usa es n8n. Para apagarlo y volver a prenderlo:

```bash
az containerapp update -g rg-suchus -n n8n --min-replicas 0   # apagado cuando no hay tráfico
az containerapp update -g rg-suchus -n n8n --min-replicas 1   # siempre encendido (para la demo)
```

Con `--min-replicas 0`, el primer análisis después de un rato quieto puede tardar en arrancar y la cola lo reintenta solo. Para borrar todo al terminar la cursada: `az group delete -n rg-suchus`. Si la Storage Account de los contratos está en otro grupo, no se borra.

## Desarrollo local

Sigue igual que siempre (ver [README.md](README.md)): `docker compose up -d --build` levanta MongoDB, FastAPI y n8n, y el frontend corre con `npm run dev`.
