from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://finanzas:finanzas@127.0.0.1:5433/finanzas"
    api_token: str = ""
    # Enable Banking (§5.2): la clave es <eb_key_dir>/<eb_app_id>.pem, montada en solo lectura
    eb_app_id: str = ""
    eb_key_dir: str = "/run/secrets/finanzas"
    eb_redirect_url: str = ""


settings = Settings()
