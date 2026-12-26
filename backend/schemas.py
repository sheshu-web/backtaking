from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class AnalyzeRequest(BaseModel):
    """Input payload for POST /api/analyze."""

    input_type: Literal["url", "text"]
    value: str = Field(..., min_length=1, max_length=15000)


class CoreFeature(BaseModel):
    name: str = Field(..., description="Short, concrete feature name.")
    description: str = Field(..., description="One-sentence engineering description of what the feature does.")
    complexity: Literal["Low", "Medium", "High"] = Field(
        ..., description="Implementation complexity estimate: Low, Medium, or High."
    )


class StackLayer(BaseModel):
    layer: Literal["Frontend", "Backend", "Database", "Auth", "Hosting"] = Field(
        ..., description="Architecture layer name."
    )
    recommended_tool: str = Field(..., description="Primary free and open-source tool or framework.")
    why_free: str = Field(..., description="Brief explanation of its license or genuinely free self-hostable tier.")
    alternative: str = Field(..., description="Strong free and open-source alternative.")


class CostComparison(BaseModel):
    """Estimated original-vs-free-stack monthly cost comparison (USD)."""

    free_stack_score: int = Field(
        default=0, ge=0, le=100,
        description="0-100 score for how completely the free/open-source stack can replace paid services.",
    )
    original_estimated_monthly_cost_usd: float = Field(
        default=0, ge=0,
        description="Rough estimated monthly cost (USD) of building/running the original-style app with typical paid SaaS/hosting at small scale.",
    )
    free_version_monthly_cost_usd: float = Field(
        default=0, ge=0,
        description="Estimated monthly cost (USD) of the free-stack version at small scale; usually 0 when self-hosted/free tier.",
    )
    estimated_monthly_savings_usd: float = Field(
        default=0, ge=0,
        description="Estimated monthly savings (USD): original cost minus free version cost, never negative.",
    )
    cost_notes: str = Field(
        default="",
        description="Short note explaining the estimate and that it is a rough small-scale estimate, not a quote.",
    )
    assumptions: list[str] = Field(
        default_factory=list,
        description="Assumptions behind the cost estimate (scale, users, hosting, paid services replaced).",
    )


class DatabaseColumn(BaseModel):
    name: str = Field(..., description="Column name, snake_case.")
    type: str = Field(..., description="Column type, e.g. uuid, text, timestamptz, boolean.")
    constraints: str = Field(default="", description="Constraints/notes, e.g. PK, FK -> users.id, unique, not null.")


class DatabaseTable(BaseModel):
    name: str = Field(..., description="Table name, snake_case plural.")
    purpose: str = Field(default="", description="One-sentence purpose of this table.")
    columns: list[DatabaseColumn] = Field(default_factory=list, description="Main columns for this table.")


class DatabaseSchema(BaseModel):
    tables: list[DatabaseTable] = Field(default_factory=list, description="Core database tables.")
    relationships: list[str] = Field(
        default_factory=list,
        description="Plain-English relationships, e.g. 'users 1--* projects'.",
    )
    mermaid_er_diagram: str = Field(
        default="",
        description="Mermaid erDiagram source code for the tables and relationships, without markdown fences.",
    )


class ApiRoute(BaseModel):
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"] = Field(..., description="HTTP method.")
    path: str = Field(..., description="Route path, e.g. /api/projects/{id}.")
    purpose: str = Field(default="", description="What this route does.")
    auth_required: bool = Field(default=False, description="Whether authentication is required.")
    request_summary: str = Field(default="", description="Short request body/query summary, or empty.")
    response_summary: str = Field(default="", description="Short response summary, or empty.")


class DifficultyAssessment(BaseModel):
    level: Literal["Easy", "Medium", "Hard"] = Field(
        default="Medium", description="Overall build difficulty: Easy, Medium, or Hard."
    )
    score: int = Field(default=5, ge=1, le=10, description="Difficulty score from 1 (easiest) to 10 (hardest).")
    reason: str = Field(default="", description="Why this difficulty level: hardest parts and main risks.")
    estimated_time: str = Field(
        default="", description="Rough solo-developer MVP time estimate, e.g. '2-4 weeks part-time'."
    )


