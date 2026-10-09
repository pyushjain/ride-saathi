from xml.etree import ElementTree as ET

import pytest

from app.integrations.tts.azure import ssml
from app.voice_worker.tts_config import TTSConfig

NS = {'s': 'http://www.w3.org/2001/10/synthesis'}


@pytest.mark.parametrize('language,alias', [('hi', 'अमीरपेट'), ('te', 'అమీర్‌పేట్')])
def test_native_pronunciation_preserves_displayed_place_name(language, alias):
    root = ET.fromstring(ssml(TTSConfig('key', 'region'), 'Ameerpet Metro Station', language, 'CONFIRM_PLACE'))
    sub = root.find('.//s:sub', NS)
    assert sub.attrib['alias'] == alias
    assert sub.text == 'Ameerpet'


@pytest.mark.parametrize('language', ['en', 'hi', 'te'])
def test_choice_pauses_cannot_turn_provider_text_into_ssml(language):
    text = '1. A & B; 2. <voice name="evil">Uber</voice>'
    root = ET.fromstring(ssml(TTSConfig('key', 'region'), text, language, 'CHOOSE_PLACE'))
    assert len(root.findall('.//s:voice', NS)) == 1
    assert len(root.findall('.//s:break', NS)) == 1
    assert 'A & B' in ''.join(root.itertext())
    assert '<voice name="evil">' in ''.join(root.itertext())


def test_aliases_do_not_rewrite_unrelated_place_names():
    root = ET.fromstring(ssml(TTSConfig('key', 'region'), 'Uberville Ameerpetville', 'hi', 'CONFIRM_PLACE'))
    assert not root.findall('.//s:sub', NS)


def test_telugu_uber_suffix_is_pronounced_without_changing_text():
    root = ET.fromstring(ssml(TTSConfig('key', 'region'), 'Uberలో', 'te', 'HANDOFF_READY'))
    assert root.find('.//s:sub', NS).attrib['alias'] == 'ఊబర్'
    assert ''.join(root.itertext()) == 'Uberలో'


def test_alternate_voices_never_receive_unsupported_style_tags():
    config = TTSConfig('key', 'region', voice_en='en-IN-AartiNeural')
    assert 'express-as' not in ssml(config, 'Shall we go?', 'en', 'CONFIRM_PLACE')
