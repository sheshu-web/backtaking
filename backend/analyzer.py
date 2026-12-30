from __future__ import annotations

import asyncio
import json
import random
import os
from typing import Optional

from google import genai
from google.genai import types
from google.genai.errors import APIError
from pydantic import ValidationError

from .schemas import BlueprintPayload
from .scraper import ScrapedPage

DEFAULT_MODEL = "gemini-3.5-flash-lite"
DEFAULT_FALLBACK_MODEL = "gemini-3.8-flash"
TRANSIENT_STATUS_CODES = {500, 502, 503, 504}


def get_fallback_model_name() -> str:
    return os.getenv("GEMINI_FALLBACK_MODEL") or DEFAULT_FALLBACK_MODEL


def _is_transient_error(exc: Exception) -> bool:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    msg = str(exc).upper()
    if code in (400, 401, 403, 404, 429) or "API_KEY_INVALID" in msg or "RESOURCE_EXHAUSTED" in msg:
        return False
    if code in TRANSIENT_STATUS_CODES:
        return True
    markers = ("500", "502", "503", "504", "UNAVAILABLE", "TIMEOUT", "TIMED OUT", "CONNECTION", "CONNECTERROR", "READERROR", "NETWORK")
    return any(marker in msg for marker in markers) or isinstance(exc, (TimeoutError, ConnectionError))


async def _generate_with_retry(client, contents, config):
    primary = get_model_name()
    fallback = get_fallback_model_name()
    plan = [(primary, 3)]
    if fallback and fallback != primary:
        plan.append((fallback, 2))
    delay = 0.5
    last_exc = None
    total = sum(attempts for _, attempts in plan)
    done = 0
    for model_name, attempts in plan:
        for _ in range(attempts):
            done += 1
            try:
                response = await client.aio.models.generate_content(model=model_name, contents=contents, config=config)
                return response, model_name
            except Exception as exc:
                if not _is_transient_error(exc):
                    raise
                last_exc = exc
                if done < total:
                    await asyncio.sleep(min(delay, 4.0) + random.uniform(0, 0.25))
                    delay = min(delay * 2, 4.0)
    raise AnalyzerError("Gemini is temporarily unavailable after retries on the primary and fallback models. Please try again shortly.", status_code=503) from last_exc

