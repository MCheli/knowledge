"""Application configuration sourced from env (KNOWLEDGE_ prefix) and a .env file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _find_env_file() -> tuple[str, ...]:
    """Look for .env in the project root regardless of CWD.

    Backend code lives at <root>/backend/app/config.py; walk up to find .env. Falls back to a
    plain ".env" so a CWD-local file still wins.
    """
    here = Path(__file__).resolve()
    candidates: list[str] = [".env"]
    for parent in here.parents:
        env_path = parent / ".env"
        if env_path.is_file():
            candidates.append(str(env_path))
            break
    return tuple(candidates)


# Defaults that are public in this repo. Production must override them.
DEV_JWT_SECRET = "dev-only-not-secret-change-me"
DEV_API_KEY_PEPPER = "dev-only-api-key-pepper-change-me"
_PLACEHOLDER_SECRETS = {
    DEV_JWT_SECRET,
    "CHANGE_ME_GENERATE_WITH_OPENSSL_RAND_HEX_32",
    "",
}


# Drift's fly-through modes (frontend/src/lib/drift/flight.js MODES); "still" turns motion off.
AMBIENT_MODES = (
    "flythrough",
    "wander",
    "orbit",
    "hubhop",
    "spiral",
    "comet",
    "linkwalk",
    "still",
)


def _existing_dir(value: str | None) -> Path | None:
    if not value:
        return None
    path = Path(value).expanduser().resolve()
    return path if path.is_dir() else None


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_find_env_file(),
        env_file_encoding="utf-8",
        env_prefix="KNOWLEDGE_",
        extra="ignore",
        case_sensitive=False,
    )

    # Runtime
    ENV: str = "development"
    # Unset means on, except in production. Set true/false to force it either way.
    ENABLE_DOCS: bool | None = None

    # The vault (read-only Markdown) and the writable data dir (SQLite index + app db).
    VAULT_PATH: str = "/vault"
    DATA_DIR: str = "/data"
    # Rebuild the index when files change (watchfiles). Tests turn it off.
    WATCH: bool = True
    WATCH_DEBOUNCE_MS: int = 1500

    # The origin users reach the app at (OAuth redirect default, cookie policy).
    PUBLIC_URL: str | None = None

    # Session JWT in an httpOnly cookie. A token expires JWT_EXPIRE_DAYS after issue; requests
    # renew it once it is older than JWT_REFRESH_AFTER_HOURS, never past JWT_MAX_SESSION_DAYS.
    JWT_SECRET: str = Field(default=DEV_JWT_SECRET)
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_DAYS: int = 30
    JWT_REFRESH_AFTER_HOURS: int = 12
    JWT_MAX_SESSION_DAYS: int = 90
    COOKIE_SECURE: bool = False
    COOKIE_DOMAIN: str | None = None

    # API keys (kn_...): pepper for HMAC hashing. Rotating this invalidates all keys.
    API_KEY_PEPPER: str = Field(default=DEV_API_KEY_PEPPER)

    # Google OAuth
    GOOGLE_CLIENT_ID: str | None = None
    GOOGLE_CLIENT_SECRET: str | None = None
    GOOGLE_REDIRECT_URI: str | None = None

    # Access control
    OWNER_EMAIL: str | None = None
    ALLOWED_EMAILS: str = ""

    # basic-memory's MCP endpoint (streamable HTTP), the one writer of the vault. Unset means
    # the editor is off: every write endpoint answers 503. The project is the basic-memory
    # project that holds the vault; the timeout bounds one tool call.
    BASIC_MEMORY_URL: str | None = None
    BASIC_MEMORY_PROJECT: str = "main"
    BASIC_MEMORY_TIMEOUT_SECONDS: float = 30.0
    # After a save, how long to wait for basic-memory to materialise the file in the vault
    # before reindexing (its writes are accepted first and written to disk shortly after).
    SAVE_SETTLE_SECONDS: float = 5.0

    # The raw dumps folder (read-only, e.g. /raw), shown to the owner in the Raw area and never
    # indexed. Unset, or not a directory, hides the area: every /api/raw endpoint answers 404.
    RAW_DIR: str | None = None
    # The work laptop's raw dumps (read-only, e.g. /raw-work), a separate mount because Docker
    # can't nest one inside the read-only /raw. Shown as the top-level folder "work-laptop" of
    # the Raw area, in place of any real work-laptop folder in RAW_DIR. Unset or missing: absent.
    RAW_WORK_DIR: str | None = None
    # Bounds for the on-demand grep inside the Raw area.
    RAW_SEARCH_SECONDS: float = 3.0
    RAW_SEARCH_MAX_RESULTS: int = 200

    # The Notes MCP connector at /mcp (app.connector): notes_* tools forwarded to basic-memory,
    # plus read-only raw_* and template_* tools. Sign-in is OAuth 2.1 through the vendored
    # mcp_oauth module (Google, then ALLOWED_EMAILS + OWNER_EMAIL). MCP_AGENT_KEY_SHA256 is the
    # sha256 hex of one agent key that may call /mcp as a Bearer token, acting as the owner;
    # unset means no agent key works. MCP_POD_KEY_SHA256 is the same for the key of the Claude
    # Code pods on the home k3s cluster (also the owner; their calls are logged as "agent-pod").
    MCP_ENABLED: bool = True
    MCP_AGENT_KEY_SHA256: str | None = None
    MCP_POD_KEY_SHA256: str | None = None

    # Dev-only login bypass. Honoured only outside production (see dev_login_enabled).
    DEV_LOGIN: bool = False

    # Public demo (see app/demo.py). DEMO_MODE turns a deployment into the demo: a generated
    # vault of made-up notes that visitors may browse and edit, rebuilt on every start.
    # DEMO_URL on the real deployment makes its login page link to the demo.
    DEMO_MODE: bool = False
    DEMO_URL: str | None = None
    DEMO_USER_EMAIL: str = "claudius@knowledge.dev"

    # CORS, comma-separated. Stored raw so pydantic-settings doesn't JSON-decode it.
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://localhost:8000"

    # Origins allowed to embed /ambient in a frame (the ambient display's kiosk slideshow),
    # comma-separated, e.g. http://127.0.0.1:8765. Empty keeps frame-ancestors 'none'.
    AMBIENT_FRAME_ANCESTORS: str = ""

    # The /ambient page's default fly-through mode (one of AMBIENT_MODES); a #mode= in the
    # page's URL fragment overrides it. Empty or unknown means the page's own default (wander).
    AMBIENT_MODE: str = ""

    @field_validator(
        "COOKIE_DOMAIN",
        "ENABLE_DOCS",
        "PUBLIC_URL",
        "OWNER_EMAIL",
        "BASIC_MEMORY_URL",
        "RAW_DIR",
        "RAW_WORK_DIR",
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "GOOGLE_REDIRECT_URI",
        "DEMO_URL",
        "MCP_AGENT_KEY_SHA256",
        "MCP_POD_KEY_SHA256",
        mode="before",
    )
    @classmethod
    def _empty_to_none(cls, v):
        if v == "" or v is None:
            return None
        return v

    @property
    def vault_path(self) -> Path:
        return Path(self.VAULT_PATH).expanduser().resolve()

    @property
    def data_dir(self) -> Path:
        return Path(self.DATA_DIR).expanduser().resolve()

    @property
    def raw_dir(self) -> Path | None:
        """The raw folder, resolved, or None when it is unset or missing."""
        return _existing_dir(self.RAW_DIR)

    @property
    def raw_work_dir(self) -> Path | None:
        """The work laptop's raw folder, resolved, or None when it is unset or missing."""
        return _existing_dir(self.RAW_WORK_DIR)

    @property
    def allowed_origins_list(self) -> list[str]:
        return [s.strip() for s in self.ALLOWED_ORIGINS.split(",") if s.strip()]

    @property
    def allowed_emails(self) -> frozenset[str]:
        emails = {e.strip().lower() for e in self.ALLOWED_EMAILS.split(",") if e.strip()}
        if self.OWNER_EMAIL:
            emails.add(self.OWNER_EMAIL.strip().lower())
        return frozenset(emails)

    @property
    def owner_email(self) -> str | None:
        if self.DEMO_MODE:  # the demo persona owns the demo vault
            return self.DEMO_USER_EMAIL.strip().lower()
        return self.OWNER_EMAIL.strip().lower() if self.OWNER_EMAIL else None

    @property
    def is_production(self) -> bool:
        return self.ENV.lower() == "production"

    @property
    def dev_login_enabled(self) -> bool:
        """The bypass works only when asked for AND this is not production."""
        return self.DEV_LOGIN and not self.is_production

    @property
    def ambient_mode(self) -> str | None:
        mode = self.AMBIENT_MODE.strip().lower().replace("-", "").replace("_", "").replace(" ", "")
        return mode if mode in AMBIENT_MODES else None

    @property
    def editor_enabled(self) -> bool:
        # The demo saves into its own sandbox vault (app/demo.py), never through basic-memory.
        return bool(self.BASIC_MEMORY_URL) or self.DEMO_MODE

    @property
    def docs_enabled(self) -> bool:
        if self.ENABLE_DOCS is None:
            return not self.is_production
        return self.ENABLE_DOCS


