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
'CHOOSE_PLACE': 'Which place do you mean? {choices}',
'CONFIRM_PLACE': 'Do you want to go to {place}? Please say yes or no.',
'LOCATION_REQUIRED': 'Your destination is confirmed. Please refresh your location to continue.',
'HANDOFF_READY': 'Your destination is ready. Open Uber to choose your ride and finish booking.',
'CANCELLED': 'Cancelled this request. Where would you like to go?',
'HELP': 'Tell me your destination. I can prepare an Uber handoff; you finish booking in Uber.',
'UNSUPPORTED': 'I can help find a destination and prepare an Uber handoff only. Where would you like to go?',
'NO_PLACES': 'I could not find that place. Please tell me its name or a nearby landmark.',
'PROVIDER_UNAVAILABLE': 'I could not complete that request. Please try again.',
'PLEASE_REPEAT': 'Please repeat your destination or choose one of the places shown.',
},
'hi': {
'ASK_DESTINATION': 'आप कहाँ जाना चाहते हैं?',
'CHOOSE_PLACE': 'आप किस जगह की बात कर रहे हैं? {choices}',
'CONFIRM_PLACE': 'क्या आप {place} जाना चाहते हैं? कृपया हाँ या नहीं कहें।',
'LOCATION_REQUIRED': 'आपका गंतव्य तय है। आगे बढ़ने के लिए अपनी लोकेशन अपडेट करें।',
'HANDOFF_READY': 'आपका गंतव्य तैयार है। राइड चुनने और बुकिंग पूरी करने के लिए Uber खोलें।',
'CANCELLED': 'यह अनुरोध रद्द कर दिया। आप कहाँ जाना चाहते हैं?',
'HELP': 'मुझे अपना गंतव्य बताएं। मैं Uber खोलने की तैयारी कर सकता हूँ; बुकिंग आप Uber में पूरी करेंगे।',
'UNSUPPORTED': 'मैं केवल गंतव्य खोजने और Uber खोलने में मदद कर सकता हूँ। आप कहाँ जाना चाहते हैं?',
'NO_PLACES': 'वह जगह नहीं मिली। उसका नाम या पास का कोई लैंडमार्क बताएं।',
'PROVIDER_UNAVAILABLE': 'यह अनुरोध पूरा नहीं हो सका। कृपया फिर कोशिश करें।',
'PLEASE_REPEAT': 'कृपया अपना गंतव्य फिर बताएं या दिखाई गई जगहों में से चुनें।',
},
 'te': {
'ASK_DESTINATION': 'మీరు ఎక్కడికి వెళ్లాలనుకుంటున్నారు?',
'CHOOSE_PLACE': 'మీరు ఏ ప్రదేశం గురించి చెబుతున్నారు? {choices}',
'CONFIRM_PLACE': 'మీరు {place} వెళ్లాలనుకుంటున్నారా? దయచేసి అవును లేదా కాదు చెప్పండి.',
'LOCATION_REQUIRED': 'మీ గమ్యస్థానం నిర్ధారించబడింది. కొనసాగడానికి మీ లొకేషన్‌ను అప్‌డేట్ చేయండి.',
'HANDOFF_READY': 'మీ గమ్యస్థానం సిద్ధంగా ఉంది. రైడ్ ఎంచుకుని బుకింగ్ పూర్తి చేయడానికి Uber తెరవండి.',
'CANCELLED': 'ఈ అభ్యర్థన రద్దయింది. మీరు ఎక్కడికి వెళ్లాలనుకుంటున్నారు?',
'HELP': 'మీ గమ్యస్థానం చెప్పండి. నేను Uber తెరవడానికి సహాయపడతాను; బుకింగ్‌ను మీరు Uberలో పూర్తి చేస్తారు.',
'UNSUPPORTED': 'గమ్యస్థానం కనుగొని Uber తెరవడంలో మాత్రమే సహాయపడగలను. మీరు ఎక్కడికి వెళ్లాలనుకుంటున్నారు?',
'NO_PLACES': 'ఆ ప్రదేశం దొరకలేదు. దాని పేరు లేదా దగ్గరలోని గుర్తు చెప్పండి.',
'PROVIDER_UNAVAILABLE': 'ఈ అభ్యర్థన పూర్తి కాలేదు. దయచేసి మళ్లీ ప్రయత్నించండి.',
'PLEASE_REPEAT': 'మీ గమ్యస్థానం మళ్లీ చెప్పండి లేదా చూపిన ప్రదేశాన్ని ఎంచుకోండి.',
}}


def render(code, language, selected=None, candidates=()):
    place = f"{selected.name}, {selected.formatted_address}" if selected else ''
    choices = '; '.join(f'{i + 1}. {p.name}, {p.formatted_address}' for i, p in enumerate(candidates[:3]))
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
