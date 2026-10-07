"""Settings from the process environment, injected by Doppler at startup."""

import os
from dataclasses import dataclass, field


@dataclass
class Settings:
    daily_key: str = field(default_factory=lambda: os.getenv("DAILY_API_KEY", ""))
    voice_provision_wait: float = field(
        default_factory=lambda: float(os.getenv("VOICE_PROVISION_WAIT_SECONDS", "15"))
    )
    # Maximum concurrently supervised jobs per worker, including provisioning and cleanup.
    voice_worker_capacity: int = field(
        default_factory=lambda: int(os.getenv("VOICE_WORKER_CAPACITY", "4"))
    )
    # Opt-in diagnostic tone/audio detection; keep disabled for normal sessions.
    voice_smoke_mode: bool = field(
        default_factory=lambda: os.getenv("VOICE_SMOKE_MODE", "false").lower() == "true"
    )
    voice_stt_enabled: bool = field(
        default_factory=lambda: os.getenv("VOICE_STT_ENABLED", "false").lower() == "true"
    )
    voice_vad_stop_seconds: float = field(
        default_factory=lambda: float(os.getenv("VOICE_VAD_STOP_SECONDS", "0.7"))
    )
    azure_speech_key: str = field(default_factory=lambda: os.getenv("AZURE_SPEECH_KEY", ""))
    azure_speech_region: str = field(default_factory=lambda: os.getenv("AZURE_SPEECH_REGION", ""))
    r2_endpoint: str = field(default_factory=lambda: os.getenv("R2_ENDPOINT", ""))
    r2_bucket: str = field(default_factory=lambda: os.getenv("R2_BUCKET", ""))
    r2_access_key_id: str = field(default_factory=lambda: os.getenv("R2_ACCESS_KEY_ID", ""))
    r2_secret_access_key: str = field(default_factory=lambda: os.getenv("R2_SECRET_ACCESS_KEY", ""))
    database_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL", ""))
    ola_key: str = field(default_factory=lambda: os.getenv("OLA_MAPS_API_KEY", ""))
    places_timeout: float = field(
        default_factory=lambda: float(os.getenv("PLACES_TIMEOUT_SECONDS", "5"))
    )
    global_rpm: int = field(
        default_factory=lambda: int(os.getenv("GLOBAL_RPM", "3000"))
    )
    ip_rpm: int = field(default_factory=lambda: int(os.getenv("IP_RPM", "300")))
    user_rpm: int = field(default_factory=lambda: int(os.getenv("USER_RPM", "120")))
