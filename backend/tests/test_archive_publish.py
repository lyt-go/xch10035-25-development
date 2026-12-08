"""归档发布凭据与养护开工许可业务测试。

场景主线：
养护员凭已核准冬护章签发开工许可、领出越冬材料但未开工；
档案员随后发布勘误（冬护拆为东西两段，东段需重审）；
回到原申请分别裁决西段保留开工、东段材料交回或分段重办；
未签审的补植工作稿始终不能进入正式许可。
"""
from __future__ import annotations

import os
import sys
import tempfile

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(autouse=True)
def fresh_client():
    fd, path = tempfile.mkstemp(suffix=".sqlite3")
    os.close(fd)
    old_db = os.environ.get("WORKBENCH_DB")
    os.environ["WORKBENCH_DB"] = path
    for mod in list(sys.modules):
        if mod.startswith("app"):
            del sys.modules[mod]

    from app.main import app
    client = TestClient(app)
    yield client

    if old_db is not None:
        os.environ["WORKBENCH_DB"] = old_db
    else:
        os.environ.pop("WORKBENCH_DB", None)
    try:
        os.unlink(path)
    except OSError:
        pass


# ============================================================
# 一、章节工作稿与签审
# ============================================================

class TestChapterDraft:
    def test_chapters_load_as_drafts(self, fresh_client):
        """档案章节以工作稿形式挂在档案记录下，签审标记独立可见。"""
        data = fresh_client.get("/api/archive_report/1/chapters").json()
        assert data["total"] == 3
        by_code = {c["code"]: c for c in data["items"]}
        assert by_code["C1"]["signed"] is True
        assert by_code["C2"]["signed"] is True
        # 补植地点工作稿未签审
        assert by_code["C3"]["signed"] is False

    def test_new_chapter_starts_unsigned(self, fresh_client):
        resp = fresh_client.post(
            "/api/archive_report/3/chapters",
            json={"code": "C2", "title": "土壤改良", "content": "掺沙改良板结土壤"},
        )
        assert resp.json()["ok"] is True
        assert resp.json()["entry"]["signed"] is False

    def test_sign_requires_title_and_content(self, fresh_client):
        fresh_client.post(
            "/api/archive_report/3/chapters",
            json={"code": "C9", "title": "", "content": ""},
        )
        resp = fresh_client.post(
            "/api/archive_report/3/chapters/sign",
            json={"code": "C9", "reviewer": "王主任"},
        )
        assert resp.json()["ok"] is False
        assert "签审" in resp.json()["message"]

    def test_unsigned_chapter_blocked_from_publication(self, fresh_client):
        """未签审的补植工作稿不能混进确认发布。"""
        resp = fresh_client.post(
            "/api/archive_report/1/publications",
            json={"chapter_codes": ["C1", "C3"], "publisher": "施档案"},
        )
        body = resp.json()
        assert body["ok"] is False
        assert "C3" in body["message"]
        # 被拒后不应留下发布中凭据
        pubs = fresh_client.get("/api/archive_report/1/publications").json()["items"]
        assert all(p["status"] == "已发布" for p in pubs)

    def test_edit_after_publish_bumps_version_and_clears_sign(self, fresh_client):
        """发布与编辑交叠：工作稿独立可改，改后升版本且须重审，旧凭据不动。"""
        resp = fresh_client.post(
            "/api/archive_report/1/chapters",
            json={"code": "C1", "title": "冬季防寒养护", "content": "勘误：防寒措施分段实施"},
        )
        assert resp.json()["ok"] is True
        arch = fresh_client.get("/api/archive_report/1").json()
        assert arch["档案版本"] == "v2"
        chapter = next(
            c for c in fresh_client.get("/api/archive_report/1/chapters").json()["items"]
            if c["code"] == "C1"
        )
        assert chapter["signed"] is False
        # 旧发布凭据内容保持冻结
        old_pub = fresh_client.get("/api/archive_publication").json()["items"][0]
        assert "分段实施" not in old_pub["发布内容"]["C1"]["content"]


# ============================================================
# 二、两阶段确认发布与中断续办
# ============================================================

