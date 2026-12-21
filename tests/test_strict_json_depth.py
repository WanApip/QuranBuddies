import json

import pytest

from ai_engine.strict_json import (
    MAX_JSON_DEPTH,
    StrictJSONError,
    parse_strict_json_object,
)


def nested_arrays(count):

    return (
        '{"value":'
        + "[" * count
        + "0"
        + "]" * count
        + "}"
    )


def nested_objects(count):

    return (
        '{"value":' * count
        + "0"
        + "}" * count
    )


def test_depth_exactly_at_limit():

    text = nested_arrays(
        MAX_JSON_DEPTH - 1
    )

    result = parse_strict_json_object(text)

    assert isinstance(result, dict)


def test_depth_one_above_limit():

    text = nested_arrays(
        MAX_JSON_DEPTH
    )

    with pytest.raises(
        StrictJSONError,
        match="nesting depth",
    ):

        parse_strict_json_object(text)


def test_nested_objects_at_limit():

    text = nested_objects(
        MAX_JSON_DEPTH
    )

    assert isinstance(
        parse_strict_json_object(text),
        dict,
    )


def test_nested_objects_above_limit():

    text = nested_objects(
        MAX_JSON_DEPTH + 1
    )

    with pytest.raises(StrictJSONError):

        parse_strict_json_object(text)


@pytest.mark.parametrize(
    "answer",
    [
        "[" * 2000,
        "{" * 2000,
        "]" * 2000,
        '"' + "[" * 2000,
        "\\" + "{" * 2000,
    ],
)
def test_brackets_inside_strings_ignored(answer):

    text = json.dumps({
        "answer": answer
    })

    result = parse_strict_json_object(text)

    assert result["answer"] == answer


@pytest.mark.parametrize(
    "text",
    [
        '{"value":1e999}',
        '{"value":-1e999}',
    ],
)
def test_nonfinite_numeric_overflow_rejected(text):

    with pytest.raises(StrictJSONError):

        parse_strict_json_object(text)


def test_mismatched_container_rejected():

    with pytest.raises(StrictJSONError):

        parse_strict_json_object(
            '{"value":[1,2,3}}'
        )
