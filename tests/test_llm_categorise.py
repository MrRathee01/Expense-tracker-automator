import json

import pandas as pd
import pytest

from categorise import CATEGORIES
from llm_categorise import (
    LLMConfigurationError,
    LLMRequestError,
    categorise_with_llm,
    parse_reply,
    settings_from_mapping,
)


def rule_frame() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "vendor": "Unlisted Shop",
                "description": "miscellaneous purchase",
                "category": "Other",
                "confidence": 0.55,
                "reason": "no clear vendor or description match",
                "model": "keyword-rule-v1",
            },
            {
                "vendor": "Unlisted Shop",
                "description": "miscellaneous purchase",
                "category": "Other",
                "confidence": 0.55,
                "reason": "no clear vendor or description match",
                "model": "keyword-rule-v1",
            },
            {
                "vendor": "Microsoft",
                "description": "annual subscription",
                "category": "Software",
                "confidence": 0.99,
                "reason": "known vendor rule",
                "model": "vendor-rule-v1",
            },
        ]
    )


def test_llm_categorises_unique_low_confidence_pairs_only():
    prompts = []

    def complete(prompt: str) -> str:
        prompts.append(prompt)
        items = json.loads(prompt.split("Expenses:\n", maxsplit=1)[1])
        return json.dumps(
            [
                {
                    "id": item["id"],
                    "category": "Office Supplies",
                    "confidence": 0.91,
                    "reason": "description suggests supplies",
                }
                for item in items
            ]
        )

    result, stats = categorise_with_llm(
        rule_frame(),
        complete=complete,
        model="test-model",
    )

    assert len(prompts) == 1
    sent_items = json.loads(prompts[0].split("Expenses:\n", maxsplit=1)[1])
    assert len(sent_items) == 1
    assert result["category"].tolist() == [
        "Office Supplies",
        "Office Supplies",
        "Software",
    ]
    assert result["source"].tolist() == ["llm", "llm", "rules"]
    assert result["rule_category"].tolist() == ["Other", "Other", "Software"]
    assert result["rule_confidence"].tolist() == [0.55, 0.55, 0.99]
    assert result["model"].tolist() == [
        "test-model",
        "test-model",
        "vendor-rule-v1",
    ]
    assert stats["unique_pairs"] == 1
    assert stats["rows_updated"] == 2
    assert stats["rows_still_low_confidence"] == 0


def test_malformed_reply_leaves_rule_result_for_review():
    result, stats = categorise_with_llm(
        rule_frame().iloc[:1],
        complete=lambda prompt: "not json",
    )

    assert result.loc[0, "category"] == "Other"
    assert result.loc[0, "source"] == "rules"
    assert stats["unresolved_pairs"] == 1
    assert stats["malformed_items"] == 1


def test_provider_failure_is_reported_without_replacing_rule_result():
    def fail(prompt: str) -> str:
        raise LLMRequestError("Provider unavailable.")

    result, stats = categorise_with_llm(rule_frame().iloc[:1], complete=fail)

    assert result.loc[0, "category"] == "Other"
    assert stats["failed_batches"] == ["Provider unavailable."]
    assert stats["unresolved_pairs"] == 1


def test_pair_limit_leaves_capped_rows_on_rule_result():
    result, stats = categorise_with_llm(
        rule_frame(),
        complete=lambda prompt: "[]",
        max_unique=0,
    )

    assert result["category"].tolist() == ["Other", "Other", "Software"]
    assert stats["pairs_sent"] == 0
    assert stats["pairs_capped"] == 1


def test_manual_label_column_is_never_sent_to_the_provider():
    frame = rule_frame().iloc[:1].copy()
    frame["manual_category"] = "PRIVATE_LABEL_SENTINEL"
    captured = []

    def complete(prompt: str) -> str:
        captured.append(prompt)
        return "[]"

    categorise_with_llm(frame, complete=complete)

    assert "PRIVATE_LABEL_SENTINEL" not in captured[0]
    sent = json.loads(captured[0].split("Expenses:\n", maxsplit=1)[1])
    assert set(sent[0]) == {"id", "vendor", "description"}


def test_parser_rejects_unknown_categories_ids_and_invalid_confidence():
    parsed, invalid = parse_reply(
        json.dumps(
            [
                {"id": 0, "category": CATEGORIES[0], "confidence": 0.8, "reason": "valid"},
                {"id": 1, "category": "Not a category", "confidence": 0.8, "reason": "bad"},
                {"id": 2, "category": CATEGORIES[0], "confidence": 1.2, "reason": "bad"},
                {"id": 7, "category": CATEGORIES[0], "confidence": 0.8, "reason": "bad id"},
            ]
        ),
        {0, 1, 2},
    )

    assert set(parsed) == {0}
    assert invalid == 3


def test_settings_require_key_and_model_and_allow_optional_base_url():
    with pytest.raises(LLMConfigurationError):
        settings_from_mapping({"LLM_API_KEY": None})

    assert settings_from_mapping(
        {
            "LLM_API_KEY": "test-key",
            "LLM_MODEL": "test-model",
            "LLM_BASE_URL": "https://provider.invalid/v1",
        }
    ) == {
        "api_key": "test-key",
        "model": "test-model",
        "base_url": "https://provider.invalid/v1",
    }


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"batch_size": 0}, "batch size"),
        ({"max_unique": -1}, "unique-pair limit"),
        ({"threshold": 1.1}, "threshold"),
    ],
)
def test_invalid_categorisation_settings_are_rejected(kwargs, message):
    with pytest.raises(ValueError, match=message):
        categorise_with_llm(rule_frame(), complete=lambda prompt: "[]", **kwargs)
