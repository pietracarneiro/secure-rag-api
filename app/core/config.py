from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str
    # Sem valor padrao: a aplicacao nao sobe se o segredo faltar.
    jwt_secret_key: SecretStr = Field(min_length=32)
    storage_dir: str = "storage"
    # Ollama local, usado para gerar os embeddings. O padrao serve para o dia a dia.
    ollama_base_url: str = "http://localhost:11434"
    embedding_model: str = "bge-m3"
    # Abaixo disso o chunk nao e considerado parecido. Valor escolhido em eval/ (ver docs/AVALIACAO.md).
    search_min_similarity: float = 0.50
    # Geracao de respostas (medido em CPU: ~18 tokens/s lendo, ~6,5 tokens/s escrevendo).
    generation_model: str = "qwen3.5:4b"
    # Orcamento de caracteres dos trechos enviados ao modelo (~400 tokens).
    generation_context_chars: int = 1600
    generation_max_tokens: int = 150
    generation_num_ctx: int = 1024
    # Limite de pedidos por minuto (login: por IP; search e ask: por usuario).
    login_rate_limit_per_minute: int = 10
    search_rate_limit_per_minute: int = 30
    ask_rate_limit_per_minute: int = 3  # o /ask usa a CPU por ate ~1 minuto

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        hide_input_in_errors=True,  # nao imprime segredos em erros de validacao
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
