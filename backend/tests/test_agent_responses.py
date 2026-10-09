import pytest

from app.modules.agent.responses import render
from app.modules.agent.schemas import Candidate


def place(name, address):
    return Candidate(ref='test', provider='ola', provider_place_id='test', name=name,
                     formatted_address=address, latitude=17.4, longitude=78.4)


@pytest.mark.parametrize('language', ['en', 'hi', 'te'])
def test_selection_speaks_names_without_repeating_full_addresses(language):
    candidates = [place('Ameerpet', 'Ameerpet, Hyderabad, Telangana, India'),
                  place('Ameerpet Metro Station', 'Ameerpet Metro Station, Aditya Enclave, ' + 'Administrative district, ' * 15)]
    text = render('CHOOSE_PLACE', language, candidates=candidates)
    assert '1. Ameerpet' in text and '2. Ameerpet Metro Station' in text
    assert 'Administrative district' not in text
    assert len(text) < 160


def test_same_named_choices_include_a_short_distinguishing_address():
    text = render('CHOOSE_PLACE', 'en', candidates=[
        place('Metro Station', 'Metro Station, Aditya Enclave, Hyderabad, Telangana'),
        place('Metro Station', 'Metro Station, Sai Sarathi Nagar, Hyderabad, Telangana')])
    assert 'Aditya Enclave' in text and 'Sai Sarathi Nagar' in text
    assert 'Telangana' not in text


def test_confirmation_deduplicates_and_bounds_address():
    selected = place('Metro Station', 'Metro Station, Metro Station, Aditya Enclave, Hyderabad, Hyderabad, Telangana')
    text = render('CONFIRM_PLACE', 'en', selected=selected)
    assert text.count('Metro Station') == 1
    assert text.count('Hyderabad') == 1
    assert 'Telangana' not in text
