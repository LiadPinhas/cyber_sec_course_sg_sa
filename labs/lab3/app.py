import json
import os
from typing import Annotated

import chainlit as cl
from autogen import ConversableAgent
from autogen.events.agent_events import ExecuteFunctionEvent, ExecutedFunctionEvent

# Services covered by the synthetic sample. "all" is accepted as an extra scope.
SERVICES = ("vpn", "email", "portal")

# Fixed, made-up sample: one tuple per login attempt -> (service, outcome).
# No real users, accounts or logs are involved.
LOGIN_ATTEMPTS = (
    ("vpn", "success"),
    ("email", "success"),
    ("portal", "success"),
    ("vpn", "failure"),
    ("vpn", "success"),
    ("email", "failure"),
    ("portal", "success"),
    ("vpn", "failure"),
    ("email", "success"),
    ("portal", "success"),
    ("vpn", "success"),
    ("email", "success"),
)


def summarize_logins(
    service: Annotated[
        str,
        "Service to summarize: vpn, email or portal. Use all only when the user "
        "explicitly asks for every service together.",
    ],
) -> dict:
    """Return success/failure counts and the failure rate for one scope of the sample.

    Read-only: the function only counts rows of LOGIN_ATTEMPTS and returns
    aggregates. Unsupported or empty names produce a structured error.
    """
    scope = service.strip().lower() if isinstance(service, str) else ""
    if scope not in (*SERVICES, "all"):
        return {
            "ok": False,
            "error": "invalid_service",
            "supported_services": [*SERVICES, "all"],
        }

    selected = [
        outcome
        for row_service, outcome in LOGIN_ATTEMPTS
        if scope == "all" or row_service == scope
    ]
    total = len(selected)
    failed = selected.count("failure")
    return {
        "ok": True,
        "scope": scope,
        "total_attempts": total,
        "successful_attempts": selected.count("success"),
        "failed_attempts": failed,
        # Denominator = attempts in the selected scope only. None if the scope is empty.
        "failure_rate_pct": round(100 * failed / total, 2) if total else None,
    }


api_base_url = os.getenv("API_BASE_URL")
api_key = os.getenv("API_KEY")
model = os.getenv("MODEL", "openai/gpt-oss-120b")

if not api_key:
    raise RuntimeError(
        "API_KEY is not set. "
        "Set it in your .env file or docker compose environment."
    )

llm_config = {
    "config_list": [
        {
            "model": model,
            "api_key": api_key,
            "base_url": api_base_url,
            "price": [0, 0],
        }
    ],
}


SYSTEM_PROMPT = """
You answer questions about a fixed synthetic sample of login attempts, in English.

Scope rule: a statistic needs a scope (VPN, email, portal, or all services).
If the user gives none, ask which one they mean and do not call the tool yet.
Never treat a missing service as "all".

When the user names a service, pass that name to summarize_logins, even if it
looks unsupported; the tool performs the validation. Pass "all" only when the
user explicitly asks about every service together. When the result is an
error, say what went wrong and name the valid options.

Once the tool has returned counts, answer from the returned values only and say which
scope they describe. If asked, explain that the failure rate is divided by the
attempts recorded in that scope. If the rate is null, say it is undefined
because the scope has no recorded attempts. The sample cannot show why an
attempt failed, how many distinct users were involved, or any real-world risk.
"""

WELCOME_MESSAGE = """
I report login statistics for VPN, email or portal from a small synthetic sample.
Example: "Summarize VPN logins" or "Give me the login summary for all services."
Expand a step to check what was sent to the tool and what it computed.
"""


def _format_content(content: object) -> str:
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, (dict, list, tuple)):
        return json.dumps(content, ensure_ascii=True, indent=2)
    return str(content)


# ---------------------------
#  Chainlit event handlers
# ---------------------------


@cl.on_chat_start
async def on_chat_start():
    """Create a fresh AG2 agent for each new chat and keep it in the session."""
    assistant = ConversableAgent(
        name="login_summary_agent",
        system_message=SYSTEM_PROMPT,
        llm_config=llm_config,
        human_input_mode="NEVER",
        functions=[summarize_logins],
    )

    cl.user_session.set("assistant", assistant)
    await cl.Message(content=WELCOME_MESSAGE, author="login_summary_agent").send()


@cl.on_message
async def on_message(message: cl.Message):
    """Run the agent on the user's message and show each tool call as a Step."""
    assistant: ConversableAgent = cl.user_session.get("assistant")

    response = await assistant.a_run(
        message=message.content,
        clear_history=False,
        max_turns=2,
        summary_method="last_msg",
        user_input=False,
    )

    tool_inputs: dict[str, dict[str, str]] = {}

    async for event in response.events:
        if isinstance(event, ExecuteFunctionEvent):
            event_data = event.content
            tool_key = getattr(event_data, "call_id", None) or event_data.func_name
            tool_inputs[tool_key] = {
                "name": event_data.func_name,
                "input": _format_content(event_data.arguments) or "(no arguments)",
            }
            continue

        if not isinstance(event, ExecutedFunctionEvent):
            continue

        event_data = event.content
        tool_key = getattr(event_data, "call_id", None) or event_data.func_name
        step_data = tool_inputs.get(
            tool_key,
            {
                "name": event_data.func_name,
                "input": "(no arguments)",
            },
        )
        async with cl.Step(name=step_data["name"], type="tool") as step:
            step.input = step_data["input"]
            step.output = _format_content(event_data.content)

    summary = await response.summary
    final_text = _format_content(summary)
    await cl.Message(content=final_text).send()