class TestPublicationFlow:
    def test_start_then_confirm_publication(self, fresh_client):
        resp = fresh_client.post(
            "/api/archive_report/1/publications",
            json={"chapter_codes": ["C1", "C2"], "publisher": "施档案"},
        )
        body = resp.json()
        assert body["ok"] is True
        pub_id = body["entry"]["id"]
        assert body["entry"]["status"] == "发布中"
        assert set(body["entry"]["选入章节"]) == {"C1", "C2"}

        resp = fresh_client.post("/api/archive_report/1/publications/confirm")
        body = resp.json()
        assert body["ok"] is True
        assert body["entry"]["id"] == pub_id
        assert body["entry"]["status"] == "已发布"
        assert body["entry"]["发布时间"]

    def test_interrupted_start_resumes_same_record(self, fresh_client):
        """发布回应中断后回到原记录继续，不重复发起。"""
        first = fresh_client.post(
            "/api/archive_report/1/publications",
            json={"chapter_codes": ["C1"], "publisher": "施档案"},
        ).json()
        second = fresh_client.post(
            "/api/archive_report/1/publications",
            json={"chapter_codes": ["C1", "C2"], "publisher": "施档案"},
        ).json()
        assert second["entry"]["id"] == first["entry"]["id"]
        assert set(second["entry"]["选入章节"]) == {"C1", "C2"}

    def test_confirm_is_idempotent(self, fresh_client):
        fresh_client.post(
            "/api/archive_report/1/publications",
            json={"chapter_codes": ["C1"], "publisher": "施档案"},
        )
        first = fresh_client.post("/api/archive_report/1/publications/confirm").json()
        second = fresh_client.post("/api/archive_report/1/publications/confirm").json()
        assert first["entry"]["id"] == second["entry"]["id"]
        assert "取回原发布结果" in second["message"]

    def test_confirm_without_start_is_rejected(self, fresh_client):
        # 档案3从未发起过发布
        resp = fresh_client.post("/api/archive_report/3/publications/confirm")
        assert resp.json()["ok"] is False

    def test_publication_requires_reviewed_archive(self, fresh_client):
        resp = fresh_client.post(
            "/api/archive_report/3/publications",
            json={"chapter_codes": ["C1"], "publisher": "施档案"},
        )
        assert resp.json()["ok"] is False
        assert "审核" in resp.json()["message"]

    def test_only_selected_chapters_enter_credential(self, fresh_client):
        """单次确认发布只包含选中的章节。"""
        fresh_client.post(
            "/api/archive_report/1/publications",
            json={"chapter_codes": ["C1"], "publisher": "施档案"},
        )
        body = fresh_client.post("/api/archive_report/1/publications/confirm").json()
        assert body["entry"]["选入章节"] == ["C1"]
        assert set(body["entry"]["发布内容"].keys()) == {"C1"}

    def test_unknown_chapter_rejected(self, fresh_client):
        resp = fresh_client.post(
            "/api/archive_report/1/publications",
            json={"chapter_codes": ["C404"], "publisher": "施档案"},
        )
        assert resp.json()["ok"] is False


# ============================================================
# 三、开工许可、互斥裁决与材料处置（冬护勘误主线）
# ============================================================

