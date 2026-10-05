from html.parser import HTMLParser


class CreditParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts, self.url = [], None

    def handle_data(self, data):
        self.parts.append(data)

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            url = dict(attrs).get("href", "")
            if url.startswith(("https://", "http://")):
                self.url = url


def html_credits(values):
    result = []
    for value in values:
        parser = CreditParser()
        parser.feed(value)
        result.append({"text": "".join(parser.parts), "url": parser.url})
    return result
