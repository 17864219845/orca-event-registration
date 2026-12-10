# ruff: noqa: F811  # pytest 夹具通过导入注册，测试参数同名属正常用法
"""活动 CRUD、列表作用域、详情可见性、字段锁定与审计（03 #13–#17）。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from app.core.enums import EventStatus, RegistrationStatus, UserRole
from tests.factories import make_user
from tests.test_events_support import (  # noqa: F401
    add_registration,
    application,
    client,
    event_store,
    event_uow,
    make_event,
    make_registration,
)

API = "/api/v1/events"


def _category(store, name: str = "培训"):
    return next(c for c in store.categories.values() if c.name == name)


def _put(store, event):
    store.events[event.id] = event
    return event


def _payload(category_id, **overrides) -> dict:
    start = datetime.now(UTC) + timedelta(days=7)
    data = {
        "title": "2026 年第四季度安全生产培训",
        "description": "面向全体员工的安全生产专题培训，含消防演练。",
        "category_id": str(category_id),
        "start_at": start.isoformat(),
        "end_at": (start + timedelta(hours=2, minutes=30)).isoformat(),
        "location": "总部大楼 3 层多功能厅",
        "capacity": 80,
        "registration_deadline": (start - timedelta(days=2)).isoformat(),
    }
    data.update(overrides)
    return data


# --------------------------------------------------------------------- 列表


async def test_list_requires_authentication(client) -> None:
    response = await client.get(API)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_TOKEN_INVALID"


async def test_participant_list_only_sees_published_and_finished(
    client, event_store, participant, organizer, auth_header
) -> None:
    category = _category(event_store)
    draft = _put(
        event_store, make_event(category=category, organizer=organizer, title="草稿")
    )
    published = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.PUBLISHED,
            title="已发布",
        ),
    )
    finished = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.FINISHED,
            title="已结束",
        ),
    )
    cancelled = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.CANCELLED,
            title="已取消",
        ),
    )

    response = await client.get(API, headers=auth_header(participant))

    assert response.status_code == 200
    ids = {item["id"] for item in response.json()["data"]}
    assert ids == {str(published.id), str(finished.id)}
    assert str(draft.id) not in ids and str(cancelled.id) not in ids


async def test_organizer_list_sees_own_all_and_others_public(
    client, event_store, organizer, participant, auth_header
) -> None:
    category = _category(event_store)
    own_draft = _put(
        event_store, make_event(category=category, organizer=organizer, title="我的草稿")
    )
    own_cancelled = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.CANCELLED,
            title="我的已取消",
        ),
    )
    other_published = _put(
        event_store,
        make_event(
            category=category,
            organizer=participant,
            status=EventStatus.PUBLISHED,
            title="他人已发布",
        ),
    )
    other_draft = _put(
        event_store,
        make_event(category=category, organizer=participant, title="他人草稿"),
    )

    response = await client.get(API, headers=auth_header(organizer))

    assert response.status_code == 200
    ids = {item["id"] for item in response.json()["data"]}
    assert ids == {str(own_draft.id), str(own_cancelled.id), str(other_published.id)}
    assert str(other_draft.id) not in ids


async def test_admin_list_sees_everything(
    client, event_store, organizer, admin, auth_header
) -> None:
    category = _category(event_store)
    events = [
        _put(event_store, make_event(category=category, organizer=organizer)),
        _put(
            event_store,
            make_event(
                category=category,
                organizer=organizer,
                status=EventStatus.CANCELLED,
            ),
        ),
    ]

    response = await client.get(API, headers=auth_header(admin))

    assert response.status_code == 200
    assert {item["id"] for item in response.json()["data"]} == {
        str(event.id) for event in events
    }


async def test_list_filters_and_default_sort(
    client, event_store, organizer, participant, auth_header
) -> None:
    category = _category(event_store)
    other_category = _category(event_store, "会议")
    base = datetime.now(UTC) + timedelta(days=10)
    later = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.PUBLISHED,
            title="安全培训",
            start_at=base + timedelta(days=3),
        ),
    )
    earlier = _put(
        event_store,
        make_event(
            category=other_category,
            organizer=organizer,
            status=EventStatus.PUBLISHED,
            title="季度会议",
            start_at=base,
        ),
    )

    response = await client.get(
        API,
        params={
            "status": "published",
            "category_id": str(category.id),
            "q": "安全",
            "start_from": (base - timedelta(days=1)).isoformat(),
            "start_to": (base + timedelta(days=5)).isoformat(),
        },
        headers=auth_header(participant),
    )

    assert response.status_code == 200
    assert [item["id"] for item in response.json()["data"]] == [str(later.id)]
    assert earlier.id != later.id

    all_published = await client.get(
        f"{API}?status=published&sort=start_at", headers=auth_header(participant)
    )
    assert [item["id"] for item in all_published.json()["data"]] == [
        str(earlier.id),
        str(later.id),
    ]


async def test_list_mine_only_applies_to_organizer_and_admin(
    client, event_store, organizer, participant, auth_header
) -> None:
    category = _category(event_store)
    own = _put(event_store, make_event(category=category, organizer=organizer))
    other = _put(
        event_store,
        make_event(
            category=category,
            organizer=participant,
            status=EventStatus.PUBLISHED,
        ),
    )

    organizer_view = await client.get(
        f"{API}?mine=true", headers=auth_header(organizer)
    )
    assert {item["id"] for item in organizer_view.json()["data"]} == {str(own.id)}

    # participant 的 mine 被忽略，仍按其可见作用域返回。
    participant_view = await client.get(
        f"{API}?mine=true", headers=auth_header(participant)
    )
    assert {item["id"] for item in participant_view.json()["data"]} == {str(other.id)}


async def test_list_pagination_and_unknown_sort(
    client, event_store, organizer, participant, auth_header
) -> None:
    category = _category(event_store)
    base = datetime.now(UTC) + timedelta(days=5)
    for index in range(3):
        _put(
            event_store,
            make_event(
                category=category,
                organizer=organizer,
                status=EventStatus.PUBLISHED,
                title=f"活动{index}",
                start_at=base + timedelta(days=index),
            ),
        )

    page = await client.get(
        f"{API}?page=2&page_size=2", headers=auth_header(participant)
    )
    body = page.json()
    assert len(body["data"]) == 1
    assert body["meta"] == {
        "page": 2,
        "page_size": 2,
        "total": 3,
        "total_pages": 2,
    }

    bad_sort = await client.get(
        f"{API}?sort=description", headers=auth_header(participant)
    )
    assert bad_sort.status_code == 422
    assert bad_sort.json()["error"]["code"] == "VALIDATION_ERROR"


# --------------------------------------------------------------------- 创建


async def test_create_event_success_writes_audit(
    client, event_store, event_uow, organizer, auth_header
) -> None:
    category = _category(event_store)

    response = await client.post(
        API, headers=auth_header(organizer), json=_payload(category.id)
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["status"] == "draft"
    assert data["category"] == {"id": str(category.id), "name": "培训"}
    assert data["organizer"] == {
        "id": str(organizer.id),
        "display_name": "张组织",
    }
    assert data["active_count"] == 0
    assert data["registration_open"] is False
    assert data["registration_closed_reason"] == "not_published"
    assert data["is_registered"] is False
    assert data["my_registration"] is None
    assert data["published_at"] is None

    assert event_uow.commit_calls == 1
    log = event_store.audit_logs[0]
    assert log.action == "event.create"
    assert log.resource_type == "event"
    assert log.resource_id == UUID(data["id"])
    assert log.actor_id == organizer.id
    assert log.detail["title"] == "2026 年第四季度安全生产培训"


async def test_create_event_naive_time_is_shanghai(
    client, event_store, organizer, auth_header
) -> None:
    category = _category(event_store)
    payload = _payload(
        category.id,
        start_at="2026-12-10T14:00",
        end_at="2026-12-10T16:30",
        registration_deadline="2026-12-08T18:00",
    )

    response = await client.post(
        API, headers=auth_header(organizer), json=payload
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["start_at"] == "2026-12-10T14:00:00+08:00"
    assert data["end_at"] == "2026-12-10T16:30:00+08:00"
    assert data["registration_deadline"] == "2026-12-08T18:00:00+08:00"


async def test_create_event_rejects_invalid_time_order(
    client, event_store, organizer, auth_header
) -> None:
    category = _category(event_store)
    payload = _payload(
        category.id,
        start_at="2026-12-10T14:00:00+08:00",
        end_at="2026-12-10T13:00:00+08:00",
        registration_deadline="2026-12-08T18:00:00+08:00",
    )

    response = await client.post(
        API, headers=auth_header(organizer), json=payload
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "EVENT_TIME_INVALID"


async def test_create_event_deadline_after_start_returns_time_invalid(
    client, event_store, organizer, auth_header
) -> None:
    category = _category(event_store)
    payload = _payload(
        category.id,
        registration_deadline="2026-12-11T18:00:00+08:00",
    )

    response = await client.post(
        API, headers=auth_header(organizer), json=payload
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "EVENT_TIME_INVALID"
    assert error["details"]["fields"][0]["field"] == "registration_deadline"


async def test_create_event_category_checks(
    client, event_store, organizer, auth_header
) -> None:
    inactive = _category(event_store, "历史分类")

    inactive_response = await client.post(
        API, headers=auth_header(organizer), json=_payload(inactive.id)
    )
    assert inactive_response.status_code == 409
    assert inactive_response.json()["error"]["code"] == "CATEGORY_INACTIVE"

    missing_response = await client.post(
        API, headers=auth_header(organizer), json=_payload(uuid4())
    )
    assert missing_response.status_code == 404
    assert missing_response.json()["error"]["code"] == "NOT_FOUND"


async def test_create_event_requires_organizer_or_admin(
    client, event_store, participant, auth_header
) -> None:
    category = _category(event_store)

    response = await client.post(
        API, headers=auth_header(participant), json=_payload(category.id)
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


async def test_create_event_validates_body(
    client, event_store, organizer, auth_header
) -> None:
    category = _category(event_store)
    payload = _payload(category.id, capacity=0)

    response = await client.post(
        API, headers=auth_header(organizer), json=payload
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


# --------------------------------------------------------------------- 详情


async def test_participant_detail_published_with_registration_fields(
    client, event_store, organizer, participant, auth_header
) -> None:
    category = _category(event_store)
    event = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.PUBLISHED,
            capacity=10,
        ),
    )
    add_registration(
        event_store, make_registration(event=event, user=participant)
    )
    add_registration(
        event_store,
        make_registration(
            event=event,
            user=make_user(username="other01", password="OtherPass123"),
        ),
    )

    response = await client.get(
        f"{API}/{event.id}", headers=auth_header(participant)
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["active_count"] == 2
    assert data["registration_open"] is True
    assert data["registration_closed_reason"] is None
    assert data["is_registered"] is True
    assert data["my_registration"]["status"] == "registered"
    assert data["my_registration"]["checked_in_by"] is None


async def test_detail_my_registration_checked_in_by_object(
    client, event_store, organizer, participant, auth_header
) -> None:
    category = _category(event_store)
    event = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.PUBLISHED,
        ),
    )
    add_registration(
        event_store,
        make_registration(
            event=event,
            user=participant,
            status=RegistrationStatus.CHECKED_IN,
            checked_in_by=organizer,
        ),
    )

    response = await client.get(
        f"{API}/{event.id}", headers=auth_header(participant)
    )

    assert response.status_code == 200
    my_registration = response.json()["data"]["my_registration"]
    assert my_registration["status"] == "checked_in"
    assert my_registration["checked_in_by"] == {
        "id": str(organizer.id),
        "username": "organizer01",
        "display_name": "张组织",
    }


async def test_detail_closed_reasons(
    client, event_store, organizer, participant, auth_header
) -> None:
    category = _category(event_store)
    now = datetime.now(UTC)

    deadline_passed = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.PUBLISHED,
            start_at=now + timedelta(hours=1),
            end_at=now + timedelta(hours=3),
            registration_deadline=now - timedelta(hours=1),
        ),
    )
    started = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.PUBLISHED,
            start_at=now - timedelta(hours=1),
            end_at=now + timedelta(hours=1),
            registration_deadline=now - timedelta(days=1),
        ),
    )
    full = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.PUBLISHED,
            capacity=1,
        ),
    )
    add_registration(event_store, make_registration(event=full, user=participant))

    for event, reason in (
        (deadline_passed, "deadline_passed"),
        (started, "started"),
        (full, "full"),
    ):
        response = await client.get(
            f"{API}/{event.id}", headers=auth_header(participant)
        )
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["registration_closed_reason"] == reason
        assert data["registration_open"] is False


async def test_detail_visibility_rules(
    client, event_store, organizer, participant, auth_header
) -> None:
    category = _category(event_store)
    other_organizer = make_user(
        username="organizer02",
        password="Organizer2Pass123",
        role=UserRole.ORGANIZER,
        display_name="李组织",
    )
    event_store.users[other_organizer.id] = other_organizer

    draft = _put(event_store, make_event(category=category, organizer=organizer))
    other_draft = _put(
        event_store, make_event(category=category, organizer=other_organizer)
    )
    cancelled = _put(
        event_store,
        make_event(
            category=category,
            organizer=other_organizer,
            status=EventStatus.CANCELLED,
        ),
    )
    finished = _put(
        event_store,
        make_event(
            category=category,
            organizer=other_organizer,
            status=EventStatus.FINISHED,
        ),
    )

    # 本人草稿可见；他人草稿 403。
    own = await client.get(f"{API}/{draft.id}", headers=auth_header(organizer))
    assert own.status_code == 200
    foreign = await client.get(
        f"{API}/{other_draft.id}", headers=auth_header(organizer)
    )
    assert foreign.status_code == 403

    # 参与者：草稿 403；已结束 200；未报名的已取消 403。
    assert (
        await client.get(f"{API}/{draft.id}", headers=auth_header(participant))
    ).status_code == 403
    assert (
        await client.get(f"{API}/{finished.id}", headers=auth_header(participant))
    ).status_code == 200
    no_registration = await client.get(
        f"{API}/{cancelled.id}", headers=auth_header(participant)
    )
    assert no_registration.status_code == 403

    # 有报名记录（任意状态）的已取消活动可只读查看并返回 cancel_reason。
    add_registration(
        event_store,
        make_registration(
            event=cancelled,
            user=participant,
            status=RegistrationStatus.CANCELLED,
        ),
    )
    with_registration = await client.get(
        f"{API}/{cancelled.id}", headers=auth_header(participant)
    )
    assert with_registration.status_code == 200
    assert with_registration.json()["data"]["cancel_reason"] == "场地临时检修"


async def test_detail_missing_or_deleted_returns_404(
    client, event_store, organizer, admin, auth_header
) -> None:
    category = _category(event_store)
    deleted = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            deleted_at=datetime.now(UTC),
        ),
    )

    missing = await client.get(f"{API}/{uuid4()}", headers=auth_header(admin))
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"

    hidden = await client.get(f"{API}/{deleted.id}", headers=auth_header(admin))
    assert hidden.status_code == 404


# --------------------------------------------------------------------- 编辑


async def test_update_draft_all_fields_and_audit(
    client, event_store, event_uow, organizer, auth_header
) -> None:
    category = _category(event_store)
    event = _put(event_store, make_event(category=category, organizer=organizer))
    new_start = datetime.now(UTC) + timedelta(days=20)
    payload = {
        "title": "改期后的培训",
        "description": "新描述",
        "location": "新地点",
        "capacity": 120,
        "start_at": new_start.isoformat(),
        "end_at": (new_start + timedelta(hours=1)).isoformat(),
        "registration_deadline": (new_start - timedelta(days=1)).isoformat(),
    }

    response = await client.patch(
        f"{API}/{event.id}", headers=auth_header(organizer), json=payload
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["title"] == "改期后的培训"
    assert data["location"] == "新地点"
    assert data["capacity"] == 120
    log = event_store.audit_logs[0]
    assert log.action == "event.update"
    assert log.detail["title"] == "改期后的培训"
    assert log.detail["capacity"] == 120
    assert event_uow.commit_calls == 1


async def test_published_locked_fields(
    client, event_store, organizer, auth_header
) -> None:
    category = _category(event_store)
    event = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.PUBLISHED,
            location="原地点",
        ),
    )

    changed = await client.patch(
        f"{API}/{event.id}",
        headers=auth_header(organizer),
        json={
            "location": "新地点",
            "start_at": (datetime.now(UTC) + timedelta(days=30)).isoformat(),
        },
    )
    assert changed.status_code == 409
    error = changed.json()["error"]
    assert error["code"] == "EVENT_FIELD_LOCKED"
    locked = {item["field"] for item in error["details"]["fields"]}
    assert locked == {"location", "start_at"}

    # 提交原值不报错（前端整表提交场景）。
    same = await client.patch(
        f"{API}/{event.id}",
        headers=auth_header(organizer),
        json={
            "location": event.location,
            "start_at": event.start_at.isoformat(),
            "end_at": event.end_at.isoformat(),
            "registration_deadline": event.registration_deadline.isoformat(),
        },
    )
    assert same.status_code == 200


async def test_published_allowed_fields_and_capacity_floor(
    client, event_store, organizer, participant, auth_header
) -> None:
    category = _category(event_store)
    meeting = _category(event_store, "会议")
    event = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.PUBLISHED,
            capacity=10,
        ),
    )
    add_registration(event_store, make_registration(event=event, user=participant))

    updated = await client.patch(
        f"{API}/{event.id}",
        headers=auth_header(organizer),
        json={"title": "新标题", "description": None, "category_id": str(meeting.id)},
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["category"]["name"] == "会议"
    assert updated.json()["data"]["description"] is None

    below = await client.patch(
        f"{API}/{event.id}",
        headers=auth_header(organizer),
        json={"capacity": 0},
    )
    assert below.status_code == 422  # 容量必须 ≥1

    below_active = await client.patch(
        f"{API}/{event.id}",
        headers=auth_header(organizer),
        json={"capacity": 0},
    )
    assert below_active.status_code == 422


async def test_capacity_below_registered_returns_409(
    client, event_store, organizer, participant, auth_header
) -> None:
    category = _category(event_store)
    event = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.PUBLISHED,
            capacity=10,
        ),
    )
    add_registration(event_store, make_registration(event=event, user=participant))
    add_registration(
        event_store,
        make_registration(
            event=event,
            user=make_user(username="other02", password="OtherPass123"),
        ),
    )

    response = await client.patch(
        f"{API}/{event.id}",
        headers=auth_header(organizer),
        json={"capacity": 1},
    )

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "EVENT_CAPACITY_BELOW_REGISTERED"
    assert error["details"] == {"capacity": 1, "active_count": 2}


async def test_terminal_states_cannot_be_edited(
    client, event_store, organizer, auth_header
) -> None:
    category = _category(event_store)
    for status in (EventStatus.CANCELLED, EventStatus.FINISHED):
        event = _put(
            event_store,
            make_event(category=category, organizer=organizer, status=status),
        )
        response = await client.patch(
            f"{API}/{event.id}",
            headers=auth_header(organizer),
            json={"title": "不应成功"},
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "EVENT_STATUS_INVALID"


async def test_update_permissions_and_missing(
    client, event_store, organizer, participant, auth_header
) -> None:
    category = _category(event_store)
    other_organizer = make_user(
        username="organizer03",
        password="Organizer3Pass123",
        role=UserRole.ORGANIZER,
    )
    event_store.users[other_organizer.id] = other_organizer
    event = _put(event_store, make_event(category=category, organizer=other_organizer))

    organizer_response = await client.patch(
        f"{API}/{event.id}",
        headers=auth_header(organizer),
        json={"title": "越权"},
    )
    assert organizer_response.status_code == 403

    participant_response = await client.patch(
        f"{API}/{event.id}",
        headers=auth_header(participant),
        json={"title": "越权"},
    )
    assert participant_response.status_code == 403

    missing = await client.patch(
        f"{API}/{uuid4()}",
        headers=auth_header(organizer),
        json={"title": "不存在"},
    )
    assert missing.status_code == 404


async def test_update_category_inactive_only_when_changed(
    client, event_store, organizer, auth_header
) -> None:
    category = _category(event_store)
    inactive = _category(event_store, "历史分类")
    event = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.PUBLISHED,
        ),
    )

    changed = await client.patch(
        f"{API}/{event.id}",
        headers=auth_header(organizer),
        json={"category_id": str(inactive.id)},
    )
    assert changed.status_code == 409
    assert changed.json()["error"]["code"] == "CATEGORY_INACTIVE"

    # 保持原分类（即使后来停用）不校验启用状态。
    category.is_active = False
    same = await client.patch(
        f"{API}/{event.id}",
        headers=auth_header(organizer),
        json={"category_id": str(category.id)},
    )
    assert same.status_code == 200


# --------------------------------------------------------------------- 删除


async def test_delete_draft_soft_deletes_and_audits(
    client, event_store, event_uow, organizer, auth_header
) -> None:
    category = _category(event_store)
    event = _put(event_store, make_event(category=category, organizer=organizer))

    response = await client.delete(
        f"{API}/{event.id}", headers=auth_header(organizer)
    )

    assert response.status_code == 204
    assert response.content == b""
    assert event.deleted_at is not None
    assert event_store.audit_logs[0].action == "event.delete"
    assert event_uow.commit_calls == 1


async def test_delete_published_returns_status_invalid(
    client, event_store, organizer, auth_header
) -> None:
    category = _category(event_store)
    event = _put(
        event_store,
        make_event(
            category=category,
            organizer=organizer,
            status=EventStatus.PUBLISHED,
        ),
    )

    response = await client.delete(
        f"{API}/{event.id}", headers=auth_header(organizer)
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EVENT_STATUS_INVALID"


async def test_delete_permissions_and_missing(
    client, event_store, organizer, participant, auth_header
) -> None:
    category = _category(event_store)
    event = _put(event_store, make_event(category=category, organizer=organizer))

    forbidden = await client.delete(
        f"{API}/{event.id}", headers=auth_header(participant)
    )
    assert forbidden.status_code == 403

    missing = await client.delete(
        f"{API}/{uuid4()}", headers=auth_header(organizer)
    )
    assert missing.status_code == 404


async def test_update_invalid_time_returns_event_time_invalid(
    client, event_store, organizer, auth_header
) -> None:
    category = _category(event_store)
    event = _put(event_store, make_event(category=category, organizer=organizer))

    response = await client.patch(
        f"{API}/{event.id}",
        headers=auth_header(organizer),
        json={
            "start_at": "2026-12-10T14:00:00+08:00",
            "end_at": "2026-12-10T13:00:00+08:00",
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "EVENT_TIME_INVALID"
