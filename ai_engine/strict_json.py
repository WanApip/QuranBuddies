"""Strict JSON parsing for LLM response validation."""

import json
import math


MAX_JSON_LENGTH = 65536
MAX_JSON_DEPTH = 32


class StrictJSONError(ValueError):
    pass


def reject_duplicate_keys(pairs):

    result = {}

    for key, value in pairs:

        if key in result:

            raise StrictJSONError(
                "Duplicate JSON object key."
            )

        result[key] = value

    return result


def reject_nonstandard_constant(value):

    raise StrictJSONError(
        "Non-standard JSON constant."
    )


def parse_finite_float(value):

    number = float(value)

    if not math.isfinite(number):

        raise StrictJSONError(
            "Non-finite JSON number."
        )

    return number


def validate_json_depth(text):

    stack = []

    in_string = False
    escaped = False

    matching = {
        "}": "{",
        "]": "[",
    }

    for char in text:

        if in_string:

            if escaped:

                escaped = False

            elif char == "\\":

                escaped = True

            elif char == '"':

                in_string = False

            continue

        if char == '"':

            in_string = True

        elif char in "{[":

            stack.append(char)

            if len(stack) > MAX_JSON_DEPTH:

                raise StrictJSONError(
                    "JSON nesting depth exceeds limit."
                )

        elif char in "}]":

            if (
                not stack
                or stack[-1] != matching[char]
            ):

                raise StrictJSONError(
                    "Invalid JSON container structure."
                )

            stack.pop()

    if in_string or stack:

        raise StrictJSONError(
            "Incomplete JSON structure."
        )


def parse_strict_json_object(text):

    if not isinstance(text, str):

        raise StrictJSONError(
            "JSON response must be a string."
        )

    if not text.strip():

        raise StrictJSONError(
            "JSON response must not be empty."
        )

    if len(text) > MAX_JSON_LENGTH:

        raise StrictJSONError(
            "JSON response exceeds size limit."
        )

    validate_json_depth(text)

    try:

        parsed = json.loads(
            text,
            object_pairs_hook=reject_duplicate_keys,
            parse_constant=reject_nonstandard_constant,
            parse_float=parse_finite_float,
        )

    except StrictJSONError:

        raise

    except (
        json.JSONDecodeError,
        RecursionError,
        OverflowError,
        ValueError,
    ) as exc:

        raise StrictJSONError(
            "Invalid JSON response."
        ) from exc

    if not isinstance(parsed, dict):

        raise StrictJSONError(
            "Expected a JSON object."
        )

    return parsed