SYSTEM_INSTRUCTION = """You are a senior software architect creating practical, grounded build blueprints.
Your job is to "backtrack" a web application or product description into an actionable, step-by-step build plan using STRICTLY free and open-source technologies.

Rules you must follow:
1. Recommend ONLY free and open-source technologies (MIT, Apache-2.0, BSD, GPL, PostgreSQL, SQLite, etc.). If a hosting platform is listed, use genuinely open-source self-hostable tools or clearly note the free open-source path (e.g., Docker + Caddy on your own machine/VPS, Coolify, or GitHub Pages / Cloudflare Pages for static builds). Never recommend paid-only SaaS products (no Auth0, Clerk, Stripe-only proprietary replacements, paid managed-only DBs).
2. `app_name`: Concise product or clone name inferred from the input.
3. `summary`: Exactly 2 clear, plain-English sentences explaining what the app does and who uses it. Zero marketing hype.
4. `core_features`: Include 6 to 10 concrete, buildable features. Set `complexity` to exactly one of: "Low", "Medium", or "High".
5. `free_stack`: Include EXACTLY 5 items, one for each layer in this order: "Frontend", "Backend", "Database", "Auth", "Hosting". In `why_free`, cite the open-source license and why it costs $0 to build and self-host. In `alternative`, name a strong open-source alternative.
6. `folder_structure`: Provide a clean plain-text ASCII tree using `├──`, `└──`, and `│` connectors. Keep it realistic and well-organized (roughly 18–35 lines). Put a root folder name ending with `/` on the first line.
7. `build_steps`: Provide 6 to 9 ordered steps (`step_number` starting at 1) from initializing the repository to running locally and deploying. Include practical, copy-pasteable `terminal_commands` matching the exact stack you chose (use OS-agnostic or clearly labeled commands).
8. `readme_markdown`: Write a complete, clean, ready-to-use `README.md` (overview, stack table, folder layout, local setup instructions, environment variables, and run commands). Do not include placeholder lorem ipsum.
9. `cost_comparison`: Give a `free_stack_score` (0-100) for how completely the free stack replaces paid services. Estimate `original_estimated_monthly_cost_usd` (typical paid SaaS/hosting at small scale), `free_version_monthly_cost_usd` (usually 0), and `estimated_monthly_savings_usd` (= original - free, never negative). Add `cost_notes` saying this is a rough estimate, not a quote, plus `assumptions`.
10. `database_schema`: List core `tables` (name, purpose, columns with name/type/constraints), plain-English `relationships`, and `mermaid_er_diagram` as valid Mermaid `erDiagram` source without markdown fences.
11. `api_routes`: List the core REST routes for the MVP with method, path, purpose, `auth_required`, and short request/response summaries.
12. `difficulty`: Set `level` to exactly "Easy", "Medium", or "Hard", a `score` from 1-10, a `reason` naming the hardest parts, and an `estimated_time` for a solo developer MVP.
13. `security_legal`: Include a clear `warning` to build an original inspired-by version and not copy code, branding, logos, text, images, or other protected material, and not bypass access controls, paywalls, or terms. Add practical `security_checklist` and `legal_checklist` items.
14. `agent_prompt`: Write complete copy-paste `antigravity_prompt` and `cursor_prompt` that tell the AI IDE to build only the MVP from this blueprint (features, free stack, folder structure, database schema, API routes, build steps), use original branding/content, and report how to run and test it.
15. Return strictly valid JSON matching the requested schema. No markdown fences around the JSON."""