def check_production_settings(s: Settings) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for insecure production settings.

    Errors stop startup (see main.lifespan). The defaults are public, and anyone who knows the
    JWT secret can mint a session for any user.
    """
    if not s.is_production:
        return [], []
    errors = []
    if s.JWT_SECRET in _PLACEHOLDER_SECRETS:
        errors.append(
            "KNOWLEDGE_ENV=production with the default KNOWLEDGE_JWT_SECRET: anyone can forge "
            "sessions. Set it to `openssl rand -hex 32`."
        )
    elif len(s.JWT_SECRET) < 32:
        errors.append("KNOWLEDGE_JWT_SECRET is shorter than 32 characters.")
    if s.API_KEY_PEPPER in (DEV_API_KEY_PEPPER, "") or s.API_KEY_PEPPER in _PLACEHOLDER_SECRETS:
        errors.append(
            "KNOWLEDGE_API_KEY_PEPPER is the public default. Setting it invalidates existing keys."
        )
    if s.DEV_LOGIN:
        errors.append("KNOWLEDGE_DEV_LOGIN is set in production; the bypass must stay off.")
    if not s.owner_email:
        errors.append("KNOWLEDGE_OWNER_EMAIL is unset; nobody could sign in or grant access.")
    warnings = []
    if not s.COOKIE_SECURE:
        warnings.append(
            "KNOWLEDGE_COOKIE_SECURE is false; session cookies can travel over plain HTTP."
        )
    return errors, warnings


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
