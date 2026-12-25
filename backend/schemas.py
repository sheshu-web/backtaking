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


class ExportZipRequest(BaseModel):
    """Payload accepted by POST /api/export-zip (matches analyze response)."""

    model_config = ConfigDict(extra="ignore")

    app_name: str = Field(..., min_length=1, max_length=200)
    summary: Optional[str] = None
    folder_structure: str = Field(..., min_length=1)
    readme_markdown: str = Field(..., min_length=1)
