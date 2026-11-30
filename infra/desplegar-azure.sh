#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
# Despliegue serverless de Suchus Contract AI en Azure.
#
#   - Backend FastAPI  -> Azure Functions (Flex Consumption), HTTP trigger + Queue trigger
#   - Cola de tareas   -> Azure Storage Queue en la Storage Account de los contratos
#   - n8n              -> Azure Container Apps (1 réplica), base de datos en Postgres de Supabase
#
# Requisitos: Azure CLI con sesión iniciada (az login), Docker corriendo y Python.
# Configuración: infra/azure.env (ver infra/azure.env.example) + backend-info/.env + .env.
# Se puede correr varias veces: lo que ya existe se actualiza.
#
# Uso (desde la raíz del repo, en Git Bash):  bash infra/desplegar-azure.sh
# ─────────────────────────────────────────────────────────────────────────────
set -euo pipefail
export MSYS_NO_PATHCONV=1   # Git Bash en Windows: no convertir rutas como /workflows

RAIZ="$(cd "$(dirname "$0")/.." && pwd)"
CONFIG="$RAIZ/infra/azure.env"
N8N_IMAGEN="docker.io/n8nio/n8n:2.42.5"
COLA_TAREAS="tareas-contratos"   # mismo nombre que en backend-info/function_app.py

paso() { printf '\n\033[1;36m▶ %s\033[0m\n' "$*"; }
error() { printf '\033[1;31m✗ %s\033[0m\n' "$*" >&2; exit 1; }