class AnalyzerError(Exception):
    """Raised when Gemini analysis fails or is misconfigured."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


PLACEHOLDER_KEYS = {"your_gemini_api_key_here", "REPLACE_ME", "YOUR_API_KEY"}


def get_api_key() -> str:
    value = os.getenv("GEMINI_API_KEY", "").strip()
    if not value or value in PLACEHOLDER_KEYS:
        return ""
    return value


def get_model_name() -> str:
    return os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL


def build_prompt_from_url(page: ScrapedPage) -> str:
    headings_block = "\n".join(f"- {h}" for h in page.headings) if page.headings else "- (none extracted)"
    clues_block = ", ".join(page.tech_clues) if page.tech_clues else "None detected"
    return (
        "Analyze the following website extracted from its public HTML and backtrack it "
        "into a practical free and open-source build blueprint.\n\n"
        f"URL: {page.url}\n"
        f"Title: {page.title or '(none)'}\n"
        f"Meta Description: {page.meta_description or '(none)'}\n"
        f"Detected Tech Clues: {clues_block}\n\n"
        "Page Headings:\n"
        f"{headings_block}\n\n"
        "Visible Page Text (truncated):\n"
        f"{page.visible_text or '(minimal visible text)'}\n"
    )


def build_prompt_from_text(description: str) -> str:
    return (
        "Analyze the following application description and backtrack it into a practical "
        "free and open-source build blueprint.\n\n"
        "Application Description:\n"
        f"{description.strip()}\n"
    )


def _normalize_blueprint(blueprint: BlueprintPayload) -> BlueprintPayload:
    # Ensure step numbering is strictly 1..N in order
    for idx, step in enumerate(blueprint.build_steps, start=1):
        step.step_number = idx

    # Ensure free_stack follows canonical layer order
    layer_order = {"Frontend": 0, "Backend": 1, "Database": 2, "Auth": 3, "Hosting": 4}
    blueprint.free_stack.sort(key=lambda item: layer_order.get(item.layer, 99))

    # Strip any accidental outer code fences on folder_structure
    tree = blueprint.folder_structure.strip()
    if tree.startswith("```"):
        lines = tree.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        tree = "\n".join(lines).strip()
    blueprint.folder_structure = tree

    # Cost comparison: keep savings consistent and non-negative
    cost = blueprint.cost_comparison
    cost.free_stack_score = max(0, min(100, cost.free_stack_score))
    cost.estimated_monthly_savings_usd = max(
        0.0,
        round(cost.original_estimated_monthly_cost_usd - cost.free_version_monthly_cost_usd, 2),
    )
    if not cost.cost_notes:
        cost.cost_notes = "Rough small-scale estimate only, not a quote. Actual costs vary with usage and hosting."

    # Difficulty score stays in range
    blueprint.difficulty.score = max(1, min(10, blueprint.difficulty.score))

    # Mermaid ER diagram fallback built from tables when the model omits it
    schema = blueprint.database_schema
    diagram = (schema.mermaid_er_diagram or "").strip()
    if diagram.startswith("```"):
        lines = diagram.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        diagram = "\n".join(lines).strip()
    if not diagram and schema.tables:
        lines = ["erDiagram"]
        for table in schema.tables:
            lines.append(f"    {table.name} {{")
            for column in table.columns:
                col_type = (column.type or "text").split()[0]
                lines.append(f"        {col_type} {column.name}")
            lines.append("    }")
        diagram = "\n".join(lines)
    schema.mermaid_er_diagram = diagram

    # Agent prompt fallback so export always works
    if not blueprint.agent_prompt.antigravity_prompt.strip():
        blueprint.agent_prompt.antigravity_prompt = _fallback_agent_prompt(blueprint, "Google Antigravity")
    if not blueprint.agent_prompt.cursor_prompt.strip():
        blueprint.agent_prompt.cursor_prompt = _fallback_agent_prompt(blueprint, "Cursor")

    return blueprint


def _fallback_agent_prompt(blueprint: BlueprintPayload, tool_name: str) -> str:
    features = "\n".join(f"- {f.name}: {f.description}" for f in blueprint.core_features)
    stack = "\n".join(
        f"- {s.layer}: {s.recommended_tool} (alternative: {s.alternative})"
        for s in blueprint.free_stack
    )
    routes = "\n".join(f"- {r.method} {r.path} — {r.purpose}" for r in blueprint.api_routes)
    tables = "\n".join(f"- {t.name}: {t.purpose}" for t in blueprint.database_schema.tables)
    steps = "\n".join(f"{s.step_number}. {s.title}: {s.details}" for s in blueprint.build_steps)
    return (
        f"Build the MVP of \"{blueprint.app_name}\" in {tool_name}.\n\n"
        f"Summary: {blueprint.summary}\n\n"
        "Rules:\n"
        "- Use only the free and open-source stack below. No paid-only SaaS.\n"
        "- Build an original, inspired-by product. Do not copy any existing product's "
        "code, branding, logos, text, or images.\n"
        "- Build the MVP only; label any demo/sample data clearly.\n"
        "- Report the files changed, how to run it, and the checks you ran.\n\n"
        f"Core features:\n{features}\n\n"
        f"Free stack:\n{stack}\n\n"
        f"Folder structure:\n{blueprint.folder_structure}\n\n"
        f"Database tables:\n{tables or '- (design from the features above)'}\n\n"
        f"API routes:\n{routes or '- (design REST routes from the features above)'}\n\n"
        f"Build steps:\n{steps}\n"
    )


def _extract_json_text(raw: Optional[str]) -> str:
    if not raw:
        raise AnalyzerError("Gemini returned an empty response. Please try again.")
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


async def generate_blueprint(prompt: str) -> tuple[BlueprintPayload, str]:
    api_key = get_api_key()
    if not api_key:
        raise AnalyzerError(
            "GEMINI_API_KEY is not configured. Copy .env.example to .env, add your Gemini API key, and restart the backend.",
            status_code=503,
        )

    model_name = get_model_name()
    client = genai.Client(api_key=api_key)

    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        response_mime_type="application/json",
        response_schema=BlueprintPayload,
        temperature=0.3,
    )

    try:
        response, model_name = await _generate_with_retry(client, prompt, config)
    except AnalyzerError:
        raise
    except APIError as exc:
        code = getattr(exc, "code", None) or 502
        msg = str(exc)
        if code in (401, 403) or "API_KEY_INVALID" in msg:
            raise AnalyzerError(
                "Gemini API authentication failed. Verify GEMINI_API_KEY in your .env file.",
                status_code=401,
            ) from exc
        if code == 429 or "RESOURCE_EXHAUSTED" in msg:
            raise AnalyzerError(
                "Gemini API rate limit or quota reached. Wait a moment and try again.",
                status_code=429,
            ) from exc
        raise AnalyzerError(f"Gemini API error: {msg}", status_code=502) from exc
    except Exception as exc:
        raise AnalyzerError(f"Failed to communicate with Gemini API: {exc}", status_code=502) from exc

    parsed = getattr(response, "parsed", None)
    if isinstance(parsed, BlueprintPayload):
        return _normalize_blueprint(parsed), model_name

    raw_text = _extract_json_text(getattr(response, "text", None))
    try:
        data = json.loads(raw_text)
        blueprint = BlueprintPayload.model_validate(data)
    except (json.JSONDecodeError, ValidationError) as exc:
        raise AnalyzerError(
            "Gemini returned JSON that did not match the expected blueprint schema. Please retry.",
            status_code=502,
        ) from exc

    return _normalize_blueprint(blueprint), model_name


CHAT_SYSTEM_INSTRUCTION = (
    "You are Levi AI Chat, a friendly helpful assistant. "
    "Reply in simple, clear language. If the user writes in Telugu (romanised) or mixes Telugu and English, reply in the same mix. "
    "Keep answers helpful and not overly long unless asked. "
    "If greeted with hi/hello, reply warmly like 'Hi! How can I help you today?'"
)


async def generate_chat_reply(message: str, history: list | None = None) -> tuple[str, str]:
    """Real AI chat reply via Gemini. Returns (reply, model). Raises AnalyzerError."""
    api_key = get_api_key()
    if not api_key:
        raise AnalyzerError(
            "GEMINI_API_KEY is not configured on the server.",
            status_code=503,
        )
    model_name = get_model_name()
    client = genai.Client(api_key=api_key)

    contents = []
    for item in (history or [])[-10:]:
        role = getattr(item, "role", None) or (item.get("role") if isinstance(item, dict) else "user")
        text = getattr(item, "text", None) or (item.get("text") if isinstance(item, dict) else "")
        if not text:
            continue
        contents.append(
            types.Content(
                role="model" if role in ("ai", "model", "assistant") else "user",
                parts=[types.Part(text=str(text)[:8000])],
            )
        )
    contents.append(types.Content(role="user", parts=[types.Part(text=message)]))

    config = types.GenerateContentConfig(
        system_instruction=CHAT_SYSTEM_INSTRUCTION,
        temperature=0.7,
    )
    try:
        response, model_name = await _generate_with_retry(client, contents, config)
    except AnalyzerError:
        raise
    except APIError as exc:
        code = getattr(exc, "code", None) or 502
        msg = str(exc)
        if code in (401, 403) or "API_KEY_INVALID" in msg:
            raise AnalyzerError("Gemini API authentication failed.", status_code=401) from exc
        if code == 429 or "RESOURCE_EXHAUSTED" in msg:
            raise AnalyzerError("Gemini API rate limit or quota reached. Wait a moment and try again.", status_code=429) from exc
        raise AnalyzerError(f"Gemini API error: {msg}", status_code=502) from exc
    except Exception as exc:
        raise AnalyzerError(f"Failed to communicate with Gemini API: {exc}", status_code=502) from exc

    reply = (getattr(response, "text", None) or "").strip()
    if not reply:
        raise AnalyzerError("Gemini returned an empty reply. Please retry.", status_code=502)
    return reply, model_name
