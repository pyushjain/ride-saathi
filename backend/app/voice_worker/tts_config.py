"""Only synthesis credentials and bounded voice settings cross into the child."""
from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class TTSConfig:
    key: str
    region: str
    endpoint: str = ''
    timeout: float = 8
    voice_en: str = 'en-IN-NeerjaNeural'
    voice_hi: str = 'hi-IN-SwaraNeural'
    voice_te: str = 'te-IN-ShrutiNeural'

    def validate(self):
        if not self.key or not self.region or not 0 < self.timeout <= 60:
            raise ValueError('TTS requires Speech credentials and a timeout in (0, 60]')
        if self.endpoint:
            url = urlsplit(self.endpoint)
            if url.scheme != 'https' or not url.hostname or url.username or url.password or url.query or url.fragment:
                raise ValueError('AZURE_SPEECH_ENDPOINT must be a credential-free HTTPS endpoint')
        for language in ('en', 'hi', 'te'):
            voice = getattr(self, 'voice_' + language)
            if not voice.startswith(language + '-IN-') or not voice.replace('-', '').isalnum():
                raise ValueError('TTS voice must match the configured Indian session language')

    def voice(self, language):
        return getattr(self, 'voice_' + language)

    def expression(self, language, code):
        voice = self.voice(language)
        expressive = voice in {'en-IN-NeerjaNeural', 'hi-IN-SwaraNeural'}
        error = code in {'NO_PLACES', 'PROVIDER_UNAVAILABLE', 'PLEASE_REPEAT'}
        # Light warmth across the conversation, rather than a neutral IVR voice
        # that abruptly becomes cheerful only at the end. Never pitch-shift it.
        style = ('empathetic' if error else 'cheerful') if expressive else None
        return style, -5 if error else -2

    def style_degree(self, code):
        return '0.55' if code in {'NO_PLACES', 'PROVIDER_UNAVAILABLE', 'PLEASE_REPEAT'} else '0.35'