# Lee KEY=VALUE sin ejecutar nada (los .env pueden tener caracteres especiales)
cargar_env() {
  [ -f "$1" ] || return 0
  local linea clave valor
  while IFS= read -r linea || [ -n "$linea" ]; do
    linea="${linea%$'\r'}"
    [[ "$linea" =~ ^[[:space:]]*(#|$) ]] && continue
    [[ "$linea" =~ ^([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]] || continue
    clave="${BASH_REMATCH[1]}"; valor="${BASH_REMATCH[2]}"
    valor="${valor%\"}"; valor="${valor#\"}"
    export "$clave=$valor"
  done < "$1"
}

guardar_en_config() {  # agrega un valor generado a infra/azure.env para reusarlo
  printf '\n%s=%s\n' "$1" "$2" >> "$CONFIG"
  export "$1=$2"
}

requerir() {
  local falta=0 v
  for v in "$@"; do
    if [ -z "${!v:-}" ]; then echo "  - $v"; falta=1; fi
  done
  [ "$falta" = 0 ] || error "Faltan valores (completalos en infra/azure.env, backend-info/.env o .env)"
}

# ─── 0. Configuración y requisitos ───────────────────────────────────────────
[ -f "$CONFIG" ] || error "No existe infra/azure.env. Copiá infra/azure.env.example y completalo."
cargar_env "$RAIZ/backend-info/.env"
cargar_env "$RAIZ/.env"
cargar_env "$CONFIG"

requerir UBICACION GRUPO FRONTEND_URL ATLAS_MONGODB_URL \
  N8N_DB_HOST N8N_DB_PORT N8N_DB_NAME N8N_DB_USER N8N_DB_PASSWORD \
  SUPABASE_URL AZURE_STORAGE_ACCOUNT_NAME AZURE_STORAGE_ACCOUNT_KEY AZURE_STORAGE_CONTAINER_NAME \
  N8N_WEBHOOK_SECRET ANTHROPIC_API_KEY
CLAUDE_MODEL="${CLAUDE_MODEL:-claude-haiku-5-5}"
FRONTEND_URL="${FRONTEND_URL%/}"

command -v az >/dev/null || error "Falta Azure CLI: winget install Microsoft.AzureCLI"
docker info >/dev/null 2>&1 || error "Docker no está corriendo (se usa para preparar la base de n8n)"
az account show >/dev/null 2>&1 || error "No hay sesión de Azure: corré 'az login'"
PYTHON="$(command -v python3 || command -v python)" || error "Falta Python"

# Sufijo único (los nombres de Function App y Storage Account son globales)
if [ -z "${SUFIJO:-}" ]; then
  guardar_en_config SUFIJO "$(LC_ALL=C tr -dc 'a-z0-9' </dev/urandom | head -c 6)"
fi
if [ -z "${N8N_ENCRYPTION_KEY:-}" ]; then
  guardar_en_config N8N_ENCRYPTION_KEY "$(LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 40)"
fi

FUNC_APP="suchus-api-$SUFIJO"
FUNC_STORAGE="stsuchus$SUFIJO"
LOGS="log-suchus"
ENTORNO_ACA="cae-suchus"
N8N_APP="n8n"

echo "Suscripción: $(az account show --query name -o tsv)"
echo "Grupo: $GRUPO ($UBICACION) · Function App: $FUNC_APP"

paso "Registrando proveedores y la extensión de Container Apps"
az extension add --name containerapp --upgrade --only-show-errors -y >/dev/null
for p in Microsoft.App Microsoft.OperationalInsights Microsoft.Web Microsoft.Storage; do
  az provider register --namespace "$p" --wait >/dev/null
done

# ─── 1. Grupo y logs ─────────────────────────────────────────────────────────
paso "Grupo de recursos"
az group create -n "$GRUPO" -l "$UBICACION" -o none

paso "Log Analytics (con tope diario de 0,1 GB para no gastar de más)"
if ! az monitor log-analytics workspace show -g "$GRUPO" -n "$LOGS" -o none 2>/dev/null; then
  az monitor log-analytics workspace create -g "$GRUPO" -n "$LOGS" -l "$UBICACION" -o none
fi
az monitor log-analytics workspace update -g "$GRUPO" -n "$LOGS" --quota 0.1 -o none
LOGS_ID="$(az monitor log-analytics workspace show -g "$GRUPO" -n "$LOGS" --query customerId -o tsv)"
LOGS_KEY="$(az monitor log-analytics workspace get-shared-keys -g "$GRUPO" -n "$LOGS" --query primarySharedKey -o tsv)"

# ─── 2. Cola y CORS en la Storage Account de los contratos ──────────────────
paso "Cola '$COLA_TAREAS' en la cuenta $AZURE_STORAGE_ACCOUNT_NAME"
STG=(--account-name "$AZURE_STORAGE_ACCOUNT_NAME" --account-key "$AZURE_STORAGE_ACCOUNT_KEY")
az storage queue create --name "$COLA_TAREAS" "${STG[@]}" -o none
COLA_CONEXION="DefaultEndpointsProtocol=https;AccountName=$AZURE_STORAGE_ACCOUNT_NAME;AccountKey=$AZURE_STORAGE_ACCOUNT_KEY;EndpointSuffix=core.windows.net"

paso "CORS del Blob Storage para $FRONTEND_URL"
if az storage cors list --services b "${STG[@]}" -o tsv | grep -qF "$FRONTEND_URL"; then
  echo "Ya estaba configurado."
else
  az storage cors add --services b --methods PUT OPTIONS --origins "$FRONTEND_URL" \
    --allowed-headers "x-ms-blob-type,content-type" --exposed-headers "*" --max-age 3600 "${STG[@]}" -o none
fi

# ─── 3. Function App (Flex Consumption) ─────────────────────────────────────
paso "Function App $FUNC_APP (Flex Consumption, Python 3.11)"
if ! az storage account show -g "$GRUPO" -n "$FUNC_STORAGE" -o none 2>/dev/null; then
  az storage account create -g "$GRUPO" -n "$FUNC_STORAGE" -l "$UBICACION" \
    --sku Standard_LRS --allow-blob-public-access false -o none
fi
if ! az functionapp show -g "$GRUPO" -n "$FUNC_APP" -o none 2>/dev/null; then
  az functionapp create -g "$GRUPO" -n "$FUNC_APP" --storage-account "$FUNC_STORAGE" \
    --flexconsumption-location "$UBICACION" --runtime python --runtime-version 3.11 \
    --instance-memory 2048 -o none
fi
# En Flex Consumption el host está en properties.defaultHostName (defaultHostName viene vacío)
FUNC_HOST="$(az functionapp show -g "$GRUPO" -n "$FUNC_APP" --query "properties.defaultHostName || defaultHostName" -o tsv)"
[ -n "$FUNC_HOST" ] || error "No se pudo obtener la URL de la Function App"
BACKEND_URL="https://$FUNC_HOST"

# ─── 4. Base de datos de n8n en Supabase ────────────────────────────────────
PG_ENV=(-e "PGHOST=$N8N_DB_HOST" -e "PGPORT=$N8N_DB_PORT" -e "PGDATABASE=$N8N_DB_NAME"
        -e "PGUSER=$N8N_DB_USER" -e "PGPASSWORD=$N8N_DB_PASSWORD" -e "PGSSLMODE=require")
paso "Esquema 'n8n' en el Postgres de Supabase"
docker run --rm "${PG_ENV[@]}" postgres:16-alpine psql -v ON_ERROR_STOP=1 -q \
  -c "create schema if not exists n8n;"

N8N_DB_ENV=(
  "DB_TYPE=postgresdb" "DB_POSTGRESDB_HOST=$N8N_DB_HOST" "DB_POSTGRESDB_PORT=$N8N_DB_PORT"
  "DB_POSTGRESDB_DATABASE=$N8N_DB_NAME" "DB_POSTGRESDB_USER=$N8N_DB_USER" "DB_POSTGRESDB_SCHEMA=n8n"
  "DB_POSTGRESDB_SSL_ENABLED=true" "DB_POSTGRESDB_SSL_REJECT_UNAUTHORIZED=false"
)

paso "Importando y publicando el workflow en la base de n8n"
WORKFLOWS_DIR="$(cd "$RAIZ/n8n-workflows" && (pwd -W 2>/dev/null || pwd))"
DOCKER_N8N_ENV=(-e "DB_POSTGRESDB_PASSWORD=$N8N_DB_PASSWORD" -e "N8N_ENCRYPTION_KEY=$N8N_ENCRYPTION_KEY")
for v in "${N8N_DB_ENV[@]}"; do DOCKER_N8N_ENV+=(-e "$v"); done
if docker run --rm "${DOCKER_N8N_ENV[@]}" -v "$WORKFLOWS_DIR:/workflows:ro" --entrypoint n8n "$N8N_IMAGEN" \
     import:workflow --input=/workflows/contract-analysis.json; then
  docker run --rm "${DOCKER_N8N_ENV[@]}" --entrypoint n8n "$N8N_IMAGEN" \
    publish:workflow --id=analizarContrato
else
  # En una segunda corrida n8n no deja reemplazar un workflow publicado desde la CLI
  # ("You do not have permission to deactivate this workflow"): se mantiene el existente.
  EXISTE="$(docker run --rm "${PG_ENV[@]}" postgres:16-alpine psql -tAc \
    "select count(*) from n8n.workflow_entity where id = 'analizarContrato';" | tr -d '[:space:]')"
  [ "$EXISTE" = "1" ] || error "No se pudo importar el workflow de n8n"
  echo "AVISO: el workflow ya estaba importado; se mantiene esa versión."
  echo "       Para actualizarlo: en n8n, Import from File con n8n-workflows/contract-analysis.json y Publish."
fi

# ─── 5. n8n en Container Apps ───────────────────────────────────────────────
paso "Entorno de Container Apps"
# Modo WorkloadProfiles (perfil "Consumption", serverless). Desde la CLI 2.93 el modo por
# defecto es "Express", que rechaza la imagen de n8n ("unsupported device nodes").
MODO_ACA="$(az containerapp env show -g "$GRUPO" -n "$ENTORNO_ACA" --query properties.environmentMode -o tsv 2>/dev/null || true)"
if [ "$MODO_ACA" = "Express" ]; then
  echo "El entorno quedó en modo Express: se borra y se crea de nuevo."
  az containerapp delete -g "$GRUPO" -n "$N8N_APP" --yes -o none 2>/dev/null || true
  az containerapp env delete -g "$GRUPO" -n "$ENTORNO_ACA" --yes -o none
  MODO_ACA=""
fi
if [ -z "$MODO_ACA" ]; then
  az containerapp env create -g "$GRUPO" -n "$ENTORNO_ACA" -l "$UBICACION" \
    --environment-mode WorkloadProfiles --logs-destination log-analytics \
    --logs-workspace-id "$LOGS_ID" --logs-workspace-key "$LOGS_KEY" -o none
fi
DOMINIO_ACA="$(az containerapp env show -g "$GRUPO" -n "$ENTORNO_ACA" --query properties.defaultDomain -o tsv)"
N8N_URL="https://$N8N_APP.$DOMINIO_ACA"

N8N_SECRETOS=(
  "anthropic-key=$ANTHROPIC_API_KEY" "webhook-secret=$N8N_WEBHOOK_SECRET"
  "db-password=$N8N_DB_PASSWORD" "encryption-key=$N8N_ENCRYPTION_KEY"
)
N8N_VARS=(
  "${N8N_DB_ENV[@]}"
  "DB_POSTGRESDB_PASSWORD=secretref:db-password" "N8N_ENCRYPTION_KEY=secretref:encryption-key"
  "ANTHROPIC_API_KEY=secretref:anthropic-key" "N8N_WEBHOOK_SECRET=secretref:webhook-secret"
  "CLAUDE_MODEL=$CLAUDE_MODEL" "ANTHROPIC_BASE_URL=https://api.anthropic.com"
  "BACKEND_URL=$BACKEND_URL" "WEBHOOK_URL=$N8N_URL/" "N8N_PROXY_HOPS=1"
  "N8N_BLOCK_ENV_ACCESS_IN_NODE=false" "GENERIC_TIMEZONE=America/Argentina/Buenos_Aires"
  "N8N_DIAGNOSTICS_ENABLED=false" "DESPLIEGUE=$(date +%s)"
)

paso "n8n en Container Apps (1 réplica, 0,5 vCPU / 1 GiB)"
if ! az containerapp show -g "$GRUPO" -n "$N8N_APP" -o none 2>/dev/null; then
  az containerapp create -g "$GRUPO" -n "$N8N_APP" --environment "$ENTORNO_ACA" \
    --image "$N8N_IMAGEN" --ingress external --target-port 5678 \
    --min-replicas 1 --max-replicas 1 --cpu 0.5 --memory 1.0Gi \
    --secrets "${N8N_SECRETOS[@]}" --env-vars "${N8N_VARS[@]}" -o none
else
  az containerapp secret set -g "$GRUPO" -n "$N8N_APP" --secrets "${N8N_SECRETOS[@]}" -o none
  # DESPLIEGUE cambia en cada corrida: fuerza una revisión nueva que lee el workflow recién importado
  az containerapp update -g "$GRUPO" -n "$N8N_APP" --image "$N8N_IMAGEN" \
    --min-replicas 1 --max-replicas 1 --set-env-vars "${N8N_VARS[@]}" -o none
fi

# ─── 6. Configuración y código de la Function App ───────────────────────────
paso "Variables de la Function App"
az functionapp config appsettings set -g "$GRUPO" -n "$FUNC_APP" -o none --settings \
  "MONGODB_URL=$ATLAS_MONGODB_URL" "MONGODB_DB_NAME=${MONGODB_DB_NAME:-contratos_db}" \
  "SUPABASE_URL=$SUPABASE_URL" "SUPABASE_JWT_SECRET=${SUPABASE_JWT_SECRET:-}" \
  "AZURE_STORAGE_ACCOUNT_NAME=$AZURE_STORAGE_ACCOUNT_NAME" \
  "AZURE_STORAGE_ACCOUNT_KEY=$AZURE_STORAGE_ACCOUNT_KEY" \
  "AZURE_STORAGE_CONTAINER_NAME=$AZURE_STORAGE_CONTAINER_NAME" \
  "N8N_WEBHOOK_URL=$N8N_URL/webhook/analizar-contrato" "N8N_WEBHOOK_SECRET=$N8N_WEBHOOK_SECRET" \
  "ANTHROPIC_API_KEY=$ANTHROPIC_API_KEY" "CLAUDE_MODEL=$CLAUDE_MODEL" \
  "CORS_ORIGINS=$FRONTEND_URL,http://localhost:3000" "APP_ENV=production" \
  "COLA_TAREAS=$COLA_TAREAS" "COLA_CONEXION=$COLA_CONEXION"   "USUARIOS_PERMITIDOS=${USUARIOS_PERMITIDOS:-}"

paso "CORS de la Function App"
# El host de Functions responde los preflight (OPTIONS) antes de llegar a FastAPI,
# así que el CORS se configura también en la plataforma.
if ! az functionapp cors show -g "$GRUPO" -n "$FUNC_APP" --query allowedOrigins -o tsv | grep -qF "$FRONTEND_URL"; then
  az functionapp cors add -g "$GRUPO" -n "$FUNC_APP" --allowed-origins "$FRONTEND_URL" http://localhost:3000 -o none
fi
az functionapp cors credentials -g "$GRUPO" -n "$FUNC_APP" --enable true -o none

paso "Empaquetando y subiendo el backend (build remoto)"
ZIP="$(mktemp -d)/backend.zip"
ORIGEN="$RAIZ/backend-info"
# En Git Bash, Python y az son programas de Windows: necesitan rutas en formato C:\...
if command -v cygpath >/dev/null; then ZIP="$(cygpath -w "$ZIP")"; ORIGEN="$(cygpath -w "$ORIGEN")"; fi
"$PYTHON" - "$ORIGEN" "$ZIP" <<'PY'
import os, sys, zipfile
origen, destino = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
    for archivo in ("function_app.py", "host.json", "requirements.txt"):
        z.write(os.path.join(origen, archivo), archivo)
    for carpeta, dirs, archivos in os.walk(os.path.join(origen, "app")):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for a in archivos:
            ruta = os.path.join(carpeta, a)
            z.write(ruta, os.path.relpath(ruta, origen))
PY
az functionapp deployment source config-zip -g "$GRUPO" -n "$FUNC_APP" --src "$ZIP" --build-remote true -o none

# ─── 7. Verificación ────────────────────────────────────────────────────────
paso "Probando el backend ($BACKEND_URL/health)"
for i in $(seq 1 30); do
  if curl -sf "$BACKEND_URL/health" >/dev/null; then echo "Backend OK"; break; fi
  [ "$i" = 30 ] && echo "El backend todavía no responde; revisá los logs en el portal (Function App > Log stream)."
  sleep 10
done
paso "Probando n8n ($N8N_URL/healthz)"
for i in $(seq 1 30); do
  if curl -sf "$N8N_URL/healthz" >/dev/null; then echo "n8n OK"; break; fi
  [ "$i" = 30 ] && echo "n8n todavía no responde; revisá: az containerapp logs show -g $GRUPO -n $N8N_APP"
  sleep 10
done

cat <<EOF

────────────────────────────────────────────────────────────────────────
Listo.
  Backend (Functions): $BACKEND_URL      (Swagger en $BACKEND_URL/docs)
  n8n (Container Apps): $N8N_URL

Falta, a mano:
  1. Entrá YA a $N8N_URL y creá la cuenta de administrador de n8n
     (la primera persona que entra la crea).
  2. Vercel > Settings > Environment Variables:
       NEXT_PUBLIC_API_URL=$BACKEND_URL
     y redeployá el frontend.
  3. Supabase > Authentication > URL Configuration: Site URL $FRONTEND_URL
     y Redirect URL $FRONTEND_URL/auth/callback
  4. Portal de Azure > Cost Management > Budgets: presupuesto mensual de USD 20
     con alerta por email al 80 %.
────────────────────────────────────────────────────────────────────────
EOF
