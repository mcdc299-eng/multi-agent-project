"""Deterministic mock topic inference for conversation continuity."""

from __future__ import annotations

from app.providers.mock_providers import infer_conversation_topic


def test_infer_shopping_laptops_prior_laptop_which_should_i_pick() -> None:
    p = (
        "Conversation so far:\n"
        "User: best laptops under $2000\n"
        "\n"
        "Current user message:\n"
        "which should I pick?"
    )
    assert infer_conversation_topic(p) == "shopping_laptops"


def test_infer_shopping_laptops_prior_laptop_code_and_travel() -> None:
    p = (
        "Conversation so far:\n"
        "User: best laptops under $2000\n"
        "\n"
        "Current user message:\n"
        "I mostly code and travel; which should I pick?"
    )
    assert infer_conversation_topic(p) == "shopping_laptops"


def test_infer_shopping_laptops_unwrapped_initial_ask() -> None:
    assert infer_conversation_topic("best laptops under $2000") == "shopping_laptops"


def test_infer_software_meta_takes_priority_in_current_line() -> None:
    p = (
        "Conversation so far:\n"
        "User: best laptops under $2000\n"
        "\n"
        "Current user message:\n"
        "How do I run pytest for verify_backend?"
    )
    assert infer_conversation_topic(p) == "software_meta"
