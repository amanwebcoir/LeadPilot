"""
Groq-primary LangChain client wrapper with Pydantic structured-output validation.

Uses `langchain_groq.ChatGroq` when installed, and falls back gracefully to the
existing `backend.services.ai()` Groq integration so tests and runtime always work.
Never replaces Groq with another provider. Never logs or exposes API keys.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Callable, Type, TypeVar

from pydantic import BaseModel, ValidationError

from backend.ai.output_schemas import (
    EmailDraftOutput,
    FollowUpRecommendationOutput,
    LeadIntelligenceOutput,
    ReplyClassificationOutput,
)
from backend.ai.prompts import (
    EMAIL_SYSTEM,
    EMAIL_USER,
    FOLLOWUP_SYSTEM,
    FOLLOWUP_USER,
    INTELLIGENCE_SYSTEM,
    INTELLIGENCE_USER,
    REPLY_SYSTEM,
    REPLY_USER,
    build_prompt,
)

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)

DEFAULT_GROQ_MODEL = "openai/gpt-oss-20b"


def get_groq_model_name() -> str:
    return (os.getenv("GROQ_MODEL") or DEFAULT_GROQ_MODEL).strip()


def _extract_json_object(raw: str) -> dict:
    """Extract the first JSON object from a model response string."""
    cleaned = (raw or "").strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.IGNORECASE).strip()
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not match:
        raise ValueError("Model response did not contain a JSON object.")
    return json.loads(match.group(0))


def _default_groq_invoke(system: str, prompt: str) -> tuple[bool, str]:
    """Invoke Groq using LangChain ChatGroq if available, else backend.services.ai."""
    api_key = (os.getenv("GROQ_API_KEY") or "").strip()
    model = get_groq_model_name()
    if api_key:
        try:
            from langchain_core.messages import HumanMessage, SystemMessage  # type: ignore
            from langchain_groq import ChatGroq  # type: ignore

            llm = ChatGroq(api_key=api_key, model=model, temperature=0.3, timeout=30)
            resp = llm.invoke([SystemMessage(content=system), HumanMessage(content=prompt)])
            content = str(getattr(resp, "content", "") or "").strip()
            if content:
                return True, content
        except ImportError:
            pass
        except Exception as exc:
            safe_msg = str(exc).replace(api_key, "[REDACTED]")
            logger.warning("ChatGroq call failed (%s); falling back to Groq SDK wrapper.", type(exc).__name__)
            return False, f"AI request failed: {safe_msg}"

    from backend.services import ai as legacy_ai

    return legacy_ai(prompt=prompt, system=system)


def invoke_structured(
    schema: Type[T],
    system: str,
    prompt: str,
    invoker: Callable[[str, str], tuple[bool, str]] | None = None,
) -> tuple[bool, T | None, str]:
    """Invoke Groq and validate output against a Pydantic schema."""
    call = invoker or _default_groq_invoke
    try:
        ok, raw = call(system, prompt)
    except Exception as exc:
        return False, None, f"AI request failed: {type(exc).__name__}"

    if not ok:
        return False, None, raw or "AI request failed."

    try:
        data = _extract_json_object(raw)
        parsed = schema.model_validate(data)
        return True, parsed, ""
    except (json.JSONDecodeError, ValueError, ValidationError) as exc:
        return False, None, f"Invalid structured AI output: {exc}"


def analyze_lead_intelligence(
    business_name: str,
    category: str,
    website: str,
    facts: str,
    invoker: Callable[[str, str], tuple[bool, str]] | None = None,
) -> tuple[bool, LeadIntelligenceOutput | None, str]:
    system, prompt = build_prompt(
        INTELLIGENCE_SYSTEM,
        INTELLIGENCE_USER,
        business_name=business_name,
        category=category or "Local business",
        website=website,
        facts=facts,
    )
    return invoke_structured(LeadIntelligenceOutput, system, prompt, invoker=invoker)


def generate_email_draft_structured(
    business_name: str,
    category: str,
    website: str,
    pain_points: str,
    recommendations: str,
    invoker: Callable[[str, str], tuple[bool, str]] | None = None,
) -> tuple[bool, EmailDraftOutput | None, str]:
    system, prompt = build_prompt(
        EMAIL_SYSTEM,
        EMAIL_USER,
        business_name=business_name,
        category=category or "Local business",
        website=website or "Unavailable",
        pain_points=pain_points or "Not yet analyzed",
        recommendations=recommendations or "General digital growth",
    )
    return invoke_structured(EmailDraftOutput, system, prompt, invoker=invoker)


def classify_reply(
    subject: str,
    sender_email: str,
    body: str,
    invoker: Callable[[str, str], tuple[bool, str]] | None = None,
) -> tuple[bool, ReplyClassificationOutput | None, str]:
    system, prompt = build_prompt(
        REPLY_SYSTEM,
        REPLY_USER,
        subject=subject or "(No subject)",
        sender_email=sender_email or "unknown",
        body=(body or "")[:3000],
    )
    return invoke_structured(ReplyClassificationOutput, system, prompt, invoker=invoker)


def generate_followup_copy(
    business_name: str,
    previous_subject: str,
    sequence_number: int,
    delay_days: int,
    invoker: Callable[[str, str], tuple[bool, str]] | None = None,
) -> tuple[bool, FollowUpRecommendationOutput | None, str]:
    system, prompt = build_prompt(
        FOLLOWUP_SYSTEM,
        FOLLOWUP_USER,
        business_name=business_name,
        previous_subject=previous_subject or "Quick follow-up",
        sequence_number=sequence_number,
        delay_days=delay_days,
    )
    return invoke_structured(FollowUpRecommendationOutput, system, prompt, invoker=invoker)
