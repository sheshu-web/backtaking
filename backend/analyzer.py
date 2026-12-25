from __future__ import annotations

import json
import os
from typing import Optional

from google import genai
from google.genai import types
from google.genai.errors import APIError
from pydantic import ValidationError

from .schemas import BlueprintPayload
from .scraper import ScrapedPage

DEFAULT_MODEL = "gemini-2.5-flash"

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
9. Return strictly valid JSON matching the requested schema. No markdown fences around the JSON."""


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

    return blueprint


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
        response = await client.aio.models.generate_content(
            model=model_name,
            contents=prompt,
            config=config,
        )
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
