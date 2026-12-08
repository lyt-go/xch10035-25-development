"""养护方案领域服务。

养护开工不再直接改方案状态，而是凭「归档发布凭据」签发开工许可：
- 许可只收录凭据中已发布的章节段，未签审工作稿无法进入；
- 同一方案同章节段互斥：已开工段拒绝被新许可覆盖，未开工段在新许可签发时失效；
- 失效段已领材料转为待退回，仍有效段的材料可按实际许可留用；
- 凭证裁决视图回答「西段能否保留开工、东段材料如何交回、是否需分段重办」。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.archive_report import _next_code, _next_id
from app.services.base import BaseModuleService
from app.store import store

PUBLICATION_MODULE = "archive_publication"
PERMIT_MODULE = "conserve_permit"
MATERIAL_MODULE = "material_requisition"

SEGMENT_PENDING = "待开工"
SEGMENT_STARTED = "已开工"
SEGMENT_VOID = "失效"


class ConservePlanService(BaseModuleService):
    MODULE = "conserve_plan"
    ENTITY = "养护方案"
    OPERATION_TERM = "提交审批"
    ACTION_HOLD = None
    LIST_FIELDS = ["方案编号", "古树编号", "养护类型", "养护措施", "实施周期", "经费预算", "编制人", "编制日期"]
    REQUIRED_FIELDS = ["方案编号", "古树编号", "养护类型"]
    STATUS_ORDER = ["编制中", "待审批", "实施中", "已验收"]
    ACTION_RULES = {"提交审批": "待审批", "开始实施": "实施中", "验收完成": "已验收"}
    NEGATIVE_ACTIONS = []

    def _run_action(self, entry_id: int, action: str) -> tuple[dict[str, Any] | None, str]:
        if action == "开始实施":
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            if not self._permits_with_started_segment(entry.get("方案编号", "")):
                return None, "请先凭归档发布凭据办理开工许可，并对许可章节段发起开工"
        return super()._run_action(entry_id, action)

    # ------------------------------------------------------------------ 开工许可
    def open_permit(self, payload: Any) -> tuple[dict[str, Any] | None, str]:
        """依据归档发布凭据签发许可；同方案互斥段在此裁决。"""
        with store.edit(PERMIT_MODULE):
            plan = self._find_plan(payload.plan_code)
            if plan is None:
                return None, f"养护方案 {payload.plan_code} 不存在"
            publication = store.find(PUBLICATION_MODULE, payload.publication_id)
            if publication is None or publication.get("status") != "已发布":
                return None, "引用的归档发布凭据不存在或尚未确认发布"

            codes = [c for c in dict.fromkeys(payload.chapter_codes or [])]
            if not codes:
                return None, "开工许可必须至少选择一个已发布章节段"
            snapshot = publication.get("发布内容", {})
            missing = [c for c in codes if c not in snapshot]
            if missing:
                # 未签审/未发布章节（含补植工作稿）不能混进正式许可
                return None, f"章节段不在已确认发布凭据中：{'、'.join(missing)}"

            # 互斥裁决：同方案同章节段不能同时确认两组措施
            conflicts: list[str] = []
            superseded: list[str] = []
            void_targets: list[tuple[str, str]] = []
            for permit in store.rows(PERMIT_MODULE):
                if permit.get("方案编号") != payload.plan_code or permit.get("status") == "失效":
                    continue
                for segment in permit.get("章节段", []):
                    if segment.get("code") not in codes:
                        continue
                    if segment.get("status") == SEGMENT_STARTED:
                        conflicts.append(
                            f"{segment['code']}（{permit['许可编号']} 已开工，原发布内容持续有效）"
                        )
                    elif segment.get("status") == SEGMENT_PENDING:
                        segment["status"] = SEGMENT_VOID
                        segment["失效原因"] = (
                            f"被新许可引用 {publication['凭据编号']} 的同名章节段替代"
                        )
                        superseded.append(f"{permit['许可编号']}:{segment['code']}")
                        void_targets.append((permit["许可编号"], segment["code"]))
                if all(s.get("status") == SEGMENT_VOID for s in permit.get("章节段", [])):
                    permit["status"] = "失效"
                    permit["pending"] = False
            if conflicts:
                return None, "互斥章节段已开工，不能同时确认两组措施：" + "、".join(conflicts)

            permit_rows = store.rows(PERMIT_MODULE)
            permit = {
                "id": _next_id(permit_rows),
                "status": "有效",
                "pending": True,
                "abnormal": False,
                "许可编号": _next_code(permit_rows, "PERM"),
                "方案编号": payload.plan_code,
                "古树编号": plan.get("古树编号", ""),
                "发布凭据编号": publication["凭据编号"],
                "档案记录id": publication.get("档案记录id"),
                "档案版本": publication.get("档案版本"),
                "养护人": payload.keeper or plan.get("编制人") or "",
                "开工时间": "",
                "章节段": [
                    {
                        "code": code,
                        "title": snapshot[code]["title"],
                        "status": SEGMENT_PENDING,
                        "发布凭据编号": publication["凭据编号"],
                        "档案版本": publication.get("档案版本"),
                        "发布内容": snapshot[code]["content"],
                        "失效原因": "",
                    }
                    for code in codes
                ],
                "备注说明": "凭归档发布凭据签发；未开工旧段已失效" if superseded else "凭据章节段可发起开工",
            }
            permit_rows.append(permit)

        # 跨模块副作用必须在各自模块事务里提交：失效段的已领材料转待退回
        for permit_code, code in void_targets:
            self._void_segment_materials(permit_code, code)

        message = "开工许可已签发"
        if superseded:
            message += f"，未开工旧段已失效：{'、'.join(superseded)}，对应材料转待退回"
        return permit, message

    def start_segments(self, permit_id: int, payload: Any) -> tuple[dict[str, Any] | None, str]:
        """对许可章节段发起开工；重复调用幂等，失效段不得开工。"""
        with store.edit(PERMIT_MODULE):
            permit = store.find(PERMIT_MODULE, permit_id)
            if permit is None:
                return None, f"开工许可 {permit_id} 不存在"
            if permit.get("status") == "失效":
                return None, "该许可已全部失效，不能开工，请按新凭据分段重新办理"
            codes = [c for c in dict.fromkeys(payload.chapter_codes or [])]
            if not codes:
                return None, "请选择要开工的章节段"
            started_now: list[str] = []
            plan_code = permit["方案编号"]
            for code in codes:
                segment = next((s for s in permit.get("章节段", []) if s.get("code") == code), None)
                if segment is None:
                    return None, f"许可 {permit['许可编号']} 不含章节段 {code}"
                if segment.get("status") == SEGMENT_VOID:
                    return None, f"章节段 {code} 已失效，不能开工"
                if segment.get("status") == SEGMENT_STARTED:
                    continue
                segment["status"] = SEGMENT_STARTED
                started_now.append(code)
            if started_now:
                permit["开工时间"] = payload.start_time or datetime.now().strftime("%Y-%m-%d %H:%M")
                permit["pending"] = any(
                    s.get("status") == SEGMENT_PENDING for s in permit["章节段"]
                )

        # 方案状态联动在养护方案自己的事务里提交
        if started_now:
            self._mark_plan_in_progress(plan_code)
            return permit, f"章节段已开工：{'、'.join(started_now)}"
        return permit, "所选章节段此前已开工，取回原开工结果"

    def list_permits(self, plan_code: str | None = None) -> list[dict[str, Any]]:
        rows = store.rows(PERMIT_MODULE)
        if plan_code:
            rows = [r for r in rows if r.get("方案编号") == plan_code]
        return rows

    # ------------------------------------------------------------------ 材料领用与退回
    def create_requisition(self, payload: Any) -> tuple[dict[str, Any] | None, str]:
        with store.edit(MATERIAL_MODULE):
            permit = store.find(PERMIT_MODULE, payload.permit_id)
            if permit is None:
                return None, f"开工许可 {payload.permit_id} 不存在"
            segment = next(
                (s for s in permit.get("章节段", []) if s.get("code") == payload.chapter_code),
                None,
            )
            if segment is None:
                return None, f"许可 {permit['许可编号']} 不含章节段 {payload.chapter_code}"
            if segment.get("status") == SEGMENT_VOID:
                return None, "该章节段已失效，不能再领用材料"
            if not str(payload.material_name or "").strip():
                return None, "材料名称不能为空"
            rows = store.rows(MATERIAL_MODULE)
            record = {
                "id": _next_id(rows),
                "status": "已领用",
                "pending": True,
                "abnormal": False,
                "领用编号": _next_code(rows, "MAT"),
                "许可编号": permit["许可编号"],
                "方案编号": permit["方案编号"],
                "章节代码": payload.chapter_code,
                "章节标题": segment["title"],
                "材料名称": payload.material_name,
                "数量": payload.quantity or "",
                "领用人": payload.keeper or permit.get("养护人") or "",
                "领用日期": datetime.now().strftime("%Y-%m-%d"),
                "退回日期": "",
                "备注说明": f"对应有效许可段 {payload.chapter_code}",
            }
            rows.append(record)
            return record, "材料领用已登记"

    def return_material(self, requisition_id: int, remark: str | None = None) -> tuple[dict[str, Any] | None, str]:
        with store.edit(MATERIAL_MODULE):
            record = store.find(MATERIAL_MODULE, requisition_id)
            if record is None:
                return None, f"材料领用 {requisition_id} 不存在"
            if record.get("status") == "已退回":
                return record, "该批材料已退回，取回原退回结果"
            record["status"] = "已退回"
            record["pending"] = False
            record["退回日期"] = datetime.now().strftime("%Y-%m-%d")
            if remark:
                record["备注说明"] = remark
            return record, "材料退回已办理"

    def list_materials(self, plan_code: str | None = None) -> list[dict[str, Any]]:
        rows = store.rows(MATERIAL_MODULE)
        if plan_code:
            rows = [r for r in rows if r.get("方案编号") == plan_code]
        return rows

    # ------------------------------------------------------------------ 凭证裁决视图
    def permit_decision(self, plan_code: str) -> dict[str, Any] | None:
        """按方案汇总：哪些段可保留开工、哪些材料要退回、哪些段需重新办理。"""
        plan = self._find_plan(plan_code)
        if plan is None:
            return None
        permits = self.list_permits(plan_code)
        materials = [m for m in self.list_materials(plan_code)]

        segments: dict[str, dict[str, Any]] = {}
        for permit in permits:
            for segment in permit.get("章节段", []):
                # 后签发的许可排在后面，同名段以最新一条为准
                segments[segment["code"]] = {
                    "章节代码": segment["code"],
                    "章节标题": segment["title"],
                    "许可编号": permit["许可编号"],
                    "段状态": segment["status"],
                    "发布凭据编号": segment["发布凭据编号"],
                    "档案版本": segment["档案版本"],
                    "失效原因": segment.get("失效原因", ""),
                }

        keep_open: list[str] = []
        reapply: list[str] = []
        for code, item in segments.items():
            if item["段状态"] in (SEGMENT_PENDING, SEGMENT_STARTED):
                keep_open.append(code)
            else:
                reapply.append(code)

        material_advice = []
        for material in materials:
            code = material["章节代码"]
            # 处置建议以材料实际所属许可的段状态为准：旧段失效即退回，新段有效才留用
            own_segment = next(
                (s for p in permits
                 for s in p.get("章节段", [])
                 if p.get("许可编号") == material.get("许可编号") and s.get("code") == code),
                None,
            )
            if material["status"] == "已退回":
                advice = "已办理退回"
            elif material["status"] == "待退回" or (own_segment and own_segment.get("status") == SEGMENT_VOID):
                advice = "许可段已失效，材料应办理退回"
            else:
                advice = "许可段仍有效，材料可按实际许可留用"
            material_advice.append({
                "领用编号": material["领用编号"],
                "许可编号": material["许可编号"],
                "章节代码": code,
                "材料名称": material["材料名称"],
                "数量": material["数量"],
                "状态": material["status"],
                "处置建议": advice,
            })

        unsigned_chapters: list[dict[str, Any]] = []
        archive_ids = {p.get("档案记录id") for p in permits}
        for archive_id in archive_ids:
            entry = store.find("archive_report", archive_id) if archive_id is not None else None
            if entry is None:
                continue
            for chapter in entry.get("chapters", []):
                if not chapter.get("signed"):
                    unsigned_chapters.append({
                        "档案编号": entry.get("档案编号"),
                        "章节代码": chapter.get("code"),
                        "章节标题": chapter.get("title"),
                    })

        return {
            "方案编号": plan_code,
            "方案状态": plan.get("status"),
            "可保留开工范围": keep_open,
            "需分段重新办理": reapply,
            "待退回材料": [m["领用编号"] for m in materials if m["status"] == "待退回"],
            "segments": list(segments.values()),
            "materials": material_advice,
            "未签审章节": unsigned_chapters,
        }

    # ------------------------------------------------------------------ 辅助
    def _find_plan(self, plan_code: str) -> dict[str, Any] | None:
        return next(
            (row for row in store.rows(self.MODULE) if row.get("方案编号") == plan_code),
            None,
        )

    def _permits_with_started_segment(self, plan_code: str) -> list[dict[str, Any]]:
        return [
            permit for permit in self.list_permits(plan_code)
            if any(s.get("status") == SEGMENT_STARTED for s in permit.get("章节段", []))
        ]

    def _void_segment_materials(self, permit_code: str, code: str) -> None:
        with store.edit(MATERIAL_MODULE):
            for material in store.rows(MATERIAL_MODULE):
                if (material.get("许可编号") == permit_code
                        and material.get("章节代码") == code
                        and material.get("status") == "已领用"):
                    material["status"] = "待退回"
                    material["备注说明"] = "许可章节段失效，材料待退回"

    def _mark_plan_in_progress(self, plan_code: str) -> None:
        with store.edit(self.MODULE):
            plan = self._find_plan(plan_code)
            if plan is not None and plan.get("status") != "实施中":
                plan["status"] = "实施中"
                plan["pending"] = True


class ArchivePublicationService(BaseModuleService):
    """归档发布凭据：通用查询/导出，写入只走保护档案的两阶段发布动作。"""

    MODULE = PUBLICATION_MODULE
    ENTITY = "归档发布凭据"
    WRITABLE = False
    LIST_FIELDS = ["凭据编号", "档案编号", "古树编号", "档案版本", "发布人", "发布时间", "选入章节", "备注说明"]
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER = ["发布中", "已发布"]
    ACTION_RULES: dict[str, str] = {}


class ConservePermitService(BaseModuleService):
    """开工许可：通用查询/导出，签发与开工由养护方案服务的凭据接口处理。"""

    MODULE = PERMIT_MODULE
    ENTITY = "开工许可"
    WRITABLE = False
    LIST_FIELDS = ["许可编号", "方案编号", "古树编号", "发布凭据编号", "档案版本", "养护人", "开工时间", "备注说明"]
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER = ["有效", "失效"]
    ACTION_RULES: dict[str, str] = {}


class MaterialRequisitionService(BaseModuleService):
    """材料领用：通用查询/导出，退回由养护方案服务的凭据接口处理。"""

    MODULE = MATERIAL_MODULE
    ENTITY = "材料领用"
    WRITABLE = False
    LIST_FIELDS = ["领用编号", "许可编号", "方案编号", "章节代码", "章节标题", "材料名称",
                   "数量", "领用人", "领用日期", "退回日期", "备注说明"]
    REQUIRED_FIELDS: list[str] = []
    STATUS_ORDER = ["已领用", "待退回", "已退回"]
    ACTION_RULES: dict[str, str] = {}
