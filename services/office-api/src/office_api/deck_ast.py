# DeckAST v1 data contract (architecture/intelligent-office spec section one).
# Upstream agents declare each slide's semantic layout and the compiler owns
# all geometry. Everything here is deterministic schema, no LLM.
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .deck_tokens import THEME_REGISTRY

LayoutType = Literal[
    "cover", "section_divider", "kpi_grid", "comparison_matrix", "timeline",
    "two_column_split", "card_grid", "architecture_flow", "chart_callout",
]

ThemeId = Literal["exec_light", "tech_dark", "academic_clean"]
LanguageCode = Literal["zh-CN", "en-US"]


def wcag_contrast(hex1: str, hex2: str) -> float:
    def _lum(h: str) -> float:
        rgb = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    l1, l2 = _lum(hex1), _lum(hex2)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


LAYOUT_BUDGETS: dict[str, dict[str, int]] = {
    "common": {
        "max_title_chars_zh": 28,
        "max_takeaway_chars_zh": 52,
        "max_consecutive_same_layout": 1,
    },
    "kpi_grid": {"min_cards": 3, "max_cards": 4, "max_detail_chars_zh": 36},
    "comparison_matrix": {"max_columns": 5, "max_rows": 6, "max_cell_chars_zh": 36},
    "timeline": {"min_milestones": 3, "max_milestones": 5, "max_summary_chars_zh": 40},
    "two_column_split": {"max_items_per_pane": 5, "max_code_lines": 14},
    "card_grid": {"max_cards": 6, "max_points_per_card": 3, "max_point_chars_zh": 42},
    "architecture_flow": {"max_layers": 4, "max_nodes": 12, "max_node_label_chars_zh": 16},
    "chart_callout": {"max_series": 4, "max_categories": 8},
}

DIAGNOSTIC_CODES = [
    "E_SCHEMA_INVALID", "E_TABLE_DIM_EXCEEDED", "E_FONT_BELOW_FLOOR",
    "E_RENDER_OVERLAP", "W_CHAR_BUDGET_OVERFLOW", "W_CONSECUTIVE_LAYOUT",
    "W_LOW_DENSITY", "W_MISSING_CITATION", "E_MISSING_EVIDENCE",
]


class DeckNotFoundError(Exception):
    pass


class SlideNotFoundError(Exception):
    pass

class CoverBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    kind: Literal["cover"] = "cover"
    badges: list[str] = Field(default_factory=list, max_length=3)


class SectionDividerBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    kind: Literal["section_divider"] = "section_divider"
    section_index: str
    framing_question: str


class KpiCard(BaseModel):
    model_config = ConfigDict(extra="ignore")
    value: str
    label: str
    delta: str | None = None
    sentiment: Literal["positive", "negative", "neutral"] = "neutral"
    detail: str


class KpiGridBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    kind: Literal["kpi_grid"] = "kpi_grid"
    cards: list[KpiCard] = Field(min_length=1, max_length=4)


class MatrixColumn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    key: str
    header: str
    highlight: bool = False


class ComparisonMatrixBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    kind: Literal["comparison_matrix"] = "comparison_matrix"
    columns: list[MatrixColumn] = Field(min_length=2, max_length=8)
    rows: list[dict[str, str]] = Field(min_length=1, max_length=12)
    footnote: str | None = None


class TimelineMilestone(BaseModel):
    model_config = ConfigDict(extra="ignore")
    period: str
    headline: str
    summary: str
    tag: str | None = None


class TimelineBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    kind: Literal["timeline"] = "timeline"
    milestones: list[TimelineMilestone] = Field(min_length=2, max_length=5)


class CodeBlock(BaseModel):
    model_config = ConfigDict(extra="ignore")
    language: str
    code: str = Field(max_length=4000)


class ColumnPane(BaseModel):
    model_config = ConfigDict(extra="ignore")
    heading: str
    tone: Literal["positive", "negative", "neutral"] = "neutral"
    items: list[ColumnItem] | None = None
    code_block: CodeBlock | None = None


class ColumnItem(BaseModel):
    model_config = ConfigDict(extra="ignore")
    label: str
    detail: str


class TwoColumnSplitBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    kind: Literal["two_column_split"] = "two_column_split"
    variant: Literal["contrast", "text_plus_code", "balanced"] = "balanced"
    left: ColumnPane
    right: ColumnPane


class ContentCard(BaseModel):
    model_config = ConfigDict(extra="ignore")
    tag: str | None = None
    heading: str
    points: list[str] = Field(min_length=1, max_length=3)


class CardGridBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    kind: Literal["card_grid"] = "card_grid"
    grid: Literal["2x2", "1x3", "2x3"]
    cards: list[ContentCard] = Field(min_length=1, max_length=6)


