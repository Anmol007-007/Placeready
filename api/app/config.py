from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# The .env file lives in the placeready folder, two levels above this file.
ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    # Reads matching values from the .env file. Names are not case-sensitive.
    model_config = SettingsConfigDict(env_file=ENV_FILE)

    postgres_user: str
    postgres_password: str
    postgres_db: str

    # The public ID of our Google sign-in app. It is not a secret.
    google_client_id: str

    # Signs our own session tokens. Must stay private.
    session_secret: str
    # How long a session lasts, in minutes. 480 means 8 hours.
    session_ttl_minutes: int = 480

    @property
    def database_url(self) -> str:
        # The address of the database: driver, user, password, host, port, database name.
        return (
            f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
            f"@127.0.0.1:5432/{self.postgres_db}"
        )


# One shared settings object for the whole app.
settings = Settings()