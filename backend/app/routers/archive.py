"""归档发布凭据与养护开工许可接口。

写操作全部走领域服务的事务方法，路由层只做参数绑定和结果包装；
通用列表/详情/导出仍由资源路由按模块 key 提供。
"""
from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.schemas import (
    ActionResult,
    ChapterPayload,
    MaterialPayload,
    MaterialReturnPayload,
    PermitPayload,
    PermitStartPayload,
    PublicationPayload,
    SignChapterPayload,
)
from app.services import service_for
from app.services.archive_report import ArchiveReportService
from app.services.conserve_plan import ConservePlanService

router = APIRouter(prefix="/api", tags=["归档发布凭据"])


def archive_service() -> ArchiveReportService:
    service = service_for("archive_report")
    assert isinstance(service, ArchiveReportService)
    return service


def plan_service() -> ConservePlanService:
    service = service_for("conserve_plan")
    assert isinstance(service, ConservePlanService)
    return service


# ---------------------------------------------------------------- 档案章节工作稿
@router.get("/archive_report/{entry_id}/chapters")
def list_chapters(entry_id: int) -> dict:
    chapters, message = archive_service().list_chapters(entry_id)
    if chapters is None:
        raise HTTPException(status_code=404, detail=message)
    return {"items": chapters, "total": len(chapters)}


@router.post("/archive_report/{entry_id}/chapters", response_model=ActionResult)
def save_chapter(entry_id: int, payload: ChapterPayload) -> ActionResult:
    chapter, message = archive_service().save_chapter(entry_id, payload)
    return ActionResult(ok=chapter is not None, message=message, entry=chapter)


@router.post("/archive_report/{entry_id}/chapters/sign", response_model=ActionResult)
def sign_chapter(entry_id: int, payload: SignChapterPayload) -> ActionResult:
    chapter, message = archive_service().sign_chapter(entry_id, payload)
    return ActionResult(ok=chapter is not None, message=message, entry=chapter)


# ---------------------------------------------------------------- 两阶段确认发布
@router.post("/archive_report/{entry_id}/publications", response_model=ActionResult)
def start_publication(entry_id: int, payload: PublicationPayload) -> ActionResult:
    record, message = archive_service().start_publication(entry_id, payload)
    return ActionResult(ok=record is not None, message=message, entry=record)


@router.post("/archive_report/{entry_id}/publications/confirm", response_model=ActionResult)
def confirm_publication(entry_id: int) -> ActionResult:
    record, message = archive_service().confirm_publication(entry_id)
    return ActionResult(ok=record is not None, message=message, entry=record)


@router.get("/archive_report/{entry_id}/publications")
def list_publications(entry_id: int) -> dict:
    items = archive_service().list_publications(entry_id)
    return {"items": items, "total": len(items)}


@router.get("/archive_report/{entry_id}/chapters/{code}/trace")
def trace_chapter(entry_id: int, code: str) -> dict:
    result = archive_service().trace_chapter(entry_id, code)
    if result is None:
        raise HTTPException(status_code=404, detail=f"档案记录 {entry_id} 不存在或已归档")
    return result


# ---------------------------------------------------------------- 开工许可与材料
@router.post("/conserve_plan/permits", response_model=ActionResult)
def open_permit(payload: PermitPayload) -> ActionResult:
    permit, message = plan_service().open_permit(payload)
    return ActionResult(ok=permit is not None, message=message, entry=permit)


@router.post("/conserve_plan/permits/{permit_id}/start", response_model=ActionResult)
def start_segments(permit_id: int, payload: PermitStartPayload) -> ActionResult:
    permit, message = plan_service().start_segments(permit_id, payload)
    return ActionResult(ok=permit is not None, message=message, entry=permit)


@router.get("/conserve_plan/{plan_code}/permit-decision")
def permit_decision(plan_code: str) -> dict:
    result = plan_service().permit_decision(plan_code)
    if result is None:
        raise HTTPException(status_code=404, detail=f"养护方案 {plan_code} 不存在")
    return result


@router.post("/material_requisition/create", response_model=ActionResult)
def create_requisition(payload: MaterialPayload) -> ActionResult:
    record, message = plan_service().create_requisition(payload)
    return ActionResult(ok=record is not None, message=message, entry=record)


@router.post("/material_requisition/{requisition_id}/return", response_model=ActionResult)
def return_material(requisition_id: int, payload: MaterialReturnPayload) -> ActionResult:
    record, message = plan_service().return_material(requisition_id, payload.remark)
    return ActionResult(ok=record is not None, message=message, entry=record)
