"""Settings from the process environment, injected by Doppler at startup."""

import os
from dataclasses import dataclass, field


@dataclass
class Settings:
    database_url: str = field(default_factory=lambda: os.getenv("DATABASE_URL", ""))
    ola_key: str = field(default_factory=lambda: os.getenv("OLA_MAPS_API_KEY", ""))
    places_timeout: float = field(
        default_factory=lambda: float(os.getenv("PLACES_TIMEOUT_SECONDS", "5"))
    )
    global_rpm: int = field(default_factory=lambda: int(os.getenv("GLOBAL_RPM", "3000")))
    ip_rpm: int = field(default_factory=lambda: int(os.getenv("IP_RPM", "300")))
    user_rpm: int = field(default_factory=lambda: int(os.getenv("USER_RPM", "120")))