class ArchNode(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str
    label: str
    sublabel: str | None = None
    tone: Literal["primary", "neutral", "warn"] = "neutral"


class ArchLayer(BaseModel):
    model_config = ConfigDict(extra="ignore")
    layer_id: str
    label: str
    nodes: list[ArchNode] = Field(min_length=1, max_length=16)


class ArchEdge(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)
    from_node: str = Field(alias="from")
    to_node: str = Field(alias="to")
    label: str | None = None
    style: Literal["solid", "dashed"] = "solid"


class ArchitectureFlowBody(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)
    kind: Literal["architecture_flow"] = "architecture_flow"
    direction: Literal["LR", "TB"] = "LR"
    layers: list[ArchLayer] = Field(min_length=1, max_length=8)
    edges: list[ArchEdge] = Field(default_factory=list)


class ChartSeries(BaseModel):
    model_config = ConfigDict(extra="ignore")
    name: str
    values: list[float] = Field(min_length=1, max_length=12)


class ChartSpec(BaseModel):
    model_config = ConfigDict(extra="ignore")
    chart_type: Literal["bar", "line", "scatter"] = "bar"
    categories: list[str] = Field(min_length=1, max_length=12)
    series: list[ChartSeries] = Field(min_length=1, max_length=4)
    unit: str | None = None


class ChartInsight(BaseModel):
    model_config = ConfigDict(extra="ignore")
    heading: str
    detail: str


class ChartCalloutBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    kind: Literal["chart_callout"] = "chart_callout"
    chart: ChartSpec
    insights: list[ChartInsight] = Field(min_length=1, max_length=3)


class Citation(BaseModel):
    model_config = ConfigDict(page=False)
    ref_id: str
    label: str
    url: str | None = None


class SlideNode(BaseModel):
    model_config = ConfigDict(extra="ignore")
    slide_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{2,48}$")
    layout: LayoutType
    kicker: str | None = None
    title: str = Field(min_length=1)
    takeaway: str | None = None
    citations: list[Citation] = Field(default_factory=list, max_length=8)
    speaker_notes: str | None = None
    body: CoverBody | (
        SectionDividerBody | (
            KpiGridBody | (
                ComparisonMatrixBody | (
                    TimelineBody | (
                        TwoColumnSplitBody | (
                            CardGridBody | (
                                ArchitectureFlowBody | ChartCalloutBody
                            )
                        )
                    )
                )
            )
        )
    )

    @model_validator(mode="after")
    def _layout_matches_body(self) -> SlideNode:
        if self.layout != self.body.kind:
            raise ValueError(f"layout {self.layout!r} does not match body.kind {self.body.kind!r}")
        return self


class DeckMeta(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str
    subtitle: str | None = None
    author: str | None = None
    date: str | None = None
    language: LanguageCode = "zh-CN"


class DeckTheme(BaseModel):
    model_config = ConfigDict(extra="ignore")
    theme_id: ThemeId = "tech_dark"
    accent_hex: str | None = None
    aspect_ratio: Literal["16:9"] = "16:9"
    # Issue #135: optional ThemeTokens dict from /v1/templates/{name}/tokens
    # so brain-compiled decks carry the Fusion master's brand colors/fonts.
    # When set, takes precedence over theme_id for color resolution.
    tokens_override: dict[str, str] | None = None

    @field_validator("accent_hex")
    @classmethod
    def _hex(cls, v: str | None) -> str | None:
        if v is not None and not re.fullmatch(r"#[0-9A-Fa-f]{6}", v):
            raise ValueError("accent_hex must be #RRGGBB")
        return v

    @model_validator(mode="after")
    def _wcag(self) -> DeckTheme:
        if self.accent_hex:
            bg = THEME_REGISTRY[self.theme_id].bg
            if self.tokens_override and "bg" in self.tokens_override:
                bg = self.tokens_override["bg"]
            ratio = wcag_contrast(self.accent_hex.lstrip("#").upper(), bg)
            if ratio < 4.5:
                raise ValueError(f"accent_hex {self.accent_hex} contrast {ratio:.2f} below WCAG AA 4.5")
        return self


class DeckAST(BaseModel):
    model_config = ConfigDict(extra="ignore")
    schema_version: Literal["1.0"] = "1.0"
    meta: DeckMeta
    theme: DeckTheme = Field(default_factory=DeckTheme)
    slides: list[SlideNode] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def _unique_slide_ids(self) -> DeckAST:
        ids = [s.slide_id for s in self.slides]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate slide_id detected in deck")
        return self


class RevisionMismatchError(Exception):
    def __init__(self, latest_revision: int, slide_manifest: list[dict]) -> None:
        super().__init__(f"expected_revision stale; latest={latest_revision}")
        self.latest_revision = latest_revision
        self.slide_manifest = slide_manifest
