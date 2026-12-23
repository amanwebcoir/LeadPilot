"""Prompt templates for LeadPilot's LangChain Groq pipelines."""

try:
    from langchain_core.prompts import ChatPromptTemplate  # type: ignore

    _HAS_LANGCHAIN_CORE = True
except ImportError:
    ChatPromptTemplate = None  # type: ignore
    _HAS_LANGCHAIN_CORE = False


INTELLIGENCE_SYSTEM = (
    "You are a practical B2B growth analyst. Output valid JSON only, no markdown fences. "
    "Never fabricate business facts. Clearly rely only on the provided verified facts."
)

INTELLIGENCE_USER = (
    "Business: {business_name}\n"
    "Category: {category}\n"
    "Website: {website}\n"
    "Verified Audit Facts:\n{facts}\n\n"
    "Return JSON with keys: business_summary, industry, business_needs (list), "
    "pain_points (list), sales_opportunities (list), recommendations (list), "
    "outreach_angle (string), confidence_score (0-100)."
)

EMAIL_SYSTEM = (
    "You write concise, honest, personalized B2B outreach emails. "
    "Never fabricate facts or guarantees. Output valid JSON only."
)

EMAIL_USER = (
    "Business: {business_name}\n"
    "Category: {category}\n"
    "Website: {website}\n"
    "Pain Points: {pain_points}\n"
    "Recommendations: {recommendations}\n\n"
    "Return JSON with keys: subject, body, call_to_action, context_used."
)

REPLY_SYSTEM = (
    "You classify incoming B2B email replies. Output valid JSON only. "
    "Allowed categories: Interested, Not Interested, Positive, Negative, "
    "Meeting Requested, Out of Office, Unclear."
)

REPLY_USER = (
    "Subject: {subject}\n"
    "From: {sender_email}\n"
    "Body:\n{body}\n\n"
    "Return JSON with keys: category, confidence (0-100), summary, "
    "recommended_action, should_cancel_followup (bool)."
)

FOLLOWUP_SYSTEM = (
    "You write polite, brief B2B follow-up emails. Never fabricate facts. "
    "Output valid JSON only."
)

FOLLOWUP_USER = (
    "Business: {business_name}\n"
    "Previous Subject: {previous_subject}\n"
    "Follow-up #: {sequence_number}\n"
    "Delay Days: {delay_days}\n\n"
    "Return JSON with keys: should_send (bool), subject, body, reason."
)


def build_prompt(system_template: str, user_template: str, **kwargs) -> tuple[str, str]:
    """Format a prompt using LangChain ChatPromptTemplate when available."""
    if _HAS_LANGCHAIN_CORE and ChatPromptTemplate is not None:
        tpl = ChatPromptTemplate.from_messages([
            ("system", system_template),
            ("user", user_template),
        ])
        messages = tpl.format_messages(**kwargs)
        return str(messages[0].content), str(messages[1].content)
    return system_template, user_template.format(**kwargs)
