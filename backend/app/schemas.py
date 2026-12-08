"""通用接口契约；模块字段由领域服务持有，不再为每个模块复制一份模型类。"""
from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PageResult(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int = 1
    size: int = 20


class ActionResult(BaseModel):
    ok: bool
    message: str
    entry: dict[str, Any] | None = None


class EntryPayload(BaseModel):
    values: dict[str, Any] = Field(default_factory=dict)
    remark: str | None = None


class ActionPayload(BaseModel):
    action: str
    remark: str | None = None


class ChapterPayload(BaseModel):
    """档案章节工作稿：标题与内容由档案员维护，签审由审核动作单独确认。"""
    code: str
    title: str = ""
    content: str = ""


class SignChapterPayload(BaseModel):
    code: str
    reviewer: str = ""


class PublicationPayload(BaseModel):
    """确认发布只包含显式选中的章节；未签审章节即使混入也会被拒绝。"""
    chapter_codes: list[str]
    publisher: str = ""


class PermitPayload(BaseModel):
    """开工许可只引用归档发布凭据中已发布的章节段。"""
    plan_code: str
    publication_id: int
    chapter_codes: list[str]
    keeper: str = ""


class PermitStartPayload(BaseModel):
    chapter_codes: list[str]
    start_time: str = ""


class MaterialPayload(BaseModel):
    permit_id: int
    chapter_code: str
    material_name: str
    quantity: str = ""
    keeper: str = ""


class MaterialReturnPayload(BaseModel):
    remark: str | None = None
