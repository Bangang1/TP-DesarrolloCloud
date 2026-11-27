# Guía de Despliegue en VPS (DigitalOcean / Render / Railway)

Esta guía explica cómo desplegar el sistema de Análisis de Contratos en un servidor VPS usando Docker Compose.

## Prerrequisitos

1. Un servidor VPS con Linux (Ubuntu 22.04 recomendado).
2. Docker y Docker Compose instalados.
3. Un dominio configurado apuntando a la IP de tu VPS (opcional pero recomendado para SSL).
4. Proyecto en Supabase (autenticación con email y Google).
5. Cuenta de Azure con una Storage Account y un contenedor privado para los PDFs.
6. Clave de la API de Claude, creada en https://platform.claude.com (la usan el análisis en n8n y el chat del backend). Sin clave, ambos responden "En mantenimiento, vuelva pronto."

## Pasos de Despliegue

### 1. Clonar el Repositorio

Ingresa a tu VPS por SSH y clona el proyecto:

```bash
git clone <URL_DEL_REPOSITORIO>
cd DesarrolloCloud
```

### 2. Configurar Supabase y Azure

**Supabase**
- En *Authentication → Providers* habilitá Email y Google.
- En *Authentication → URL Configuration* agregá `https://tu-dominio/auth/callback` como Redirect URL.
- En *Project Settings → API* copiá la URL y la `anon key`. El backend verifica los tokens con las claves públicas del proyecto (JWKS), así que solo necesita `SUPABASE_URL`; el *JWT Secret* (legacy) hace falta únicamente si el proyecto todavía firma con HS256.

**Azure Blob Storage**
- Creá un contenedor **privado** (por ejemplo `contratos`). El backend genera URLs de lectura temporales (SAS) para n8n, así que no hace falta acceso público.
- En la Storage Account → *Resource sharing (CORS)* → *Blob service* agregá una regla para que el navegador pueda subir los PDFs:
  - Allowed origins: `http://localhost:3000`, `https://tu-dominio`
  - Allowed methods: `PUT`
  - Allowed headers: `x-ms-blob-type,content-type`
- Copiá el nombre de la cuenta y una *Access key*.

### 3. Configurar Variables de Entorno

Hay tres archivos, cada uno con su plantilla:

```bash
cp .env.example .env                                  # docker-compose (clave de Claude, secreto de n8n, MongoDB)
cp backend-info/.env.example backend-info/.env        # backend FastAPI
cp frontend/.env.local.example frontend/.env.local    # frontend Next.js
```

- `backend-info/.env`: `SUPABASE_URL`, `N8N_WEBHOOK_SECRET` y las tres variables `AZURE_STORAGE_*`. `MONGODB_URL` lo sobrescribe docker-compose.
- `.env` (raíz): `ANTHROPIC_API_KEY` (clave de Claude, docker-compose se la pasa al backend y a n8n) y `CLAUDE_MODEL` (`claude-haiku-5-5` por defecto; `claude-sonnet-5-5` es más preciso y unas 20 veces más caro), `N8N_WEBHOOK_SECRET`, con **el mismo valor** que en `backend-info/.env`, y `MONGO_ROOT_USER` / `MONGO_ROOT_PASSWORD` (credenciales de MongoDB; elegí una contraseña segura, solo letras y números).
- `frontend/.env.local`: Supabase, `NEXT_PUBLIC_API_URL` (URL pública del backend, ej. `https://api.tudominio.com`) y las mismas variables `AZURE_STORAGE_*`.

Si el frontend se sirve desde otro dominio, agregalo a `CORS_ORIGINS` en `backend-info/.env` (separado por coma, ej: `http://localhost:3000,https://suchus.vercel.app`) y reiniciá el backend.

### 4. Iniciar los Servicios Backend (Docker)

El backend de FastAPI, MongoDB y n8n corren juntos con Docker Compose. Desde la raíz del proyecto:

```bash
docker-compose up -d --build
```

Esto levantará:
- **MongoDB** en el puerto `27017`
- **FastAPI** en el puerto `8000`
- **n8n** en el puerto `5678`

### 5. Configurar n8n

1. Accede a n8n en tu navegador: `http://TU_IP:5678`. La primera vez te pide crear la cuenta de administrador.
2. Ve a **Workflows** → **Import from File** e importa `n8n-workflows/contract-analysis.json`.
3. No hace falta cargar credenciales en n8n: el nodo "Analizar con Claude" lee `ANTHROPIC_API_KEY` y `CLAUDE_MODEL` del entorno.
4. Activa el workflow. Queda escuchando en `http://n8n:5678/webhook/analizar-contrato`, que es el valor por defecto de `N8N_WEBHOOK_URL` en el backend.

n8n no necesita credenciales de Azure: el backend le envía una URL con SAS de lectura válida por 1 hora.

### 6. Frontend (Next.js)

```bash
cd frontend
npm install
npm run build
npm run start # Opcionalmente, usa PM2: pm2 start npm --name "frontend" -- start
```

*(También puedes desplegar el frontend en Vercel conectándolo al repositorio; configurá allí las mismas variables de `frontend/.env.local`.)*

### 7. Proxy Reverso (Opcional - Nginx)

Para producción, se recomienda exponer FastAPI y n8n a través de Nginx con certificados SSL de Let's Encrypt, especialmente si vas a conectar un frontend hospedado en Vercel.

Ejemplo básico de Nginx para FastAPI:

```nginx
server {
    listen 80;
    server_name api.tudominio.com;

    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```
