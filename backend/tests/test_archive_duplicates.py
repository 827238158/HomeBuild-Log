from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain_models import (
    DEFAULT_PROJECT_ID,
    CandidateBundle,
    Material,
    Participant,
    ProjectStage,
    Space,
    Vendor,
)
from app.models import AuditEntry
from tests.record_context import creation_payload, record_context
from tests.test_ledger_refunds import _payment, _refund
from tests.test_pitfalls import _client


@pytest.mark.parametrize(
    ("archive_type", "fields", "equivalent_fields"),
    [
        ("vendors", {}, {}),
        ("stages", {}, {}),
        ("materials",
         {"brand": "ＡＢ", "model": "A-12", "color": "蓝", "finish": "哑光"},
         {"brand": "ab", "model": "a-12", "color": "　蓝", "finish": "哑光 "}),
        ("participants", {"contact": "  Ａ@例子.CN  "}, {"contact": "a@例子.cn"}),
        ("spaces", {"kind": "house"}, {"kind": "house"}),
    ],
)
def test_archive_duplicate_returns_existing_option(archive_type, fields, equivalent_fields):
    client = _client()
    url = f"/api/v1/{archive_type}"
    created = client.post(url, json={"name": "  ＡＢ　 装修 ", **fields})
    assert created.status_code == 201, created.text
    assert created.json()["name"] == "  ＡＢ　 装修 "
    duplicate = client.post(url, json={"name": "ab 装修", **equivalent_fields})
    assert duplicate.status_code == 409, duplicate.text
    assert duplicate.json()["detail"]["code"] == "archive_duplicate"
    assert duplicate.json()["detail"]["matches"] == [created.json()]
    assert client.post(url, json={"name": "　 ", **fields}).status_code == 422


@pytest.mark.parametrize(
    ("archive_type", "first_fields", "second_fields"),
    [
        ("materials", {"model": "AB-11"}, {"model": "AB-12"}),
        ("participants", {"contact": "111"}, {"contact": "222"}),
        ("spaces", {"kind": "room"}, {"kind": "room"}),
    ],
)
def test_same_name_with_different_identity_and_edit_collision(
    archive_type, first_fields, second_fields,
):
    client = _client()
    url = f"/api/v1/{archive_type}"
    if archive_type == "spaces":
        parents = [client.post(url, json={"name": name, "kind": "house"}).json()["id"]
                   for name in ("东区", "西区")]
        first_fields = {**first_fields, "parent_id": parents[0]}
        second_fields = {**second_fields, "parent_id": parents[1]}
    first = client.post(url, json={"name": "同名", **first_fields})
    second = client.post(url, json={"name": "同名", **second_fields})
    assert first.status_code == second.status_code == 201
    edit = client.patch(f"{url}/{second.json()['id']}", json=first_fields)
    assert edit.status_code == 409
    assert edit.json()["detail"]["matches"] == [first.json()]


def test_legacy_duplicates_are_flagged_and_can_still_update_notes():
    client = _client()
    url = "/api/v1/vendors"
    created = client.post(url, json={"name": "a 商家"}).json()
    with Session(client.app.state.engine) as db:
        old = Vendor(project_id=DEFAULT_PROJECT_ID, name="Ａ　商家")
        db.add(old)
        db.commit()
        old_id = old.id

    assert {row["id"] for row in client.get(url).json() if row.get("duplicate")} == {
        created["id"], old_id,
    }
    updated = client.patch(f"{url}/{old_id}", json={"notes": "补充备注"})
    assert updated.status_code == 200
    assert updated.json()["notes"] == "补充备注"
    assert len(client.post(url, json={"name": "A 商家"}).json()["detail"]["matches"]) == 2


def test_concurrent_archive_creates_only_one_row():
    client = _client()
    url = "/api/v1/vendors"
    start = Barrier(2)

    def create(name):
        start.wait(timeout=5)
        return client.post(url, json={"name": name})

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(create, ("Ａ", "a")))
    assert sorted(response.status_code for response in results) == [201, 409]
    created = next(response.json() for response in results if response.status_code == 201)
    duplicate = next(response.json() for response in results if response.status_code == 409)
    assert duplicate["detail"]["matches"] == [created]
    assert client.get(url).json() == [created]


