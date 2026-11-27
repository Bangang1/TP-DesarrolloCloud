# Suchus Contract AI — Análisis de Contratos con IA

Sistema para subir contratos en PDF o DOCX, analizarlos automáticamente con IA en segundo plano (semáforo de cláusulas: rojo, amarillo y verde) y luego hacer preguntas sobre el análisis mediante un chat.

## Arquitectura

```
Navegador ──PUT (SAS escritura)──> Azure Blob Storage
    │                                     ▲
    │ JWT Supabase                        │ GET (SAS lectura)
    ▼                                     │
Frontend (Next.js) ──> Backend (FastAPI) ──webhook──> n8n ──> Claude
                            │   ▲                      │
                            ▼   └──── resultado ───────┘
                         MongoDB
```

1. El usuario inicia sesión con Supabase (email o Google).
2. El frontend pide un SAS de escritura (Server Action) y sube el PDF o DOCX directo a Azure Blob Storage.
3. El frontend registra el contrato en FastAPI, que lo guarda en MongoDB y dispara el webhook de n8n con una URL de lectura temporal.
4. n8n descarga el archivo, extrae el texto (PDF o DOCX), Claude clasifica cada cláusula como crítica (rojo), importante (amarillo) o leve (verde) y n8n envía el resultado al backend.
5. El usuario consulta el análisis y chatea sobre el contrato.

## Servicios

| Servicio      | Tecnología                  | Puerto local |
|---------------|-----------------------------|--------------|
| Frontend      | Next.js 16 + Supabase Auth  | 3000         |
| Backend Info  | FastAPI + Beanie            | 8000         |
| n8n           | n8n                         | 5678         |
| MongoDB       | MongoDB 7                   | 27017        |
| Archivos      | Azure Blob Storage          | —            |

## Levantar en local

```bash
cp .env.example .env                                  # secreto de n8n
cp backend-info/.env.example backend-info/.env        # backend
cp frontend/.env.local.example frontend/.env.local    # frontend

docker-compose up -d --build   # MongoDB, FastAPI y n8n

cd frontend
npm install
npm run dev
```

Después importá y activá el workflow de n8n (ver [DEPLOY.md](DEPLOY.md), paso 5). También se puede hacer por línea de comandos:

```bash
docker exec contratos_n8n n8n import:workflow --input=/workflows/contract-analysis.json
docker exec contratos_n8n n8n publish:workflow --id=analizarContrato
docker compose restart n8n
```

## Tests

El backend tiene tests con `pytest`. Usan una MongoDB en memoria, así que no hace falta Docker ni claves de Supabase, Azure o Claude:

```bash
cd backend-info
pip install -r requirements-dev.txt
pytest
```

En el frontend, el control de calidad es ESLint, TypeScript y el build:

```bash
cd frontend
npm run lint && npx tsc --noEmit && npm run build
```

## Integración continua

En cada push o Pull Request a `main`, GitHub Actions ([.github/workflows/ci.yml](.github/workflows/ci.yml)) corre los tests del backend y el lint, TypeScript, build y `npm audit` del frontend. El resultado se ve en la pestaña **Actions** del repositorio.

## Uso de IA en el desarrollo

Cada decisión tomada con ayuda de herramientas de IA queda registrada en [AI-DECISIONS.md](AI-DECISIONS.md): qué se pidió, qué propuso la IA, qué se corrigió y cómo se validó.

## Estructura

```
/
├── frontend/          # Next.js + Supabase Auth + subida directa a Azure
├── backend-info/      # FastAPI - contratos, chat, webhooks de n8n
├── n8n-workflows/     # Workflow exportado de n8n
├── docs/              # Documentación y diagramas
├── docker-compose.yml
└── README.md
```
