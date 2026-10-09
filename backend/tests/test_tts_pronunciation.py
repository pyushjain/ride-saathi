from xml.etree import ElementTree as ET

import pytest

from app.integrations.tts.azure import ssml
from app.voice_worker.tts_config import TTSConfig

NS = {'s': 'http://www.w3.org/2001/10/synthesis'}


@pytest.mark.parametrize('language', ['en', 'hi', 'te'])
@pytest.mark.parametrize('code', ['CONFIRM_PLACE', 'CHOOSE_PLACE', 'HANDOFF_READY'])
def test_default_pronunciation_preserves_text_without_custom_markup(language, code):
    text = '1. Ameerpet Metro Station & Rd.; 2. <voice name="evil">Uber</voice> Uberలో'
    config = TTSConfig('key', 'region')
    root = ET.fromstring(ssml(config, text, language, code))
    voice = root.find('s:voice', NS)
    assert voice.attrib == {'name': config.voice(language)}
    assert list(voice) == []
    assert voice.text == text
    assert len(list(root)) == 1


def test_alternate_voices_use_default_delivery():
    config = TTSConfig('key', 'region', voice_en='en-IN-AartiNeural')
    root = ET.fromstring(ssml(config, 'Shall we go?', 'en', 'CONFIRM_PLACE'))
    voice = root.find('s:voice', NS)
    assert voice.attrib['name'] == 'en-IN-AartiNeural'
    assert list(voice) == []