def _legacy_archive(client, archive_model, **fields):
    # 旧库可能已有重复档案，通过 ORM 模拟升级前的数据。
    with Session(client.app.state.engine) as db:
        archive = archive_model(project_id=DEFAULT_PROJECT_ID, **fields)
        db.add(archive)
        db.flush()
        archive_id = archive.id
        db.commit()
    return archive_id


def _merge(client, archive_type, source_id, target_id, *, allow_distinct=False):
    return client.post(
        f"/api/v1/archives/{archive_type}/merge",
        json={
            "source_id": source_id, "target_id": target_id,
            **({"allow_distinct": True} if allow_distinct else {}),
        },
    )


def _record_issue(client, **fields):
    response = client.post(
        "/api/v1/records/direct",
        json=creation_payload(client, {
            "record_type": "issue", "status": "pending", "severity": "low",
            "title": "核对现场尺寸", "phenomenon": "确认柜体预留宽度", **fields,
        }),
    )
    assert response.status_code == 201, response.text
    return _get_record(client, response.json()["id"])


def _get_record(client, record_id):
    response = client.get(f"/api/v1/records/{record_id}")
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize(("archive_type", "field", "extra"), [
    ("spaces", "space_ids", {"kind": "room"}),
    ("materials", "material_ids", {}),
    ("participants", "participant_ids", {}),
    ("stages", "stage_id", {}),
])
def test_archive_split_only_moves_selected_records(archive_type, field, extra):
    client = _client()
    url = f"/api/v1/{archive_type}"
    old = client.post(url, json={"name": "旧档案", **extra}).json()
    other = client.post(url, json={"name": "也已关联", **extra}).json()
    multiple = field.endswith("_ids")
    previous = [old["id"], other["id"]] if multiple else old["id"]
    first = _record_issue(client, **{field: previous})
    second = _record_issue(client, **{field: previous})
    base = f"/api/v1/archives/{archive_type}/{old['id']}"
    listing = client.get(f"{base}/split-records")
    assert listing.status_code == 200
    assert {row["id"] for row in listing.json()} == {first["id"], second["id"]}
    body = {"archive": {"name": "新档案", **extra},
            "records": [{"id": first["id"], "version": first["version"]}]}
    duplicate = client.post(f"{base}/split", json={**body, "archive": {"name": "旧档案", **extra}})
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "archive_duplicate"
    stale_version = {**body, "records": [{"id": first["id"], "version": first["version"] + 1}]}
    assert client.post(f"{base}/split", json=stale_version).status_code == 409
    assert all(row["name"] != "新档案" for row in client.get(url).json())
    split = client.post(f"{base}/split", json=body)
    assert split.status_code == 201, split.text
    item = split.json()["item"]
    assert split.json()["moved_record_count"] == 1
    assert item["name"] == "新档案"
    updated = _get_record(client, first["id"])
    if multiple:
        assert set(updated[field]) == {item["id"], other["id"]}
    else:
        assert updated[field] == item["id"]
    assert updated["version"] == first["version"] + 1
    assert _get_record(client, second["id"]) == second
    assert {row["id"] for row in client.get(url).json()} >= {old["id"], item["id"]}
    stale = client.post(f"{base}/split", json={**body, "archive": {"name": "不应创建", **extra}})
    assert stale.status_code == 409
    assert stale.json()["detail"]["code"] == "archive_split_changed"
    assert all(row["name"] != "不应创建" for row in client.get(url).json())
    with Session(client.app.state.engine) as db:
        entry = db.scalar(select(AuditEntry).where(
            AuditEntry.action == "split", AuditEntry.target_id == old["id"],
        ))
        assert entry.after_json["record_ids"] == [first["id"]]


