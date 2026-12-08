"""保护档案领域服务。

档案记录下挂「章节」工作稿：工作稿可反复编辑，已签审章节才能进入确认发布。
每次确认发布只冻结当次选中章节的快照，形成归档发布凭据；发布后工作稿仍独立可改，
再编辑会升档案版本，旧凭据的发布内容保持不变、随时可回查。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.services.base import BaseModuleService
from app.store import store

PUBLICATION_MODULE = "archive_publication"
PUB_STATUS_ORDER = ["发布中", "已发布"]


def _next_id(rows: list[dict[str, Any]]) -> int:
    return max((int(row.get("id", 0)) for row in rows), default=0) + 1


def _next_code(rows: list[dict[str, Any]], prefix: str, width: int = 4) -> str:
    serial = len(rows) + 1
    for row in rows:
        number = row.get("凭据编号") or row.get("许可编号") or row.get("领用编号") or ""
        tail = number.rsplit("-", 1)[-1]
        if tail.isdigit():
            serial = max(serial, int(tail) + 1)
    return f"{prefix}-{datetime.now().year}-{serial:0{width}d}"


class ArchiveReportService(BaseModuleService):
    MODULE = "archive_report"
    ENTITY = "档案记录"
    OPERATION_TERM = "提交审核"
    ACTION_HOLD = None
    LIST_FIELDS = ["档案编号", "古树编号", "档案类型", "档案摘要", "编制人", "编制日期", "审核人", "备注说明", "档案版本"]
    REQUIRED_FIELDS = ["档案编号", "古树编号", "档案类型"]
    STATUS_ORDER = ["编制中", "已提交", "已审核", "已归档"]
    ACTION_RULES = {"提交审核": "已提交", "审核通过": "已审核", "归档档案": "已归档"}
    NEGATIVE_ACTIONS = []

    # ------------------------------------------------------------------ 章节工作稿
    def list_chapters(self, entry_id: int) -> tuple[list[dict[str, Any]] | None, str]:
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
        return list(entry.get("chapters", [])), ""

    def _find_chapter(self, entry: dict[str, Any], code: str) -> dict[str, Any] | None:
        return next((c for c in entry.get("chapters", []) if c.get("code") == code), None)

    def save_chapter(self, entry_id: int, payload: Any) -> tuple[dict[str, Any] | None, str]:
        """新增或更新章节工作稿。发布后再改工作稿会升档案版本，已发布快照不受影响。"""
        with store.edit(self.MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            code = (payload.code or "").strip()
            if not code:
                return None, "章节代码不能为空"
            chapter = self._find_chapter(entry, code)
            published_before = self._has_publication(entry_id)
            if chapter is None:
                chapter = {
                    "code": code, "title": payload.title, "content": payload.content,
                    "signed": False, "reviewer": "", "signed_at": "",
                }
                entry.setdefault("chapters", []).append(chapter)
            else:
                chapter["title"] = payload.title
                chapter["content"] = payload.content
                if published_before:
                    # 勘误改稿后原签审不再覆盖新内容，必须重新签审才能再次进入凭据
                    chapter["signed"] = False
                    chapter["reviewer"] = ""
                    chapter["signed_at"] = ""
            if published_before:
                # 工作稿独立可改；改动只体现在新版本，旧发布凭据保持原内容
                entry["档案版本"] = self._bump_version(entry.get("档案版本", "v1"))
                entry["status"] = "编制中"
                entry["pending"] = True
            return chapter, "章节工作稿已保存"

    def sign_chapter(self, entry_id: int, payload: Any) -> tuple[dict[str, Any] | None, str]:
        with store.edit(self.MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            chapter = self._find_chapter(entry, payload.code)
            if chapter is None:
                return None, f"章节 {payload.code} 不存在，无法签审"
            if not str(chapter.get("title") or "").strip() or not str(chapter.get("content") or "").strip():
                return None, "章节标题和内容齐全后才能签审"
            chapter["signed"] = True
            chapter["reviewer"] = payload.reviewer or entry.get("审核人") or "审核人"
            chapter["signed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            return chapter, f"章节 {payload.code} 已签审"

    # ------------------------------------------------------------------ 两阶段确认发布
    def start_publication(self, entry_id: int, payload: Any) -> tuple[dict[str, Any] | None, str]:
        """发起确认发布：校验选中章节并落「发布中」凭据，确认动作可中断后凭原记录续办。"""
        with store.edit(PUBLICATION_MODULE):
            entry = store.find(self.MODULE, entry_id)
            if entry is None:
                return None, f"{self.ENTITY} {entry_id} 不存在或已归档"
            if entry.get("status") == "编制中" and not self._has_publication(entry_id):
                return None, "档案审核通过后才能确认发布"

            codes = [c for c in dict.fromkeys(payload.chapter_codes or [])]
            if not codes:
                return None, "确认发布必须至少选中一个章节"
            chapters = entry.get("chapters", [])
            missing = [c for c in codes if self._find_chapter(entry, c) is None]
            if missing:
                return None, f"选中章节不存在：{'、'.join(missing)}"
            unsigned = [c for c in codes if not self._find_chapter(entry, c).get("signed")]
            if unsigned:
                # 未签审的补植工作稿始终不能进入正式许可凭据
                return None, f"未签审章节不能确认发布：{'、'.join(unsigned)}"

            rows = store.rows(PUBLICATION_MODULE)
            # 中断续办：同一档案已有「发布中」凭据时回到原记录，不重复发起
            waiting = next(
                (r for r in rows if r.get("档案记录id") == entry_id and r.get("status") == "发布中"),
                None,
            )
            if waiting is not None:
                waiting["选入章节"] = codes
                waiting["发布内容"] = self._snapshot(entry, codes)
                return waiting, "已有未完成的确认发布，已回到原记录可继续确认"

            record = {
                "id": _next_id(rows),
                "status": "发布中",
                "pending": True,
                "abnormal": False,
                "凭据编号": _next_code(rows, "PUB"),
                "档案记录id": entry_id,
                "档案编号": entry.get("档案编号"),
                "古树编号": entry.get("古树编号"),
                "档案版本": entry.get("档案版本", "v1"),
                "发布人": payload.publisher or entry.get("编制人") or "",
                "发布时间": "",
                "选入章节": codes,
                "发布内容": self._snapshot(entry, codes),
                "备注说明": "确认发布进行中，中断后可凭该记录继续确认",
            }
            rows.append(record)
            return record, "确认发布已发起，等待确认"

    def confirm_publication(self, entry_id: int) -> tuple[dict[str, Any] | None, str]:
        """完成确认发布；重复确认幂等返回原发布结果。"""
        with store.edit(PUBLICATION_MODULE):
            rows = store.rows(PUBLICATION_MODULE)
            records = [r for r in rows if r.get("档案记录id") == entry_id]
            # 优先续办「发布中」记录；没有时才取回最近一次已发布结果
            record = next((r for r in records if r.get("status") == "发布中"), None)
            if record is None:
                record = next(
                    (r for r in reversed(records) if r.get("status") == "已发布"),
                    None,
                )
            if record is None:
                return None, "没有可确认的发布记录，请先发起确认发布"
            if record["status"] == "已发布":
                # 发布回应中断后重新确认：取回原发布结果，工作稿不受影响
                return record, "该发布已确认，取回原发布结果"
            record["status"] = "已发布"
            record["pending"] = False
            record["发布时间"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            record["备注说明"] = "发布内容已冻结，后续工作稿修改不影响本凭据"
            return record, "确认发布完成，凭据已冻结"

    def list_publications(self, entry_id: int | None = None) -> list[dict[str, Any]]:
        rows = store.rows(PUBLICATION_MODULE)
        if entry_id is not None:
            rows = [r for r in rows if r.get("档案记录id") == entry_id]
        return rows

    def get_publication(self, publication_id: int) -> dict[str, Any] | None:
        return store.find(PUBLICATION_MODULE, publication_id)

    # ------------------------------------------------------------------ 现场追溯
    def trace_chapter(self, entry_id: int, code: str) -> dict[str, Any] | None:
        """回答「哪版哪一段进入现场」：工作稿现状 + 历次发布快照。"""
        entry = store.find(self.MODULE, entry_id)
        if entry is None:
            return None
        chapter = self._find_chapter(entry, code)
        publications = [
            {
                "publication_id": r["id"],
                "凭据编号": r["凭据编号"],
                "档案版本": r["档案版本"],
                "发布时间": r["发布时间"],
                "status": r["status"],
                "snapshot": r.get("发布内容", {}).get(code),
            }
            for r in self.list_publications(entry_id)
            if code in r.get("选入章节", [])
        ]
        return {
            "档案记录id": entry_id,
            "档案编号": entry.get("档案编号"),
            "工作稿版本": entry.get("档案版本", "v1"),
            "chapter": chapter,
            "publications": publications,
        }

    # ------------------------------------------------------------------ 辅助
    def _has_publication(self, entry_id: int) -> bool:
        return any(
            r.get("档案记录id") == entry_id and r.get("status") == "已发布"
            for r in store.rows(PUBLICATION_MODULE)
        )

    @staticmethod
    def _bump_version(version: str) -> str:
        number = version.lstrip("vV")
        return f"v{int(number) + 1}" if number.isdigit() else "v2"

    @staticmethod
    def _snapshot(entry: dict[str, Any], codes: list[str]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for code in codes:
            chapter = next(c for c in entry["chapters"] if c["code"] == code)
            result[code] = {
                "title": chapter["title"],
                "reviewer": chapter["reviewer"],
                "content": chapter["content"],
            }
        return result
