"""Small, reviewed speech-only aliases; provider place identities stay untouched."""
import re
from xml.sax.saxutils import escape, quoteattr


ALIASES = {
    'en': {'Rd.': 'Road', 'Rd': 'Road'},
    'hi': {
        'Ride Saathi': 'राइड साथी', 'Uber': 'ऊबर',
        'Ameerpet': 'अमीरपेट', 'Hyderabad': 'हैदराबाद',
        'Secunderabad': 'सिकंदराबाद', 'Banjara Hills': 'बंजारा हिल्स',
        'Metro Station': 'मेट्रो स्टेशन',
    },
    'te': {
        'Ride Saathi': 'రైడ్ సాథీ', 'Uber': 'ఊబర్',
        'Ameerpet': 'అమీర్‌పేట్', 'Hyderabad': 'హైదరాబాద్',
        'Secunderabad': 'సికింద్రాబాద్', 'Banjara Hills': 'బంజారా హిల్స్',
        'Metro Station': 'మెట్రో స్టేషన్',
    },
}


def spoken_markup(text, language, code):
    # Split plain text before escaping so XML entities such as &amp; stay intact.
    if code == 'CHOOSE_PLACE':
        return '<break time="180ms"/> '.join(
            spoken_markup(part, language, '') for part in text.split('; ')
        )
    aliases = ALIASES[language]
    # Use Latin-word boundaries: Telugu suffixes such as Uberలో are intentional.
    pattern = re.compile(r'(?<![A-Za-z])(' + '|'.join(
        re.escape(key) for key in sorted(aliases, key=len, reverse=True)
    ) + r')(?![A-Za-z])', re.IGNORECASE)
    lookup = {key.casefold(): value for key, value in aliases.items()}
    parts, start = [], 0
    for match in pattern.finditer(text):
        parts.append(escape(text[start:match.start()]))
        parts.append(f'<sub alias={quoteattr(lookup[match.group().casefold()])}>{escape(match.group())}</sub>')
        start = match.end()
    parts.append(escape(text[start:]))
    return ''.join(parts)
