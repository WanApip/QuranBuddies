from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import pytest

from openai import (
    APIConnectionError,
    APITimeoutError,
    APIStatusError,
)

from ai_engine.llm_client import (
    LLMClient,
    LLMError,
)


MESSAGES = [
    {
        "role": "system",
        "content": "Return a JSON object."
    },
    {
        "role": "user",
        "content": "Synthetic test request."
    },
]


def sdk_response(
    content,
    finish_reason="stop",
    choices=True,
):

    choice = SimpleNamespace(
        message=SimpleNamespace(
            content=content
        ),
        finish_reason=finish_reason,
    )

    return SimpleNamespace(
        choices=[choice] if choices else [],
        usage=None,
        model="synthetic-model",
        id="synthetic-request",
    )


def make_client(response=None, error=None):

    sdk = Mock()

    create = sdk.chat.completions.create

    if error is not None:
        create.side_effect = error
    else:
        create.return_value = response

    client = LLMClient(
        config={
            "model": "synthetic-model",
            "thinking": False,
            "max_tokens": 128,
        },
        sdk_client=sdk,
    )

    return client, create


def test_valid_json_generation():

    client, create = make_client(
        sdk_response(
            '{"status":"answered","answer":"Test",'
            '"citations":["TEST-SOURCE"]}'
        )
    )

    result = client.generate(
        MESSAGES,
        json_mode=True,
    )

    assert result["complete"] is True
    assert result["json_valid"] is True
    assert result["parsed_json"]["answer"] == "Test"

    create.assert_called_once()

    payload = create.call_args.kwargs

    assert payload["response_format"] == {
        "type": "json_object"
    }

    assert payload["stream"] is False


@pytest.mark.parametrize(
    "text",
    [
        '{"x":1,"x":2}',
        '{"nested":{"x":1,"x":2}}',
        '{"x":NaN}',
        '{"x":Infinity}',
        '{"x":-Infinity}',
        '[]',
        'null',
        '{"x":}',
        '{"x":1} trailing',
    ],
)
def test_invalid_json_generation(text):

    client, _ = make_client(
        sdk_response(text)
    )

    result = client.generate(
        MESSAGES,
        json_mode=True,
    )

    assert result["json_valid"] is False
    assert result["parsed_json"] is None


@pytest.mark.parametrize(
    "finish_reason",
    [
        "length",
        "content_filter",
        "tool_calls",
    ],
)
def test_incomplete_generation(finish_reason):

    client, _ = make_client(
        sdk_response(
            '{"answer":"Test"}',
            finish_reason=finish_reason,
        )
    )

    result = client.generate(
        MESSAGES,
        json_mode=True,
    )

    assert result["complete"] is False

    assert result["truncated"] == (
        finish_reason == "length"
    )


@pytest.mark.parametrize(
    "content",
    [
        None,
        "",
        "   ",
    ],
)
def test_empty_generation(content):

    client, _ = make_client(
        sdk_response(content)
    )

    result = client.generate(
        MESSAGES,
        json_mode=True,
    )

    assert result["complete"] is False
    assert result["json_valid"] is False


def test_missing_choices():

    client, _ = make_client(
        sdk_response(
            None,
            choices=False,
        )
    )

    with pytest.raises(
        LLMError,
        match="no choices",
    ):

        client.generate(
            MESSAGES,
            json_mode=True,
        )


@pytest.mark.parametrize(
    "content",
    [
        123,
        ["invalid"],
        {"invalid": True},
    ],
)
def test_invalid_content_type(content):

    client, _ = make_client(
        sdk_response(content)
    )

    with pytest.raises(LLMError):

        client.generate(
            MESSAGES,
            json_mode=True,
        )


def test_plain_text_generation_retained():

    client, _ = make_client(
        sdk_response(
            "Synthetic plain text."
        )
    )

    result = client.generate(
        MESSAGES,
        json_mode=False,
    )

    assert result["complete"] is True
    assert result["json_valid"] is None
    assert result["answer"] == (
        "Synthetic plain text."
    )


def provider_error(kind):

    request = httpx.Request(
        "POST",
        "https://example.invalid/chat",
    )

    if kind == "connection":

        return APIConnectionError(
            message="PRIVATE_PROVIDER_DETAIL",
            request=request,
        )

    if kind == "timeout":

        return APITimeoutError(
            request=request
        )

    response = httpx.Response(
        kind,
        request=request,
    )

    return APIStatusError(
        "PRIVATE_PROVIDER_DETAIL",
        response=response,
        body=None,
    )


@pytest.mark.parametrize(
    "kind",
    [
        "connection",
        "timeout",
        401,
        429,
        500,
        503,
    ],
)
def test_provider_errors_sanitized(kind):

    client, create = make_client(
        error=provider_error(kind)
    )

    with pytest.raises(LLMError) as captured:

        client.generate(
            MESSAGES,
            json_mode=True,
        )

    assert "PRIVATE_PROVIDER_DETAIL" not in (
        str(captured.value)
    )

    create.assert_called_once()
