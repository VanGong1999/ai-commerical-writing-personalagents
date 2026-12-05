"""Embedding responses are complete numeric batches, never chat envelopes."""
import math


class EmbeddingUnavailableError(ValueError):
    code = 'embedding_not_configured'


class EmbeddingResponseError(ValueError):
    code = 'invalid_embedding_response'


def parse_embedding_response(data, count):
    def invalid():
        raise EmbeddingResponseError('Embedding response must contain one finite, uniform vector per input with complete unique indices')
    if not isinstance(data, dict) or data.get('error'):
        invalid()
    business = data.get('base_resp')
    if isinstance(business, dict) and business.get('status_code', 0) not in (0, '0'):
        invalid()
    items = data.get('data')
    if not isinstance(items, list) or len(items) != count:
        invalid()
    vectors = {}
    dimension = None
    for item in items:
        if not isinstance(item, dict):
            invalid()
        index, values = item.get('index'), item.get('embedding')
        if type(index) is not int or index not in range(count) or index in vectors:
            invalid()
        if not isinstance(values, list) or not values:
            invalid()
        if dimension is not None and len(values) != dimension:
            invalid()
        dimension = len(values)
        try:
            if any(type(value) not in (int, float) or not math.isfinite(value) for value in values):
                invalid()
            vectors[index] = [float(value) for value in values]
        except OverflowError:
            invalid()
    return [vectors[index] for index in range(count)]
