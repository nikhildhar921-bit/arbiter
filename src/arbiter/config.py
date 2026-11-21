from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    # No user/password: falls back to the OS user (local Postgres)
    database_url: str = "postgresql+psycopg://localhost:5432/arbiter"
    OPEN_AI_KEY: str
    # When true, skip the real OpenAI embeddings call (and Qdrant write) so a
    # load test doesn't cost real money or contend for the local Qdrant lock.
    # Not for normal use — set only for a load-test run.
    load_test_mode: bool = False
    # Stub business-logic service, split out for container/Kubernetes practice.
    business_logic_url: str = "http://localhost:9000"
    # MCP server: the URL Claude connects to, and the single login allowed on
    # the OAuth login page. Login is refused while email/password are empty.
    mcp_base_url: str = "http://localhost:8000"
    mcp_login_email: str = ""
    mcp_login_password: str = ""

settings = Settings()
