from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "postgresql+psycopg://pulse:pulse@localhost:5432/pulse"
    cors_origins: list[str] = ["http://localhost:5173"]
    app_env: str = "development"
    secret_key: str = ""  # encrypts stored WooCommerce credentials; auto-generated into .pulse_secret if empty
    # Groq (free keys at https://console.groq.com/keys) - OpenAI-compatible API. Never logged or returned by any endpoint.
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"  # must support tool use; see https://console.groq.com/docs/models
    groq_base_url: str = "https://api.groq.com/openai/v1"
    # WooCommerce (optional: can instead be connected from the Integrations page)
    woocommerce_url: str = ""
    woocommerce_key: str = ""
    woocommerce_secret: str = ""
    woocommerce_webhook_secret: str = ""


settings = Settings()
