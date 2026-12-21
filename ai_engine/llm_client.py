
import json
import time

from datetime import datetime, timezone

from openai import OpenAI, APIError

if __package__:
    from .llm_config import (
        get_llm_config,
        get_api_key
    )
else:
    from llm_config import (
        get_llm_config,
        get_api_key
    )


if __package__:
    from .strict_json import (
        parse_strict_json_object,
        StrictJSONError,
    )
else:
    from strict_json import (
        parse_strict_json_object,
        StrictJSONError,
    )


class LLMError(RuntimeError):
    pass


def estimate_cost(usage, config):

    if usage is None:
        return {
            "input_tokens": None,
            "output_tokens": None,
            "total_tokens": None,
            "cache_hit_tokens": None,
            "cache_miss_tokens": None,
            "estimated_cost_min_usd": None,
            "estimated_cost_max_usd": None
        }

    input_tokens = usage.get("prompt_tokens")
    output_tokens = usage.get("completion_tokens")

    hit = usage.get("prompt_cache_hit_tokens")
    miss = usage.get("prompt_cache_miss_tokens")

    result = {
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": usage.get("total_tokens"),
        "cache_hit_tokens": hit,
        "cache_miss_tokens": miss,
        "estimated_cost_min_usd": None,
        "estimated_cost_max_usd": None
    }

    if input_tokens is None or output_tokens is None:
        return result

    if hit is None:
        details = usage.get(
            "prompt_tokens_details"
        ) or {}

        hit = details.get("cached_tokens")

    if hit is not None and miss is None:
        miss = input_tokens - hit

    known_cache = (
        hit is not None
        and miss is not None
        and hit >= 0
        and miss >= 0
        and hit + miss == input_tokens
    )

    prices = config["prices_per_million_tokens"]

    def calculate(rate, cached, uncached):

        return (
            cached * rate["cache_hit"]
            + uncached * rate["cache_miss"]
            + output_tokens * rate["output"]
        ) / 1_000_000

    if known_cache:

        result["cache_hit_tokens"] = hit
        result["cache_miss_tokens"] = miss

        low = calculate(
            prices["off_peak"], hit, miss
        )

        high = calculate(
            prices["peak"], hit, miss
        )

    else:

        # Unknown cache breakdown:
        # report a conservative price range.
        low = calculate(
            prices["off_peak"],
            input_tokens,
            0
        )

        high = calculate(
            prices["peak"],
            0,
            input_tokens
        )

    result["estimated_cost_min_usd"] = low
    result["estimated_cost_max_usd"] = high

    return result


class LLMClient:

    def __init__(self, config=None, sdk_client=None):

        self.config = get_llm_config()

        if config:
            self.config.update(config)

        self.model = self.config["model"]

        if sdk_client is not None:

            # Allows testing without a real API call.
            self.client = sdk_client

        else:

            self.client = OpenAI(
                api_key=get_api_key(),
                base_url=self.config["base_url"],
                timeout=self.config["timeout_seconds"],
                max_retries=self.config["max_retries"]
            )

    def health_check(self):

        try:

            response = self.client.models.list()

        except APIError as error:

            status = getattr(
                error, "status_code", None
            )

            raise LLMError(
                f"DeepSeek connection failed. "
                f"HTTP status: {status}. "
                f"Error type: {type(error).__name__}"
            ) from error

        available_models = [
            item.id for item in response.data
        ]

        return {
            "connected": True,
            "provider": "deepseek",
            "model": self.model,
            "model_available":
                self.model in available_models,
            "available_models":
                available_models,
            "model_version_reference":
                self.config["model_version_reference"]
        }

    def generate(self, messages, json_mode=False):

        if not isinstance(messages, list):
            raise TypeError(
                "Messages must be a list."
            )

        if not messages:
            raise ValueError(
                "Messages cannot be empty."
            )

        for message in messages:

            if not isinstance(message, dict):
                raise ValueError(
                    "Each message must be a dictionary."
                )

            if message.get("role") not in {
                "system", "user", "assistant"
            }:

                raise ValueError(
                    "Invalid message role."
                )

            content = message.get("content")

            if (
                not isinstance(content, str)
                or not content.strip()
            ):

                raise ValueError(
                    "Message content cannot be empty."
                )

        if json_mode:

            combined = " ".join(
                item["content"]
                for item in messages
            )

            if "json" not in combined.lower():

                raise ValueError(
                    "JSON mode requires an explicit "
                    "JSON instruction in the prompt."
                )

        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "max_tokens": self.config["max_tokens"],

            "extra_body": {
                "thinking": {
                    "type": (
                        "enabled"
                        if self.config["thinking"]
                        else "disabled"
                    )
                }
            }
        }

        if json_mode:

            payload["response_format"] = {
                "type": "json_object"
            }

        started_at = datetime.now(
            timezone.utc
        ).isoformat()

        start = time.perf_counter()

        try:

            response = (
                self.client.chat.completions.create(
                    **payload
                )
            )

        except APIError as error:

            status = getattr(
                error, "status_code", None
            )

            raise LLMError(
                f"DeepSeek generation failed. "
                f"HTTP status: {status}. "
                f"Error type: {type(error).__name__}"
            ) from error

        processing_ms = (
            time.perf_counter() - start
        ) * 1000

        if not response.choices:

            raise LLMError(
                "DeepSeek returned no choices."
            )

        choice = response.choices[0]

        content = getattr(
            getattr(choice, "message", None),
            "content",
            None,
        )

        if content is not None and not isinstance(
            content, str
        ):

            raise LLMError(
                "DeepSeek returned invalid response content."
            )

        answer = (content or "").strip()

        finish_reason = choice.finish_reason

        usage = (
            response.usage.model_dump()
            if response.usage is not None
            else None
        )

        token_metrics = estimate_cost(
            usage,
            self.config
        )

        result = {
            "provider": "deepseek",
            "model": response.model,
            "requested_model": self.model,
            "request_id": response.id,
            "started_at_utc": started_at,
            "answer": answer,
            "processing_ms": processing_ms,
            "finish_reason": finish_reason,
            "truncated": finish_reason == "length",
            "complete": (
                finish_reason == "stop"
                and bool(answer)
            ),
            **token_metrics
        }

        result["parsed_json"] = None
        result["json_valid"] = None

        if json_mode:

            try:

                parsed = parse_strict_json_object(
                    answer
                )

                result["json_valid"] = True
                result["parsed_json"] = parsed

            except StrictJSONError:

                result["json_valid"] = False
                result["parsed_json"] = None

        return result
