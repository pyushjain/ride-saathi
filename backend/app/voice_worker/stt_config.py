"""Explicit secret/config payload for the child; no ambient credential inheritance."""

from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class STTConfig:
    azure_key: str
    azure_region: str
    r2_endpoint: str
    r2_bucket: str
    r2_access_key: str
    r2_secret_key: str
    endpoint_seconds: float = 0.7

    def validate(self):
        if not all((self.azure_key, self.azure_region, self.r2_endpoint, self.r2_bucket,
                    self.r2_access_key, self.r2_secret_key)):
            raise ValueError("STT requires Azure and R2 configuration")
        url = urlsplit(self.r2_endpoint)
        if url.scheme != "https" or not url.hostname or url.username or url.password or url.query or url.fragment:
            raise ValueError("R2 endpoint must be an HTTPS origin")
        if not 0.2 <= self.endpoint_seconds <= 2:
            raise ValueError("VAD endpoint must be between 0.2 and 2 seconds")