def test_vendor_split_requires_payment_and_all_refunds():
    client = _client()
    payment = _payment(client)
    refund_a = _refund(client, payment)["refund"]
    refund_b = _refund(client, payment)["refund"]
    old_id = payment["vendor_id"]
    base = f"/api/v1/archives/vendors/{old_id}"
    listed = client.get(f"{base}/split-records").json()
    ids = {payment["id"], refund_a["id"], refund_b["id"]}
    assert {row["id"] for row in listed} == ids
    for row in listed:
        assert set(row["required_record_ids"]) == ids - {row["id"]}
        assert row["blocked_reason"] is None
    all_versions = [{"id": row["id"], "version": row["version"]} for row in listed]
    body = {"archive": {"name": "同一交易的新商家"}, "records": all_versions[:-1]}
    partial = client.post(f"{base}/split", json=body)
    assert partial.status_code == 409
    assert partial.json()["detail"]["code"] == "archive_split_refund_group"
    assert len(client.get("/api/v1/vendors").json()) == 1
    split = client.post(f"{base}/split", json={**body, "records": all_versions})
    assert split.status_code == 201, split.text
    target_id = split.json()["item"]["id"]
    assert split.json()["moved_record_count"] == 3
    for row in listed:
        updated = _get_record(client, row["id"])
        assert updated["version"] == row["version"] + 1
        assert updated["vendor_id"] == target_id
        if row["id"] != payment["id"]:
            assert updated["refund_of_record_id"] == payment["id"]
    assert _get_record(client, payment["id"])["refundable_minor"] == 4000


def test_edit_archive_rejects_null_required_fields_and_orphaning_last_root_house():
    client = _client()
    root = client.post("/api/v1/spaces", json={"name": "测试根房屋", "kind": "house"}).json()
    endpoint = f"/api/v1/spaces/{root['id']}"
    other_space = client.post("/api/v1/spaces", json={"name": "孤立房间", "kind": "room"}).json()
    assert client.patch(endpoint, json={"name": None}).status_code == 422
    assert client.patch(endpoint, json={"kind": None}).status_code == 422
    assert client.patch(endpoint, json={"kind": "room"}).status_code == 409
    assert client.patch(endpoint, json={"parent_id": other_space["id"]}).status_code == 409
    renamed = client.patch(endpoint, json={"name": "根房屋新名称"})
    assert renamed.status_code == 200, renamed.text
    stage = client.post("/api/v1/stages", json={"name": "额外阶段"}).json()
    endpoint = f"/api/v1/stages/{stage['id']}"
    assert client.patch(endpoint, json={"name": None}).status_code == 422
    assert client.patch(endpoint, json={"sort_order": None}).status_code == 422


def test_split_space_leaves_children_and_unconfirmed_candidates_at_original_archive():
    client = _client()
    url = "/api/v1/spaces"
    old_id = client.post(url, json={"name": "原空间", "kind": "room"}).json()["id"]
    child = client.post(url, json={"name": "柜子", "kind": "component", "parent_id": old_id}).json()
    selected = _record_issue(client, space_ids=[old_id])
    source = client.post("/api/v1/sources", json={"original_text": "今天去现场查看。"}).json()
    bundle = client.post(f"/api/v1/sources/{source['id']}/extractions?engine=local").json()
    with Session(client.app.state.engine) as db:
        stored = db.get(CandidateBundle, bundle["id"])
        payload = stored.bundle_json
        first, *rest = payload["suggestions"]
        first = {**first, "payload": {**first["payload"], "space_ids": [old_id]}}
        stored.bundle_json = {**payload, "suggestions": [first, *rest]}
        db.commit()
    response = client.post(f"/api/v1/archives/spaces/{old_id}/split", json={
        "archive": {"name": "拆出的空间", "kind": "room"},
        "records": [{"id": selected["id"], "version": selected["version"]}],
    })
    assert response.status_code == 201, response.text
    assert next(row for row in client.get(url).json() if row["id"] == child["id"]) == child
    path = f"/api/v1/candidate-bundles/{bundle['id']}"
    current_bundle = client.get(path).json()
    assert current_bundle["version"] == bundle["version"]
    assert current_bundle["suggestions"][0]["payload"]["space_ids"] == [old_id]