class SecurityLegal(BaseModel):
    warning: str = Field(
        default=(
            "Build an original, inspired-by version. Do not copy the original product's code, "
            "branding, logos, text, images, or other copyrighted/trademarked material, and do "
            "not bypass its access controls, paywalls, or terms of service."
        ),
        description="Security + legal warning: build inspired, do not copy.",
    )
    security_checklist: list[str] = Field(
        default_factory=list,
        description="Practical security checklist items for the free-stack build.",
    )
    legal_checklist: list[str] = Field(
        default_factory=list,
        description="Practical legal/IP checklist items (licenses, trademarks, privacy, terms).",
    )


class AgentPromptExport(BaseModel):
    antigravity_prompt: str = Field(
        default="",
        description="Complete copy-paste prompt for Google Antigravity to build the MVP from this blueprint.",
    )
    cursor_prompt: str = Field(
        default="",
        description="Complete copy-paste prompt for Cursor (or similar AI IDE) to build the MVP from this blueprint.",
    )


class BuildStep(BaseModel):
    step_number: int = Field(..., ge=1, description="1-based ordered step index.")
    title: str = Field(..., description="Actionable step title.")
    details: str = Field(..., description="Practical implementation guidance for this step.")
    terminal_commands: list[str] = Field(
        default_factory=list,
        description="Copyable shell commands relevant to this step. Leave empty if no command applies.",
    )


class BlueprintPayload(BaseModel):
    """Strict structured JSON schema requested from Gemini."""

    app_name: str = Field(..., description="Inferred short name of the application.")
    summary: str = Field(..., description="Concise 2-sentence plain-English breakdown of what the app does.")
    core_features: list[CoreFeature] = Field(
        ..., description="6 to 10 prioritized core product features."
    )
    free_stack: list[StackLayer] = Field(
        ..., description="Exactly 5 layers: Frontend, Backend, Database, Auth, Hosting."
    )
    folder_structure: str = Field(
        ..., description="Plain-text ASCII directory tree of the recommended project layout."
    )
    build_steps: list[BuildStep] = Field(
        ..., description="Ordered practical build steps from project init to deployment (6 to 10 steps)."
    )
    readme_markdown: str = Field(
        ..., description="Complete, ready-to-use README.md content matching the recommended stack and steps."
    )
    # --- Added features (all defaulted so older saved blueprints still validate) ---
    cost_comparison: CostComparison = Field(
        default_factory=CostComparison,
        description="Free-stack score and original-vs-free monthly cost comparison with savings.",
    )
    database_schema: DatabaseSchema = Field(
        default_factory=DatabaseSchema,
        description="Database tables, columns, relationships, and a Mermaid ER diagram.",
    )
    api_routes: list[ApiRoute] = Field(
        default_factory=list,
        description="Core REST API routes needed to build the MVP.",
    )
    difficulty: DifficultyAssessment = Field(
        default_factory=DifficultyAssessment,
        description="Overall difficulty level (Easy/Medium/Hard), score, reason, and time estimate.",
    )
    security_legal: SecurityLegal = Field(
        default_factory=SecurityLegal,
        description="Security + legal warning and checklists. Build inspired; do not copy.",
    )
    agent_prompt: AgentPromptExport = Field(
        default_factory=AgentPromptExport,
        description="Copy-paste Antigravity and Cursor prompts to build the MVP from this blueprint.",
    )


class SourceMeta(BaseModel):
    """Optional metadata describing how the input was collected."""

    input_type: Literal["url", "text"]
    source_url: Optional[str] = None
    page_title: Optional[str] = None
    detected_clues: list[str] = Field(default_factory=list)
    model: str


class AnalyzeResponse(BlueprintPayload):
    """Full response payload returned by POST /api/analyze."""

    source_meta: SourceMeta


class ChatMessage(BaseModel):
    role: Literal["user", "ai", "model", "assistant"]
    text: str = Field(..., min_length=1, max_length=8000)


class ChatRequest(BaseModel):
    """Payload for POST /api/chat (Levi AI Chat prototype)."""

    message: str = Field(..., min_length=1, max_length=8000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)


class ChatResponse(BaseModel):
    reply: str
    model: str


class ExportZipRequest(BaseModel):
    """Payload accepted by POST /api/export-zip (matches analyze response)."""

    model_config = ConfigDict(extra="ignore")

    app_name: str = Field(..., min_length=1, max_length=200)
    summary: Optional[str] = None
    folder_structure: str = Field(..., min_length=1)
    readme_markdown: str = Field(..., min_length=1)
