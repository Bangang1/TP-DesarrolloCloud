from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache


class Settings(BaseSettings):
    # MongoDB
    mongodb_url: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "contratos_db"

    # Supabase (verificación JWT: JWKS para claves asimétricas, secret para legacy HS256)
    supabase_url: str = ""
    supabase_jwt_secret: str = ""

    # Azure Blob Storage (SAS de lectura para n8n y borrado de PDFs)
    azure_storage_account_name: str = ""
    azure_storage_account_key: str = ""
    azure_storage_container_name: str = ""

    # n8n
    n8n_webhook_url: str = "http://n8n:5678/webhook/analizar-contrato"
    n8n_webhook_secret: str = ""

    # Cola de Azure Storage para las tareas en segundo plano (solo en Azure Functions).
    # Vacía = se usan las BackgroundTasks de FastAPI (desarrollo local).
    cola_tareas: str = ""

    # Claude (chat sobre contratos; n8n usa la misma clave para el análisis)
    anthropic_api_key: str = ""
    claude_model: str = "claude-haiku-5-5"

    # App
    app_env: str = "development"
    app_secret_key: str = "changeme"

    # CORS: orígenes del frontend permitidos, separados por coma
    # ej: "http://localhost:3000,https://suchus.vercel.app"
    cors_origins: str = "http://localhost:3000"

    # Acceso restringido (ej. durante una demo con tokens limitados): emails separados por coma.
    # Vacío = cualquier usuario de Supabase puede usar la API.
    usuarios_permitidos: str = ""

    @property
    def usuarios_permitidos_set(self) -> set[str]:
        return {e.strip().lower() for e in self.usuarios_permitidos.split(",") if e.strip()}

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