@pytest.mark.parametrize("distinct", [False, True])
def test_merge_two_referenced_vendors_preserves_ledger_and_rejects_stale_edit(distinct):
    client = _client()
    source_name = "绿联" if distinct else "ＡＢ　石膏线"
    target_name = "网购商家" if distinct else "ab 石膏线"
    target = client.post("/api/v1/vendors", json={
        "name": target_name, "contact": "门店电话 123", "notes": "展厅报价",
    }).json()
    source_id = _legacy_archive(
        client, Vendor, name=source_name, contact="施工电话 456", notes="安装备注",
    )

    def payment(vendor_id, amount_minor):
        response = client.post("/api/v1/records/direct", json=creation_payload(client, {
            "record_type": "ledger", "title": "石膏线付款", "status": "paid",
            "ledger_kind": "payment", "direction": "expense", "payment_kind": "full",
            "vendor_id": vendor_id, "amount_minor": amount_minor, "occurred_date": "2026-11-27",
        }))
        assert response.status_code == 201, response.text
        return _get_record(client, response.json()["id"])

    from_source = payment(source_id, 15000)
    from_target = payment(target["id"], 8000)
    for vendor_id in (source_id, target["id"]):
        assert client.delete(f"/api/v1/vendors/{vendor_id}").status_code == 409

    source = client.post("/api/v1/sources", json={"original_text": "今天付了150元材料款。"})
    assert source.status_code == 201, source.text
    extraction = client.post(f"/api/v1/sources/{source.json()['id']}/extractions?engine=local")
    assert extraction.status_code == 201, extraction.text
    bundle_id = extraction.json()["id"]
    with Session(client.app.state.engine) as db:
        bundle = db.get(CandidateBundle, bundle_id)
        content = bundle.bundle_json
        first, *rest = content["suggestions"]
        candidate = {**first, "payload": {**first["payload"], "vendor_id": source_id}}
        bundle.bundle_json = {**content, "suggestions": [candidate, *rest]}
        version = bundle.version
        db.commit()

    merged = _merge(client, "vendors", source_id, target["id"], allow_distinct=distinct)
    assert merged.status_code == 200, merged.text
    result = merged.json()
    assert result["moved_record_count"] == 1
    assert result["item"]["id"] == target["id"]
    assert result["item"]["name"] == target_name
    assert result["item"]["contact"] == target["contact"]
    for text in ("展厅报价", "安装备注", "施工电话 456"):
        assert text in result["item"]["notes"]
    vendors = client.get("/api/v1/vendors").json()
    assert [vendor["id"] for vendor in vendors] == [target["id"]]
    assert not vendors[0].get("duplicate")

    moved = _get_record(client, from_source["id"])
    assert moved["vendor_id"] == target["id"]
    assert moved["version"] == from_source["version"] + 1
    assert moved["amount_minor"] == from_source["amount_minor"]
    assert moved["source_refs"] == from_source["source_refs"]
    assert _get_record(client, from_target["id"]) == from_target
    ledger = client.get("/api/v1/ledger/summary").json()
    assert ledger["analytics"]["vendor_distribution"] == [
        {"key": target_name, "label": target_name, "value": 23000},
    ]
    candidate_bundle = client.get(f"/api/v1/candidate-bundles/{bundle_id}").json()
    assert candidate_bundle["version"] == version + 1
    assert candidate_bundle["suggestions"][0]["payload"]["vendor_id"] == target["id"]
    stale = client.patch(f"/api/v1/records/{moved['id']}", json={
        "record_type": "ledger", "expected_version": from_source["version"], "vendor_id": source_id,
    })
    assert stale.status_code == 409
    assert stale.json()["detail"]["code"] == "record_version_conflict"

    with Session(client.app.state.engine) as db:
        audit = db.scalars(select(AuditEntry).where(
            AuditEntry.action == "merge", AuditEntry.target_table == "vendors",
        )).one()
        assert audit.target_id == audit.before_json["id"] == source_id
        assert audit.before_json["name"] == source_name
        assert audit.after_json["retained_archive"]["id"] == target["id"]
        assert audit.after_json["record_ids"] == [from_source["id"]]
        assert audit.after_json["candidate_bundle_ids"] == [bundle_id]


@pytest.mark.parametrize(
    ("archive_type", "model", "field", "identity"),
    [
        ("materials", Material, "material_ids", {"model": "A12", "color": "白"}),
        ("participants", Participant, "participant_ids", {"contact": "123"}),
    ],
)
def test_archive_merge_deduplicates_multi_value_record_links(archive_type, model, field, identity):
    client = _client()
    record_context(client)
    target_id = _legacy_archive(client, model, name="ab 档案", **identity)
    source_id = _legacy_archive(client, model, name="ＡＢ　档案", **identity)
    unrelated_id = _legacy_archive(client, model, name="其他档案", **identity)
    both = _record_issue(client, **{field: [target_id, source_id, unrelated_id]})
    only_source = _record_issue(client, **{field: [source_id]})

    merged = _merge(client, archive_type, source_id, target_id)
    assert merged.status_code == 200, merged.text
    assert merged.json()["moved_record_count"] == 2
    both_after = _get_record(client, both["id"])
    assert sorted(both_after[field]) == sorted([target_id, unrelated_id])
    assert both_after["version"] == both["version"] + 1
    source_after = _get_record(client, only_source["id"])
    assert source_after[field] == [target_id]
    assert source_after["version"] == only_source["version"] + 1


