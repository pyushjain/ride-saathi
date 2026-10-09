"""Localized text is rendered from validated outcomes, never model-authored claims."""

from datetime import timedelta
from urllib.parse import urlencode
from uuid import uuid4

from app.db.base import now
from app.modules.agent.schemas import Handoff

# Place names/addresses are retained as returned by the place provider.
TEXT = {
'en': {
'ASK_DESTINATION': 'Where would you like to go?',
'CHOOSE_PLACE': 'Which one did you mean? {choices}',
'CONFIRM_PLACE': 'Shall we go to {place}?',
'LOCATION_REQUIRED': 'Got it. Let’s update your pickup location before opening Uber.',
'HANDOFF_READY': 'All set. Choose your ride in Uber to finish booking.',
'CANCELLED': 'No problem. Where would you like to go instead?',
'HELP': 'Tell me where you’d like to go. Then choose your ride and finish booking in Uber.',
'UNSUPPORTED': 'I can help you find a place and open it in Uber. Where would you like to go?',
'NO_PLACES': 'I couldn’t find that place. Could you tell me a nearby landmark?',
'PROVIDER_UNAVAILABLE': 'Sorry, that didn’t work. Shall we try again?',
'PLEASE_REPEAT': 'Could you say the place again? You can also tap one of the options.',
},
'hi': {
'ASK_DESTINATION': 'आप कहाँ जाना चाहेंगे?',
'CHOOSE_PLACE': 'इनमें से कौन सी जगह? {choices}',
'CONFIRM_PLACE': '{place} चलें?',
'LOCATION_REQUIRED': 'ठीक है। Uber खोलने से पहले आपकी पिकअप लोकेशन अपडेट कर लेते हैं।',
'HANDOFF_READY': 'ठीक है। अब Uber में अपनी राइड चुनकर बुकिंग पूरी कर लीजिए।',
'CANCELLED': 'कोई बात नहीं। अब कहाँ चलें?',
'HELP': 'बताइए, कहाँ जाना है? फिर Uber में अपनी राइड चुनकर बुकिंग पूरी कर लीजिए।',
'UNSUPPORTED': 'जगह ढूँढने और Uber खोलने में आपकी मदद कर सकती हूँ। कहाँ जाना है?',
'NO_PLACES': 'वह जगह नहीं मिल रही। पास का कोई लैंडमार्क बताएँगे?',
'PROVIDER_UNAVAILABLE': 'माफ़ कीजिए, अभी दिक्कत आ रही है। फिर से कोशिश करें?',
'PLEASE_REPEAT': 'जगह का नाम एक बार फिर कहेंगे? चाहें तो स्क्रीन पर भी चुन सकते हैं।',
},
 'te': {
'ASK_DESTINATION': 'చెప్పండి, ఎక్కడికి వెళ్దాం?',
'CHOOSE_PLACE': 'వీటిలో ఏ చోటికి వెళ్లాలి? {choices}',
'CONFIRM_PLACE': '{place}కి వెళ్దామా?',
'LOCATION_REQUIRED': 'సరే. Uber తెరిచే ముందు మీ పికప్ లొకేషన్ అప్‌డేట్ చేద్దాం.',
'HANDOFF_READY': 'సరే. ఇప్పుడు Uberలో మీ రైడ్ ఎంచుకుని బుకింగ్ పూర్తి చేయండి.',
'CANCELLED': 'పర్లేదు. మరి ఎక్కడికి వెళ్దాం?',
'HELP': 'ఎక్కడికి వెళ్లాలో చెప్పండి. ఆ తర్వాత Uberలో రైడ్ ఎంచుకుని బుకింగ్ పూర్తి చేయండి.',
'UNSUPPORTED': 'వెళ్లే చోటు వెతికి, Uber తెరవడంలో సాయం చేస్తాను. ఎక్కడికి వెళ్లాలి?',
'NO_PLACES': 'ఆ చోటు కనిపించడం లేదు. దగ్గరలో ఏదైనా ల్యాండ్‌మార్క్ చెప్పగలరా?',
'PROVIDER_UNAVAILABLE': 'క్షమించండి, చిన్న ఇబ్బంది వచ్చింది. మరోసారి ప్రయత్నిద్దామా?',
'PLEASE_REPEAT': 'వెళ్లే చోటు పేరు మరోసారి చెబుతారా? స్క్రీన్ మీద కూడా ఎంచుకోవచ్చు.',
}}


def short_address(place):
    # Provider addresses often repeat the place and city several times. Full
    # addresses stay in the structured UI; speech needs only a brief qualifier.
    seen = {place.name.casefold().strip()}
    parts = []
    for part in place.formatted_address.split(','):
        part = part.strip()
        if part and part.casefold() not in seen:
            parts.append(part)
            seen.add(part.casefold())
        if len(parts) == 2:
            break
    value = ', '.join(parts)
    return value if len(value) <= 80 else value[:80].rsplit(' ', 1)[0]


def render(code, language, selected=None, candidates=()):
    def label(place, qualify):
        address = short_address(place) if qualify else ''
        return f'{place.name}, {address}' if address else place.name
    place = label(selected, True) if selected else ''
    names = [p.name.casefold().strip() for p in candidates[:3]]
    choices = '; '.join(f'{i + 1}. {label(p, names.count(p.name.casefold().strip()) > 1)}'
                        for i, p in enumerate(candidates[:3]))
    return TEXT[language][code].format(place=place, choices=choices)


def fresh(location):
    return -30 <= (now() - location.captured_at).total_seconds() <= 120


def prepare_handoff(pickup, destination):
    if not fresh(pickup) or not destination.resolved:
        raise ValueError('A fresh pickup and resolved destination are required')
    query = urlencode({'action': 'setPickup', 'pickup[latitude]': pickup.latitude,
        'pickup[longitude]': pickup.longitude, 'dropoff[latitude]': destination.latitude,
        'dropoff[longitude]': destination.longitude, 'dropoff[nickname]': destination.name,
        'dropoff[formatted_address]': destination.formatted_address})
    # Nothing supplied by the LLM can change the scheme, host, or ride provider.
    return Handoff(id=uuid4(), app_url='uber://riderequest?' + query,
        web_url='https://m.uber.com/ul/?' + query, expires_at=now() + timedelta(seconds=120),
        pickup=pickup, destination=destination)
