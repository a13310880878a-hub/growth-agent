"""AI assistance for turning a campaign brief into a reviewable plan."""

from __future__ import annotations

from io import BytesIO
from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from openai import AsyncOpenAI
from pydantic import BaseModel, Field
from docx import Document
from pypdf import PdfReader

from app.core.config import settings

router = APIRouter(prefix="/api/briefs", tags=["briefs"])


class BriefAssistRequest(BaseModel):
    """Customer-provided facts used to prepare an assisted brief."""

    product_name: str = Field(min_length=1, max_length=160)
    campaign_goal: str = Field(min_length=1, max_length=500)
    market: str = Field(min_length=2, max_length=100)
    language: str = Field(min_length=2, max_length=60)
    platforms: list[Literal["tiktok", "google", "meta"]] = Field(min_length=1, max_length=3)
    target_audience: str = Field(min_length=1, max_length=1000)
    creator_collaboration_budget: str = Field(min_length=1, max_length=100)
    ad_spend_budget: str = Field(min_length=1, max_length=100)
    timeline: str = Field(min_length=1, max_length=160)
    confirmed_selling_points: list[str] = Field(min_length=1, max_length=30)
    restrictions: list[str] = Field(default_factory=list, max_length=30)


class BriefAssistOutput(BaseModel):
    """Suggestions that a human must review before using in a campaign."""

    creator_profile: list[str] = Field(max_length=10)
    content_directions: list[str] = Field(max_length=10)
    deliverables: list[str] = Field(max_length=10)
    success_metrics: list[str] = Field(max_length=10)
    compliance_checklist: list[str] = Field(max_length=10)
    questions_for_customer: list[str] = Field(max_length=10)


class ImportedBrief(BaseModel):
    """Structured, editable fields extracted from a customer-owned brief."""

    product_name: str = ""
    campaign_goal: str = ""
    market: str = ""
    language: str = ""
    platforms: list[Literal["tiktok", "google", "meta"]] = Field(default_factory=list)
    target_audience: str = ""
    creator_collaboration_budget: str = ""
    ad_spend_budget: str = ""
    timeline: str = ""
    confirmed_selling_points: list[str] = Field(default_factory=list)
    restrictions: list[str] = Field(default_factory=list)
    creator_profile: list[str] = Field(default_factory=list)
    content_directions: list[str] = Field(default_factory=list)
    deliverables: list[str] = Field(default_factory=list)
    success_metrics: list[str] = Field(default_factory=list)
    compliance_checklist: list[str] = Field(default_factory=list)
    questions_for_customer: list[str] = Field(default_factory=list)


def _extract_document_text(filename: str, content: bytes) -> str:
    """Extract text from supported office files without retaining the source."""
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if suffix in {"txt", "md"}:
        return content.decode("utf-8-sig", errors="replace")
    if suffix == "docx":
        document = Document(BytesIO(content))
        paragraphs = [paragraph.text for paragraph in document.paragraphs if paragraph.text.strip()]
        rows = [" | ".join(cell.text.strip() for cell in row.cells) for table in document.tables for row in table.rows]
        return "\n".join(paragraphs + rows)
    if suffix == "pdf":
        reader = PdfReader(BytesIO(content))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    raise HTTPException(status_code=415, detail="支持的文件格式：DOCX、PDF、TXT、MD。")


async def _parse_imported_brief(source_text: str) -> ImportedBrief:
    if not settings.openai_api_key:
        raise HTTPException(status_code=503, detail="尚未配置 OPENAI_API_KEY，无法解析导入内容。")
    client = AsyncOpenAI(api_key=settings.openai_api_key)
    try:
        result = await client.beta.chat.completions.parse(
            model=settings.openai_model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Extract a marketing campaign brief into the schema. Use only facts in the source. "
                        "Do not invent product claims, budget, dates, platforms, or legal approval. Use empty "
                        "strings/lists for missing facts and add a concise question to questions_for_customer. "
                        "Map platforms only to tiktok, google, or meta when explicitly present. Keep the source language."
                    ),
                },
                {"role": "user", "content": source_text[: settings.brief_max_source_chars]},
            ],
            response_format=ImportedBrief,
        )
        parsed = result.choices[0].message.parsed
        if parsed is None:
            raise ValueError("No structured brief returned")
        return parsed
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Brief 解析暂时不可用：{type(exc).__name__}") from exc


@router.post("/assist", response_model=BriefAssistOutput)
async def assist_brief(request: BriefAssistRequest) -> BriefAssistOutput:
    """Use the configured LLM to propose missing campaign brief details."""

    if not settings.openai_api_key:
        raise HTTPException(status_code=503, detail="尚未配置 OPENAI_API_KEY，当前可以手动填写 Brief，但无法调用 AI 辅助。")
    client = AsyncOpenAI(api_key=settings.openai_api_key)
    prompt = (
        "You help a marketing operator prepare an influencer campaign brief. "
        "Use only facts supplied by the customer. Never invent product capabilities, "
        "performance claims, pricing, legal approval, budget, or dates. Return concise "
        "suggestions in the requested language. Mark unknowns as questions. These are "
        "draft suggestions for human review, not decisions.\n\n"
        f"Customer facts:\n{request.model_dump_json(indent=2)}"
    )
    try:
        result = await client.beta.chat.completions.parse(
            model=settings.openai_model,
            messages=[
                {"role": "system", "content": "Do not add unsupported claims. Follow the output schema exactly."},
                {"role": "user", "content": prompt},
            ],
            response_format=BriefAssistOutput,
        )
        parsed = result.choices[0].message.parsed
        if parsed is None:
            raise ValueError("Model returned no structured brief suggestions")
        return parsed
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"AI 辅助暂时不可用：{type(exc).__name__}") from exc


@router.post("/import", response_model=ImportedBrief)
async def import_brief(
    text: str | None = Form(default=None),
    file: UploadFile | None = File(default=None),
) -> ImportedBrief:
    """Parse pasted brief text or an uploaded DOCX/PDF/TXT/MD file."""
    if not file and not (text and text.strip()):
        raise HTTPException(status_code=422, detail="请粘贴 Brief 正文或选择一个文件。")
    if file:
        content = await file.read(settings.brief_upload_max_bytes + 1)
        if len(content) > settings.brief_upload_max_bytes:
            max_mb = settings.brief_upload_max_bytes // (1024 * 1024)
            raise HTTPException(status_code=413, detail=f"文件不能超过 {max_mb} MB。")
        source_text = _extract_document_text(file.filename or "", content)
    else:
        source_text = text or ""
    if not source_text.strip():
        raise HTTPException(status_code=422, detail="没有从文件中提取到可读文字；扫描版 PDF 暂不支持 OCR。")
    return await _parse_imported_brief(source_text)