def test_archive_merge_rewrites_current_candidate_refs_and_rejects_stale_reviews():
    client = _client()
    record_context(client)
    target_id = _legacy_archive(client, Material, name="ab 花砖")
    source_id = _legacy_archive(client, Material, name="ＡＢ　花砖")
    unrelated_id = _legacy_archive(client, Material, name="其他花砖")
    source = client.post("/api/v1/sources", json={"original_text": "今天去现场查看。"})
    assert source.status_code == 201, source.text
    extraction_url = f"/api/v1/sources/{source.json()['id']}/extractions?engine=local"
    old_extraction = client.post(extraction_url)
    current_extraction = client.post(extraction_url)
    assert old_extraction.status_code == current_extraction.status_code == 201
    old, current = old_extraction.json(), current_extraction.json()
    material_ids = [unrelated_id, source_id, target_id]
    with Session(client.app.state.engine) as db:
        # 构造旧候选中已持久化的档案选择，同时保留已被替代的候选快照。
        for extraction in (old, current):
            bundle = db.get(CandidateBundle, extraction["id"])
            content = bundle.bundle_json
            first, *rest = content["suggestions"]
            candidate = {**first, "payload": {**first["payload"], "material_ids": material_ids}}
            bundle.bundle_json = {**content, "suggestions": [candidate, *rest]}
        db.commit()

    current_url = f"/api/v1/candidate-bundles/{current['id']}"
    old_url = f"/api/v1/candidate-bundles/{old['id']}"
    before = client.get(current_url).json()
    old_snapshot = client.get(old_url).json()
    merged = _merge(client, "materials", source_id, target_id)
    assert merged.status_code == 200, merged.text
    assert merged.json()["moved_record_count"] == 0

    updated = client.get(current_url).json()
    assert updated["version"] == before["version"] + 1
    assert updated["suggestions"][0]["payload"] == {
        **before["suggestions"][0]["payload"], "material_ids": [unrelated_id, target_id],
    }
    assert old_snapshot["status"] == "superseded"
    assert client.get(old_url).json() == old_snapshot
    key = before["suggestions"][0]["key"]
    stale = {"expected_version": before["version"]}
    assert client.post(f"{current_url}/suggestions/{key}/defer", json=stale).status_code == 409
    assert client.post(
        f"{current_url}/confirm", json={**stale, "selections": [{"key": key}]},
    ).status_code == 409


def test_archive_merge_reassigns_referenced_stage_and_retains_target_order():
    client = _client()
    record_context(client)
    target_id = _legacy_archive(client, ProjectStage, name="ab 阶段", sort_order=4)
    source_id = _legacy_archive(client, ProjectStage, name="ＡＢ　阶段", sort_order=9)
    record = _record_issue(client, stage_id=source_id)

    merged = _merge(client, "stages", source_id, target_id)
    assert merged.status_code == 200, merged.text
    assert merged.json()["item"]["sort_order"] == 4
    reloaded = _get_record(client, record["id"])
    assert reloaded["stage_id"] == target_id
    assert reloaded["version"] == record["version"] + 1


@pytest.mark.parametrize("child_collision", [None, "墙面", "　墙面 "])
def test_archive_merge_reparents_spaces_or_leaves_colliding_children_intact(child_collision):
    client = _client()
    record_context(client)
    parent_id = _legacy_archive(client, Space, name="东区", kind="house")
    target_id = _legacy_archive(client, Space, name="ab 房间", kind="room", parent_id=parent_id)
    source_id = _legacy_archive(client, Space, name="ＡＢ　房间", kind="room", parent_id=parent_id)
    child_id = _legacy_archive(client, Space, name="墙面", kind="surface", parent_id=source_id)
    if child_collision:
        _legacy_archive(client, Space, name=child_collision, kind="surface", parent_id=target_id)
    record = _record_issue(client, space_ids=[target_id, source_id, child_id])

    merged = _merge(client, "spaces", source_id, target_id)
    rows = {row["id"]: row for row in client.get("/api/v1/spaces").json()}
    reloaded = _get_record(client, record["id"])
    if child_collision:
        assert merged.status_code == 409, merged.text
        assert source_id in rows
        assert rows[child_id]["parent_id"] == source_id
        assert reloaded == record
    else:
        assert merged.status_code == 200, merged.text
        assert source_id not in rows
        assert rows[child_id]["parent_id"] == target_id
        assert sorted(reloaded["space_ids"]) == sorted([target_id, child_id])
        assert reloaded["version"] == record["version"] + 1


