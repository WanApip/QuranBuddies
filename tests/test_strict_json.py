import pytest

from ai_engine.strict_json import (
    parse_strict_json_object,
    StrictJSONError,
    MAX_JSON_LENGTH,
)


@pytest.mark.parametrize(
    "text, expected",
    [
        ('{}', {}),
        ('{"status":"answered"}', {
            "status": "answered"
        }),
        ('{"items":[1,2,3]}', {
            "items": [1, 2, 3]
        }),
        ('{"answer":"Jawapan ujian."}', {
            "answer": "Jawapan ujian."
        }),
        ('{"value":null}', {
            "value": None
        }),
    ],
)
def test_valid_json_objects(text, expected):

    assert parse_strict_json_object(
        text
    ) == expected


@pytest.mark.parametrize(
    "text",
    [
        '{"status":"answered","status":"fallback"}',
        '{"nested":{"x":1,"x":2}}',
        '{"items":[{"x":1,"x":2}]}',
        '{"value":NaN}',
        '{"value":Infinity}',
        '{"value":-Infinity}',
        '{"answer":}',
        '{"answer":"test",}',
        '{"answer":"test"} extra',
        '```json\n{"answer":"test"}\n```',
        '[]',
        'null',
        '"text"',
        '42',
        '',
        '   ',
        None,
        123,
    ],
)
def test_invalid_json_rejected(text):

    with pytest.raises(StrictJSONError):

        parse_strict_json_object(text)


def test_oversized_json_rejected():

    with pytest.raises(StrictJSONError):

        parse_strict_json_object(
            '{"answer":"' +
            "x" * MAX_JSON_LENGTH +
            '"}'
        )


def test_excessive_nesting_rejected():

    text = (
        '{"nested":'
        + '[' * 2000
        + '0'
        + ']' * 2000
        + '}'
    )

    with pytest.raises(StrictJSONError):

        parse_strict_json_object(text)