class TestPermitAndMaterialScenario:
    def _seed_second_publication(self, client) -> int:
        """模拟勘误：新增东段章节（未重审），再发布只含西段C1的v2凭据。"""
        # 东段勘误工作稿，尚未重审签审
        client.post(
            "/api/archive_report/1/chapters",
            json={"code": "C4", "title": "冬季防寒养护-东段", "content": "东段改用透气膜覆盖，待重审"},
        )
        # 西段C1已签审内容不变，可再次发布
        resp = client.post(
            "/api/archive_report/1/publications",
            json={"chapter_codes": ["C1"], "publisher": "施档案"},
        )
        assert resp.json()["ok"] is True
        resp = client.post("/api/archive_report/1/publications/confirm")
        assert resp.json()["ok"] is True
        return resp.json()["entry"]["id"]

    def test_permit_only_accepts_published_chapters(self, fresh_client):
        """许可只能引用凭据中已发布章节段，未签审东段/补植章被拒。"""
        pub2 = self._seed_second_publication(fresh_client)
        resp = fresh_client.post(
            "/api/conserve_plan/permits",
            json={
                "plan_code": "CONS-0003",
                "publication_id": pub2,
                "chapter_codes": ["C1", "C4", "C3"],
                "keeper": "刘养护",
            },
        )
        body = resp.json()
        assert body["ok"] is False
        assert "不在已确认发布凭据中" in body["message"]

    def test_open_permit_supersedes_unstarted_old_segment(self, fresh_client):
        """旧章许可未开工：新许可签发后旧段失效，已领材料转待退回。"""
        pub2 = self._seed_second_publication(fresh_client)
        # 种子数据：许可 PERM-2026-0001 含 C1 待开工，材料 MAT-2026-0001 已领用
        resp = fresh_client.post(
            "/api/conserve_plan/permits",
            json={
                "plan_code": "CONS-0003",
                "publication_id": pub2,
                "chapter_codes": ["C1"],
                "keeper": "刘养护",
            },
        )
        body = resp.json()
        assert body["ok"] is True
        new_permit = body["entry"]
        assert new_permit["章节段"][0]["status"] == "待开工"
        assert "失效" in body["message"]

        permits = fresh_client.get("/api/conserve_permit").json()["items"]
        old = next(p for p in permits if p["许可编号"] == "PERM-2026-0001")
        assert old["status"] == "失效"
        assert old["章节段"][0]["status"] == "失效"

        materials = fresh_client.get("/api/material_requisition").json()["items"]
        assert materials[0]["status"] == "待退回"

    def test_started_segment_cannot_be_overridden(self, fresh_client):
        """已开工措施持续可查原发布内容，同方案不能再确认互斥措施。"""
        pub2 = self._seed_second_publication(fresh_client)
        # 先对种子许可的 C1 开工
        resp = fresh_client.post(
            "/api/conserve_plan/permits/1/start",
            json={"chapter_codes": ["C1"], "start_time": "2026-12-01 08:00"},
        )
        assert resp.json()["ok"] is True
        assert resp.json()["entry"]["章节段"][0]["status"] == "已开工"

        # 再签发同章节段许可 -> 互斥拒绝
        resp = fresh_client.post(
            "/api/conserve_plan/permits",
            json={
                "plan_code": "CONS-0003",
                "publication_id": pub2,
                "chapter_codes": ["C1"],
                "keeper": "刘养护",
            },
        )
        body = resp.json()
        assert body["ok"] is False
        assert "互斥" in body["message"]

        # 原许可与原发布内容仍可查
        permit = next(
            p for p in fresh_client.get("/api/conserve_permit").json()["items"]
            if p["id"] == 1
        )
        assert permit["status"] == "有效"
        assert "防寒草帘" in permit["章节段"][0]["发布内容"]

        # 方案已随开工进入实施中
        plan = next(
            p for p in fresh_client.get("/api/conserve_plan").json()["items"]
            if p["方案编号"] == "CONS-0003"
        )
        assert plan["status"] == "实施中"

    def test_start_is_idempotent_and_void_segment_blocked(self, fresh_client):
        pub2 = self._seed_second_publication(fresh_client)
        fresh_client.post(
            "/api/conserve_plan/permits",
            json={"plan_code": "CONS-0003", "publication_id": pub2,
                  "chapter_codes": ["C1"], "keeper": "刘养护"},
        )
        permits = fresh_client.get("/api/conserve_permit").json()["items"]
        new_id = max(p["id"] for p in permits)
        first = fresh_client.post(
            f"/api/conserve_plan/permits/{new_id}/start",
            json={"chapter_codes": ["C1"]},
        ).json()
        second = fresh_client.post(
            f"/api/conserve_plan/permits/{new_id}/start",
            json={"chapter_codes": ["C1"]},
        ).json()
        assert "已开工" in second["message"]
        assert first["entry"]["id"] == second["entry"]["id"]

        # 失效许可不得开工
        resp = fresh_client.post(
            "/api/conserve_plan/permits/1/start",
            json={"chapter_codes": ["C1"]},
        )
        assert resp.json()["ok"] is False

    def test_material_return_flow(self, fresh_client):
        """东段材料交回：待退回/已领用材料可办理退回，重复退回幂等。"""
        resp = fresh_client.post(
            "/api/material_requisition/1/return",
            json={"remark": "东段勘误重审，材料先交回库房"},
        )
        assert resp.json()["ok"] is True
        assert resp.json()["entry"]["status"] == "已退回"
        again = fresh_client.post("/api/material_requisition/1/return", json={}).json()
        assert "取回原退回结果" in again["message"]

    def test_material_requisition_requires_valid_segment(self, fresh_client):
        # 不存在的许可
        resp = fresh_client.post(
            "/api/material_requisition",
            json={"permit_id": 999, "chapter_code": "C1", "material_name": "草帘"},
        )
        assert resp.json()["ok"] is False

    def test_decision_view_keep_west_return_east(self, fresh_client):
        """裁决视图：西段保留开工范围、东段材料退回、东段待重审后分段重办。"""
        pub2 = self._seed_second_publication(fresh_client)
        # 用v2凭据重开西段许可，旧许可（未开工）失效、材料待退回
        fresh_client.post(
            "/api/conserve_plan/permits",
            json={"plan_code": "CONS-0003", "publication_id": pub2,
                  "chapter_codes": ["C1"], "keeper": "刘养护"},
        )
        decision = fresh_client.get("/api/conserve_plan/CONS-0003/permit-decision").json()
        assert decision["可保留开工范围"] == ["C1"]
        assert decision["待退回材料"] == ["MAT-2026-0001"]
        advice = decision["materials"][0]
        assert "退回" in advice["处置建议"]
        # 未签审章节（补植C3、东段C4）始终在视图中明示，不能进许可
        unsigned = {u["章节代码"] for u in decision["未签审章节"]}
        assert {"C3", "C4"} <= unsigned

        # 东段重审签审并发布后，可分段重新办理东段许可
        fresh_client.post(
            "/api/archive_report/1/chapters/sign",
            json={"code": "C4", "reviewer": "王主任"},
        )
        fresh_client.post(
            "/api/archive_report/1/publications",
            json={"chapter_codes": ["C4"], "publisher": "施档案"},
        )
        pub3 = fresh_client.post("/api/archive_report/1/publications/confirm").json()["entry"]
        resp = fresh_client.post(
            "/api/conserve_plan/permits",
            json={"plan_code": "CONS-0003", "publication_id": pub3["id"],
                  "chapter_codes": ["C4"], "keeper": "刘养护"},
        )
        assert resp.json()["ok"] is True
        decision2 = fresh_client.get("/api/conserve_plan/CONS-0003/permit-decision").json()
        assert set(decision2["可保留开工范围"]) == {"C1", "C4"}

    def test_trace_which_version_reached_site(self, fresh_client):
        """档案能查哪版哪一段进入现场。"""
        pub2 = self._seed_second_publication(fresh_client)
        fresh_client.post(
            "/api/conserve_plan/permits",
            json={"plan_code": "CONS-0003", "publication_id": pub2,
                  "chapter_codes": ["C1"], "keeper": "刘养护"},
        )
        new_permit_id = max(p["id"] for p in fresh_client.get("/api/conserve_permit").json()["items"])
        fresh_client.post(
            f"/api/conserve_plan/permits/{new_permit_id}/start",
            json={"chapter_codes": ["C1"]},
        )
        trace = fresh_client.get("/api/archive_report/1/chapters/C1/trace").json()
        versions = {p["档案版本"] for p in trace["publications"]}
        assert {"v1", "v2"} <= versions
        # 每次发布的快照内容都可回查
        for item in trace["publications"]:
            assert item["snapshot"]["title"] == "冬季防寒养护"

    def test_generic_start_action_requires_permit(self, fresh_client):
        """养护方案通用「开始实施」动作必须先有已开工许可段。"""
        # CONS-0001 没有任何许可
        resp = fresh_client.post(
            "/api/conserve_plan/1/actions",
            json={"action": "开始实施"},
        )
        assert resp.json()["ok"] is False
        assert "开工许可" in resp.json()["message"]

        # 有已开工段后允许
        fresh_client.post(
            "/api/conserve_plan/permits/1/start",
            json={"chapter_codes": ["C1"]},
        )
        resp = fresh_client.post(
            "/api/conserve_plan/3/actions",
            json={"action": "开始实施"},
        )
        assert resp.json()["ok"] is True
        assert resp.json()["entry"]["status"] == "实施中"

    def test_permit_rejects_unknown_plan_and_credential(self, fresh_client):
        # 先发起一个不确认的发布中凭据
        waiting = fresh_client.post(
            "/api/archive_report/1/publications",
            json={"chapter_codes": ["C1"], "publisher": "施档案"},
        ).json()["entry"]
        resp = fresh_client.post(
            "/api/conserve_plan/permits",
            json={"plan_code": "CONS-0003", "publication_id": waiting["id"],
                  "chapter_codes": ["C1"], "keeper": "刘养护"},
        )
        assert resp.json()["ok"] is False
        assert "尚未确认发布" in resp.json()["message"]

        # 不存在的方案
        resp = fresh_client.post(
            "/api/conserve_plan/permits",
            json={"plan_code": "CONS-NOPE", "publication_id": 1,
                  "chapter_codes": ["C1"], "keeper": "刘养护"},
        )
        assert resp.json()["ok"] is False


class TestCredentialModuleGuards:
    @pytest.mark.parametrize("module", [
        "archive_publication", "conserve_permit", "material_requisition",
    ])
    def test_generic_create_rejected(self, fresh_client, module):
        """凭据类模块不能通过通用登记手工造数，只能走凭据流程。"""
        resp = fresh_client.post(f"/api/{module}", json={"values": {"x": "y"}})
        body = resp.json()
        assert body["ok"] is False
        assert "凭据流程" in body["message"]

    def test_credential_modules_remain_queryable(self, fresh_client):
        for module in ("archive_publication", "conserve_permit", "material_requisition"):
            resp = fresh_client.get(f"/api/{module}")
            assert resp.status_code == 200
            assert resp.json()["total"] >= 1