def test_archive_merge_rejects_distinct_specs_self_and_missing_target():
    client = _client()
    first = client.post("/api/v1/materials", json={"name": "地砖", "model": "01"}).json()
    second = client.post("/api/v1/materials", json={"name": "地砖", "model": "02"}).json()
    assert _merge(client, "materials", first["id"], second["id"]).status_code == 409
    same = _merge(client, "materials", first["id"], first["id"], allow_distinct=True)
    missing = _merge(client, "materials", first["id"], "missing", allow_distinct=True)
    assert same.status_code == 409
    assert missing.status_code == 404
    assert {row["id"] for row in client.get("/api/v1/materials").json()} == {
        first["id"], second["id"],
    }


def test_explicit_material_merge_keeps_target_specs_and_retains_source_values_in_notes():
    client = _client()
    source = client.post("/api/v1/materials", json={
        "name": "釉面砖", "model": "02", "brand": "来源品牌", "notes": "来源规格备注",
    }).json()
    target = client.post("/api/v1/materials", json={"name": "地砖", "model": "01"}).json()
    another = client.post("/api/v1/materials", json={
        "name": "地砖", "model": "01", "brand": "来源品牌",
    }).json()

    merged = _merge(client, "materials", source["id"], target["id"], allow_distinct=True)
    assert merged.status_code == 200, merged.text
    item = merged.json()["item"]
    assert (item["id"], item["name"], item["model"], item["brand"]) == (
        target["id"], "地砖", "01", None,
    )
    assert all(value in item["notes"] for value in ("来源规格备注", "型号：02", "品牌：来源品牌"))
    remaining = {row["id"]: row for row in client.get("/api/v1/materials").json()}
    assert remaining == {target["id"]: item, another["id"]: another}


def test_explicit_space_merge_rejects_descendant_and_allows_ancestor():
    client = _client()
    record_context(client)
    target_id = _legacy_archive(client, Space, name="楼上", kind="room")
    source_id = _legacy_archive(client, Space, name="储物间", kind="room", parent_id=target_id)
    child_id = _legacy_archive(client, Space, name="储物间", kind="room", parent_id=source_id)
    descendant_id = _legacy_archive(client, Space, name="内间", kind="room", parent_id=child_id)
    record = _record_issue(client, space_ids=[source_id, child_id])

    blocked = _merge(client, "spaces", source_id, descendant_id, allow_distinct=True)
    assert blocked.status_code == 400, blocked.text
    assert "循环" in blocked.json()["detail"]
    assert _get_record(client, record["id"]) == record

    merged = _merge(client, "spaces", source_id, target_id, allow_distinct=True)
    assert merged.status_code == 200, merged.text
    rows = {row["id"]: row for row in client.get("/api/v1/spaces").json()}
    assert source_id not in rows
    assert rows[child_id]["parent_id"] == target_id
    assert rows[descendant_id]["parent_id"] == child_id
    assert set(_get_record(client, record["id"])["space_ids"]) == {target_id, child_id}


def test_explicit_space_merge_rejects_different_kind_and_removing_last_root_house():
    client = _client()
    record_context(client)
    root_id = _legacy_archive(client, Space, name="主屋", kind="house")
    room_id = _legacy_archive(client, Space, name="附属区", kind="room")
    nonroot_id = _legacy_archive(client, Space, name="分屋", kind="house", parent_id=room_id)
    before = client.get("/api/v1/spaces").json()

    wrong_kind = _merge(client, "spaces", root_id, room_id, allow_distinct=True)
    assert wrong_kind.status_code == 409
    assert "类型不同" in wrong_kind.json()["detail"]
    last_root = _merge(client, "spaces", root_id, nonroot_id, allow_distinct=True)
    assert last_root.status_code == 409
    assert "最后一个根房屋" in last_root.json()["detail"]
    assert client.get("/api/v1/spaces").json() == before
