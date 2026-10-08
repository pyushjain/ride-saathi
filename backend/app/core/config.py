"""Settings from the process environment, injected by Doppler at startup."""

import os
from dataclasses import dataclass, field


@dataclass
class Settings:
    voice_tts_enabled: bool = field(default_factory=lambda: os.getenv("VOICE_TTS_ENABLED", "false").lower() == "true")
    azure_speech_endpoint: str = field(default_factory=lambda: os.getenv("AZURE_SPEECH_ENDPOINT", ""))
    tts_timeout_seconds: float = field(default_factory=lambda: float(os.getenv("TTS_TIMEOUT_SECONDS", "8")))
    tts_global_rate_limit_per_minute: int = field(default_factory=lambda: int(os.getenv("TTS_GLOBAL_RATE_LIMIT_PER_MINUTE", "120")))
    tts_rate_limit_per_minute: int = field(default_factory=lambda: int(os.getenv("TTS_RATE_LIMIT_PER_MINUTE", "30")))
    tts_voice_en: str = field(default_factory=lambda: os.getenv("TTS_VOICE_EN", "en-IN-NeerjaNeural"))
    tts_voice_hi: str = field(default_factory=lambda: os.getenv("TTS_VOICE_HI", "hi-IN-SwaraNeural"))
    tts_voice_te: str = field(default_factory=lambda: os.getenv("TTS_VOICE_TE", "te-IN-ShrutiNeural"))
    voice_agent_enabled: bool = field(default_factory=lambda: os.getenv("VOICE_AGENT_ENABLED", "false").lower() == "true")
    azure_openai_endpoint: str = field(default_factory=lambda: os.getenv("AZURE_OPENAI_ENDPOINT", ""))
    azure_openai_key: str = field(default_factory=lambda: os.getenv("AZURE_OPENAI_KEY", ""))
    azure_openai_model_deployment: str = field(default_factory=lambda: os.getenv("AZURE_OPENAI_MODEL_DEPLOYMENT", ""))
    azure_openai_embedding_model_deployment: str = field(default_factory=lambda: os.getenv("AZURE_OPENAI_EMBEDDING_MODEL_DEPLOYMENT", ""))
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
