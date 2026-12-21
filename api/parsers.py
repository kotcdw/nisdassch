"""Request parsers for the API.

Every JSON endpoint here expects an object such as {"email": ...}. A body
that is valid JSON but not an object ("text", 42, [1, 2]) used to reach the
views, where request.data.get(...) crashed with a 500 Server Error. It is
now refused up front with a 400 that says what is wrong.
"""
from rest_framework.exceptions import ParseError
from rest_framework.parsers import JSONParser


class ObjectJSONParser(JSONParser):
    def parse(self, stream, media_type=None, parser_context=None):
        data = super().parse(stream, media_type, parser_context)
        if not isinstance(data, dict):
            raise ParseError('The request body must be a JSON object, such as {"name": "value"}.')
        return data
