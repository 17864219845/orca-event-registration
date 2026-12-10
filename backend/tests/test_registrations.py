# ruff: noqa: F811  # pytest 夹具通过导入注册，测试参数同名属正常用法
"""报名/取消/我的报名/名单/签到/统计/导出（03 #21–#27）。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from app.core.enums import EventStatus, RegistrationStatus, UserRole
from tests.factories import make_user
from tests.registration_support import (  # noqa: F401
    application,
    client,
    export_session_factory,
    make_event,
    make_published_event,
    make_registration,
    put_registration,
    registration_store,
    registration_uow,
)

API = "/api/v1"


def _category(store, name: str = "培训"):
    return next(c for c in store.categories.values() if c.name == name)


def _events_api(event_id) -> str:
    return f"{API}/events/{event_id}"


# --------------------------------------------------------------------- 报名


async def test_register_requires_authentication(client, registration_store, organizer) -> None:
    event = make_published_event(
        registration_store, category=_category(registration_store), organizer=organizer
    )

    response = await client.post(f"{_events_api(event.id)}/registrations")

    assert response.status_code == 401


async def test_register_new_returns_201_and_audits(
    client, registration_store, registration_uow, organizer, participant, auth_header
) -> None:
    event = make_published_event(
        registration_store, category=_category(registration_store), organizer=organizer
    )

    response = await client.post(
        f"{_events_api(event.id)}/registrations", headers=auth_header(participant)
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["status"] == "registered"
    assert data["event_id"] == str(event.id)
    assert data["user"]["username"] == "participant01"
    assert data["registered_at"].endswith("+08:00")
    assert data["cancelled_at"] is None and data["checked_in_at"] is None
    log = registration_store.audit_logs[-1]
    assert log.action == "registration.create"
    assert log.actor_id == participant.id
    assert log.resource_id == UUID(data["id"])
    assert registration_uow.commit_calls == 1


async def test_register_duplicate_returns_409_with_existing_id(
    client, registration_store, organizer, participant, auth_header
) -> None:
    event = make_published_event(
        registration_store, category=_category(registration_store), organizer=organizer
    )
    existing = put_registration(
        registration_store, make_registration(event=event, user=participant)
    )

    response = await client.post(
        f"{_events_api(event.id)}/registrations", headers=auth_header(participant)
    )

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "REGISTRATION_DUPLICATED"
    assert error["details"]["registration_id"] == str(existing.id)


async def test_register_reactivates_cancelled_record_returns_200(
    client, registration_store, organizer, participant, auth_header
) -> None:
    event = make_published_event(
        registration_store, category=_category(registration_store), organizer=organizer
    )
    old_time = datetime.now(UTC) - timedelta(days=3)
    existing = put_registration(
        registration_store,
        make_registration(
            event=event,
            user=participant,
            status=RegistrationStatus.CANCELLED,
            registered_at=old_time,
        ),
    )

    response = await client.post(
        f"{_events_api(event.id)}/registrations", headers=auth_header(participant)
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["id"] == str(existing.id)
    assert data["status"] == "registered"
    assert data["cancelled_at"] is None
    assert existing.registered_at > old_time
    assert registration_store.audit_logs[-1].detail["reactivated"] is True


async def test_register_full_returns_409(
    client, registration_store, organizer, participant, admin, auth_header
) -> None:
    event = make_published_event(
        registration_store,
        category=_category(registration_store),
        organizer=organizer,
        capacity=1,
    )
    put_registration(registration_store, make_registration(event=event, user=admin))

    response = await client.post(
        f"{_events_api(event.id)}/registrations", headers=auth_header(participant)
    )

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "REGISTRATION_FULL"
    assert error["details"] == {"capacity": 1, "active_count": 1}


async def test_register_closed_after_deadline_or_start(
    client, registration_store, organizer, participant, auth_header
) -> None:
    category = _category(registration_store)
    now = datetime.now(UTC)
    deadline_passed = make_published_event(
        registration_store,
        category=category,
        organizer=organizer,
        registration_deadline=now - timedelta(minutes=1),
    )
    started = make_published_event(
        registration_store,
        category=category,
        organizer=organizer,
        start_at=now - timedelta(minutes=1),
        end_at=now + timedelta(hours=1),
        registration_deadline=now - timedelta(hours=1),
    )

    for event in (deadline_passed, started):
        response = await client.post(
            f"{_events_api(event.id)}/registrations", headers=auth_header(participant)
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "REGISTRATION_CLOSED"


async def test_register_non_published_visibility(
    client, registration_store, organizer, participant, auth_header
) -> None:
    category = _category(registration_store)
    draft = make_event(category=category, organizer=organizer)
    registration_store.events[draft.id] = draft
    cancelled = make_event(
        category=category, organizer=organizer, status=EventStatus.CANCELLED
    )
    registration_store.events[cancelled.id] = cancelled

    # 参与者看不到草稿（403），看不到未报名的已取消活动（403）。
    for event in (draft, cancelled):
        response = await client.post(
            f"{_events_api(event.id)}/registrations", headers=auth_header(participant)
        )
        assert response.status_code == 403

    # 组织者可见自己的草稿，但状态机返回 409。
    own_draft = await client.post(
        f"{_events_api(draft.id)}/registrations", headers=auth_header(organizer)
    )
    assert own_draft.status_code == 409
    assert own_draft.json()["error"]["code"] == "EVENT_NOT_PUBLISHED"

    # 有报名记录（任意状态）的参与者可见已取消活动，状态机仍 409。
    put_registration(
        registration_store,
        make_registration(
            event=cancelled,
            user=participant,
            status=RegistrationStatus.CANCELLED,
        ),
    )
    visible = await client.post(
        f"{_events_api(cancelled.id)}/registrations", headers=auth_header(participant)
    )
    assert visible.status_code == 409
    assert visible.json()["error"]["code"] == "EVENT_NOT_PUBLISHED"


# --------------------------------------------------------------------- 取消


async def test_cancel_by_owner_succeeds_and_audits(
    client, registration_store, organizer, participant, auth_header
) -> None:
    event = make_published_event(
        registration_store, category=_category(registration_store), organizer=organizer
    )
    record = put_registration(
        registration_store, make_registration(event=event, user=participant)
    )

    response = await client.post(
        f"{API}/registrations/{record.id}/cancel", headers=auth_header(participant)
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "cancelled"
    assert data["cancelled_at"].endswith("+08:00")
    log = registration_store.audit_logs[-1]
    assert log.action == "registration.cancel"
    assert log.resource_id == record.id


async def test_cancel_after_start_returns_cancel_closed(
    client, registration_store, organizer, participant, auth_header
) -> None:
    now = datetime.now(UTC)
    event = make_published_event(
        registration_store,
        category=_category(registration_store),
        organizer=organizer,
        start_at=now - timedelta(minutes=5),
        end_at=now + timedelta(hours=1),
        registration_deadline=now - timedelta(hours=1),
    )
    record = put_registration(
        registration_store, make_registration(event=event, user=participant)
    )

    response = await client.post(
        f"{API}/registrations/{record.id}/cancel", headers=auth_header(participant)
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "REGISTRATION_CANCEL_CLOSED"


async def test_cancel_checked_in_or_cancelled_returns_status_invalid(
    client, registration_store, organizer, participant, admin, auth_header
) -> None:
    event = make_published_event(
        registration_store, category=_category(registration_store), organizer=organizer
    )
    checked_in = put_registration(
        registration_store,
        make_registration(
            event=event, user=participant, status=RegistrationStatus.CHECKED_IN
        ),
    )
    cancelled = put_registration(
        registration_store,
        make_registration(
            event=event, user=admin, status=RegistrationStatus.CANCELLED
        ),
    )

    for record, actor in ((checked_in, participant), (cancelled, admin)):
        response = await client.post(
            f"{API}/registrations/{record.id}/cancel", headers=auth_header(actor)
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "REGISTRATION_STATUS_INVALID"


async def test_cancel_permissions_and_missing(
    client, registration_store, organizer, participant, auth_header
) -> None:
    event = make_published_event(
        registration_store, category=_category(registration_store), organizer=organizer
    )
    record = put_registration(
        registration_store, make_registration(event=event, user=organizer)
    )

    forbidden = await client.post(
        f"{API}/registrations/{record.id}/cancel", headers=auth_header(participant)
    )
    assert forbidden.status_code == 403

    missing = await client.post(
        f"{API}/registrations/{uuid4()}/cancel", headers=auth_header(participant)
    )
    assert missing.status_code == 404


async def test_admin_can_cancel_other_user_registration(
    client, registration_store, organizer, participant, admin, auth_header
) -> None:
    event = make_published_event(
        registration_store, category=_category(registration_store), organizer=organizer
    )
    record = put_registration(
        registration_store, make_registration(event=event, user=participant)
    )

    response = await client.post(
        f"{API}/registrations/{record.id}/cancel", headers=auth_header(admin)
    )

    assert response.status_code == 200
    assert registration_store.audit_logs[-1].actor_id == admin.id


async def test_cancel_on_non_published_event_returns_event_not_published(
    client, registration_store, organizer, participant, auth_header
) -> None:
    event = make_event(
        category=_category(registration_store),
        organizer=organizer,
        status=EventStatus.CANCELLED,
    )
    registration_store.events[event.id] = event
    record = put_registration(
        registration_store, make_registration(event=event, user=participant)
    )

    response = await client.post(
        f"{API}/registrations/{record.id}/cancel", headers=auth_header(participant)
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EVENT_NOT_PUBLISHED"


# --------------------------------------------------------------------- 签到


async def test_check_in_by_organizer_succeeds_and_audits(
    client, registration_store, organizer, participant, auth_header
) -> None:
    event = make_published_event(
        registration_store, category=_category(registration_store), organizer=organizer
    )
    record = put_registration(
        registration_store, make_registration(event=event, user=participant)
    )

    response = await client.patch(
        f"{API}/registrations/{record.id}/check-in", headers=auth_header(organizer)
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "checked_in"
    assert data["checked_in_at"].endswith("+08:00")
    assert data["checked_in_by"]["username"] == "organizer01"
    log = registration_store.audit_logs[-1]
    assert log.action == "registration.check_in"
    assert log.resource_id == record.id


async def test_check_in_permissions_and_missing(
    client, registration_store, organizer, participant, auth_header
) -> None:
    event = make_published_event(
        registration_store, category=_category(registration_store), organizer=organizer
    )
    record = put_registration(
        registration_store, make_registration(event=event, user=participant)
    )

    forbidden = await client.patch(
        f"{API}/registrations/{record.id}/check-in", headers=auth_header(participant)
    )
    assert forbidden.status_code == 403

    missing = await client.patch(
        f"{API}/registrations/{uuid4()}/check-in", headers=auth_header(organizer)
    )
    assert missing.status_code == 404


async def test_check_in_requires_published_and_registered(
    client, registration_store, organizer, participant, admin, auth_header
) -> None:
    category = _category(registration_store)
    draft = make_event(category=category, organizer=organizer)
    registration_store.events[draft.id] = draft
    cancelled_event = make_event(
        category=category, organizer=organizer, status=EventStatus.CANCELLED
    )
    registration_store.events[cancelled_event.id] = cancelled_event
    published = make_published_event(
        registration_store, category=category, organizer=organizer
    )
    cancelled_record = put_registration(
        registration_store,
        make_registration(
            event=published, user=admin, status=RegistrationStatus.CANCELLED
        ),
    )
    checked_record = put_registration(
        registration_store,
        make_registration(
            event=published,
            user=participant,
            status=RegistrationStatus.CHECKED_IN,
        ),
    )

    for event, record in (
        (draft, None),
        (cancelled_event, None),
    ):
        record = put_registration(
            registration_store, make_registration(event=event, user=participant)
        )
        response = await client.patch(
            f"{API}/registrations/{record.id}/check-in",
            headers=auth_header(organizer),
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "EVENT_NOT_PUBLISHED"

    for record in (cancelled_record, checked_record):
        response = await client.patch(
            f"{API}/registrations/{record.id}/check-in",
            headers=auth_header(organizer),
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "REGISTRATION_STATUS_INVALID"


async def test_admin_can_check_in_other_event(
    client, registration_store, organizer, participant, admin, auth_header
) -> None:
    event = make_published_event(
        registration_store, category=_category(registration_store), organizer=organizer
    )
    record = put_registration(
        registration_store, make_registration(event=event, user=participant)
    )

    response = await client.patch(
        f"{API}/registrations/{record.id}/check-in", headers=auth_header(admin)
    )

    assert response.status_code == 200
    assert response.json()["data"]["checked_in_by"]["username"] == "admin"


# --------------------------------------------------------------------- 名单


def _roster_fixture(store, organizer, participant, admin):
    event = make_published_event(
        store, category=_category(store), organizer=organizer, capacity=10
    )
    now = datetime.now(UTC)
    registered = put_registration(
        store,
        make_registration(
            event=event,
            user=participant,
            registered_at=now - timedelta(hours=3),
        ),
    )
    checked = put_registration(
        store,
        make_registration(
            event=event,
            user=admin,
            status=RegistrationStatus.CHECKED_IN,
            registered_at=now - timedelta(hours=2),
        ),
    )
    cancelled = put_registration(
        store,
        make_registration(
            event=event,
            user=organizer,
            status=RegistrationStatus.CANCELLED,
            registered_at=now - timedelta(hours=1),
        ),
    )
    return event, registered, checked, cancelled


async def test_roster_defaults_to_active_and_alias_all(
    client, registration_store, organizer, participant, admin, auth_header
) -> None:
    event, registered, checked, cancelled = _roster_fixture(
        registration_store, organizer, participant, admin
    )

    default = await client.get(
        f"{_events_api(event.id)}/registrations", headers=auth_header(organizer)
    )
    assert default.status_code == 200
    assert default.json()["meta"]["total"] == 2
    ids = {item["id"] for item in default.json()["data"]}
    assert ids == {str(registered.id), str(checked.id)}

    everything = await client.get(
        f"{_events_api(event.id)}/registrations?status=all",
        headers=auth_header(organizer),
    )
    assert everything.json()["meta"]["total"] == 3

    only_cancelled = await client.get(
        f"{_events_api(event.id)}/registrations?status=cancelled",
        headers=auth_header(organizer),
    )
    assert only_cancelled.json()["meta"]["total"] == 1
    assert only_cancelled.json()["data"][0]["id"] == str(cancelled.id)

    # 默认 -registered_at：最近报名在前。
    assert default.json()["data"][0]["id"] == str(checked.id)


async def test_roster_q_filter_and_invalid_status(
    client, registration_store, organizer, participant, admin, auth_header
) -> None:
    event, *_ = _roster_fixture(registration_store, organizer, participant, admin)

    by_username = await client.get(
        f"{_events_api(event.id)}/registrations?q=participant",
        headers=auth_header(organizer),
    )
    assert by_username.json()["meta"]["total"] == 1
    assert by_username.json()["data"][0]["user"]["username"] == "participant01"

    by_display_name = await client.get(
        f"{_events_api(event.id)}/registrations?q=系统",
        headers=auth_header(organizer),
    )
    assert by_display_name.json()["meta"]["total"] == 1

    invalid = await client.get(
        f"{_events_api(event.id)}/registrations?status=bogus",
        headers=auth_header(organizer),
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_roster_permissions_and_cancelled_event_readonly(
    client, registration_store, organizer, participant, admin, auth_header
) -> None:
    event, *_ = _roster_fixture(registration_store, organizer, participant, admin)
    forbidden = await client.get(
        f"{_events_api(event.id)}/registrations", headers=auth_header(participant)
    )
    assert forbidden.status_code == 403

    missing = await client.get(
        f"{_events_api(uuid4())}/registrations", headers=auth_header(organizer)
    )
    assert missing.status_code == 404

    cancelled_event = make_event(
        category=_category(registration_store),
        organizer=organizer,
        status=EventStatus.CANCELLED,
    )
    registration_store.events[cancelled_event.id] = cancelled_event
    put_registration(
        registration_store,
        make_registration(event=cancelled_event, user=participant),
    )
    readonly = await client.get(
        f"{_events_api(cancelled_event.id)}/registrations",
        headers=auth_header(organizer),
    )
    assert readonly.status_code == 200
    assert readonly.json()["meta"]["total"] == 1


async def test_roster_pagination(
    client, registration_store, organizer, admin, auth_header
) -> None:
    event = make_published_event(
        registration_store, category=_category(registration_store), organizer=organizer
    )
    for _ in range(3):
        user = make_user(username=f"u{uuid4().hex[:8]}", password="Passw0rd123")
        registration_store.users[user.id] = user
        put_registration(registration_store, make_registration(event=event, user=user))

    response = await client.get(
        f"{_events_api(event.id)}/registrations?page=2&page_size=2",
        headers=auth_header(admin),
    )

    body = response.json()
    assert body["meta"] == {
        "page": 2,
        "page_size": 2,
        "total": 3,
        "total_pages": 2,
    }
    assert len(body["data"]) == 1


# --------------------------------------------------------------------- 统计


async def test_stats_counts_and_attendance_rate(
    client, registration_store, organizer, participant, admin, auth_header
) -> None:
    event, *_ = _roster_fixture(registration_store, organizer, participant, admin)
    # 再补一条 registered，凑成 2 registered + 1 checked_in + 1 cancelled。
    extra = make_user(username="extra01", password="Passw0rd123")
    registration_store.users[extra.id] = extra
    put_registration(registration_store, make_registration(event=event, user=extra))

    response = await client.get(
        f"{_events_api(event.id)}/stats", headers=auth_header(organizer)
    )

    assert response.status_code == 200
    assert response.json()["data"] == {
        "capacity": 10,
        "active_count": 3,
        "registered_count": 2,
        "checked_in_count": 1,
        "cancelled_count": 1,
        "remaining": 7,
        "attendance_rate": 0.333,
    }


async def test_stats_cancelled_event_attendance_null(
    client, registration_store, organizer, participant, auth_header
) -> None:
    event = make_event(
        category=_category(registration_store),
        organizer=organizer,
        status=EventStatus.CANCELLED,
    )
    registration_store.events[event.id] = event
    put_registration(
        registration_store, make_registration(event=event, user=participant)
    )

    response = await client.get(
        f"{_events_api(event.id)}/stats", headers=auth_header(organizer)
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["active_count"] == 1
    assert data["attendance_rate"] is None


async def test_stats_permissions(
    client, registration_store, organizer, participant, auth_header
) -> None:
    event = make_published_event(
        registration_store, category=_category(registration_store), organizer=organizer
    )

    forbidden = await client.get(
        f"{_events_api(event.id)}/stats", headers=auth_header(participant)
    )
    assert forbidden.status_code == 403

    missing = await client.get(
        f"{_events_api(uuid4())}/stats", headers=auth_header(organizer)
    )
    assert missing.status_code == 404


# --------------------------------------------------------------------- 我的报名


async def test_my_registrations_scope_filters_and_sort(
    client, registration_store, organizer, participant, admin, auth_header
) -> None:
    now = datetime.now(UTC)
    published = make_published_event(
        registration_store, category=_category(registration_store), organizer=organizer
    )
    cancelled_event = make_event(
        category=_category(registration_store),
        organizer=organizer,
        status=EventStatus.CANCELLED,
    )
    registration_store.events[cancelled_event.id] = cancelled_event
    draft = make_event(category=_category(registration_store), organizer=organizer)
    registration_store.events[draft.id] = draft

    older = put_registration(
        registration_store,
        make_registration(
            event=published,
            user=participant,
            registered_at=now - timedelta(days=2),
        ),
    )
    newer = put_registration(
        registration_store,
        make_registration(
            event=cancelled_event,
            user=participant,
            registered_at=now - timedelta(days=1),
        ),
    )
    put_registration(registration_store, make_registration(event=draft, user=participant))
    put_registration(registration_store, make_registration(event=published, user=admin))

    response = await client.get(
        f"{API}/me/registrations", headers=auth_header(participant)
    )

    assert response.status_code == 200
    ids = [item["id"] for item in response.json()["data"]]
    # 默认 -registered_at，且排除草稿活动与他人记录。
    assert ids == [str(newer.id), str(older.id)]
    assert response.json()["data"][1]["event"]["cancel_reason"] is None
    assert response.json()["data"][0]["event"]["status"] == "cancelled"

    cancelled_only = await client.get(
        f"{API}/me/registrations?status=cancelled", headers=auth_header(participant)
    )
    assert [item["id"] for item in cancelled_only.json()["data"]] == []

    by_event_status = await client.get(
        f"{API}/me/registrations?event_status=cancelled",
        headers=auth_header(participant),
    )
    assert [item["id"] for item in by_event_status.json()["data"]] == [str(newer.id)]


async def test_my_registrations_pagination_and_validation(
    client, registration_store, organizer, participant, auth_header
) -> None:
    now = datetime.now(UTC)
    for offset in range(3):
        other = make_published_event(
            registration_store,
            category=_category(registration_store),
            organizer=organizer,
            title=f"活动{offset}",
        )
        put_registration(
            registration_store,
            make_registration(
                event=other,
                user=participant,
                registered_at=now - timedelta(hours=offset),
            ),
        )

    page = await client.get(
        f"{API}/me/registrations?page=2&page_size=2",
        headers=auth_header(participant),
    )
    assert page.json()["meta"]["total_pages"] == 2
    assert len(page.json()["data"]) == 1

    invalid = await client.get(
        f"{API}/me/registrations?status=active", headers=auth_header(participant)
    )
    assert invalid.status_code == 422

    unauth = await client.get(f"{API}/me/registrations")
    assert unauth.status_code == 401


# --------------------------------------------------------------------- 导出


def _export_fixture(store, organizer, participant, admin):
    event = make_published_event(
        store, category=_category(store), organizer=organizer, capacity=20
    )
    now = datetime.now(UTC)
    registered = put_registration(
        store,
        make_registration(
            event=event,
            user=participant,
            registered_at=now - timedelta(hours=2),
        ),
    )
    checked = put_registration(
        store,
        make_registration(
            event=event,
            user=admin,
            status=RegistrationStatus.CHECKED_IN,
            checked_in_by=organizer,
            registered_at=now - timedelta(hours=1),
        ),
    )
    cancelled = put_registration(
        store,
        make_registration(
            event=event,
            user=organizer,
            status=RegistrationStatus.CANCELLED,
            registered_at=now,
        ),
    )
    return event, registered, checked, cancelled


async def test_export_default_active_bom_seven_columns(
    client, registration_store, export_session_factory, organizer, participant, admin, auth_header
) -> None:
    event, registered, checked, cancelled = _export_fixture(
        registration_store, organizer, participant, admin
    )

    response = await client.get(
        f"{_events_api(event.id)}/registrations/export",
        headers=auth_header(organizer),
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert response.content.startswith(b"\xef\xbb\xbf")

    text = response.content.decode("utf-8-sig")
    lines = text.splitlines()
    assert lines[0] == "序号,用户名,显示名,报名状态,报名时间,签到时间,签到人"
    assert len(lines[0].split(",")) == 7
    assert len(lines) == 3  # 表头 + 2 条有效报名（默认 active）
    assert "participant01" in text
    assert "已报名" in text
    assert "已签到" in text and "张组织" in text
    assert "已取消" not in text

    # 流式前独立事务已写审计，且行数与名单 total 一致。
    export_logs = [
        log for log in registration_store.audit_logs if log.action == "registration.export"
    ]
    assert len(export_logs) == 1
    assert export_logs[0].detail == {"status": "active", "q": None, "rows": 2}
    assert export_logs[0].resource_id == event.id
    assert export_session_factory.sessions[0].committed is True


async def test_export_follows_status_and_q_and_matches_roster_total(
    client, registration_store, organizer, participant, admin, auth_header
) -> None:
    event, *_ = _export_fixture(registration_store, organizer, participant, admin)

    cases = (
        ("status=all", 3),
        ("status=cancelled", 1),
        ("status=checked_in", 1),
        ("q=participant", 1),
        ("status=all&q=系统", 1),
    )
    for query, expected in cases:
        csv_response = await client.get(
            f"{_events_api(event.id)}/registrations/export?{query}",
            headers=auth_header(organizer),
        )
        roster = await client.get(
            f"{_events_api(event.id)}/registrations?{query}",
            headers=auth_header(organizer),
        )
        assert csv_response.status_code == 200
        data_lines = csv_response.content.decode("utf-8-sig").splitlines()[1:]
        assert len(data_lines) == expected
        assert len(data_lines) == roster.json()["meta"]["total"]


async def test_export_no_data_returns_bom_and_header_only(
    client, registration_store, organizer, auth_header
) -> None:
    event = make_published_event(
        registration_store, category=_category(registration_store), organizer=organizer
    )

    response = await client.get(
        f"{_events_api(event.id)}/registrations/export",
        headers=auth_header(organizer),
    )

    assert response.status_code == 200
    assert response.content == (
        b"\xef\xbb\xbf" + "序号,用户名,显示名,报名状态,报名时间,签到时间,签到人\r\n".encode()
    )


async def test_export_injection_prefixed_and_cancelled_event_allowed(
    client, registration_store, organizer, auth_header
) -> None:
    event = make_event(
        category=_category(registration_store),
        organizer=organizer,
        status=EventStatus.CANCELLED,
    )
    registration_store.events[event.id] = event
    dangerous = make_user(
        username="evil01",
        password="Passw0rd123",
        display_name="=SUM(A1:A9)",
        role=UserRole.PARTICIPANT,
    )
    registration_store.users[dangerous.id] = dangerous
    put_registration(
        registration_store, make_registration(event=event, user=dangerous)
    )

    response = await client.get(
        f"{_events_api(event.id)}/registrations/export?status=all",
        headers=auth_header(organizer),
    )

    assert response.status_code == 200
    text = response.content.decode("utf-8-sig")
    assert "'=SUM(A1:A9)" in text


async def test_export_rate_limited(
    client, registration_store, organizer, auth_header
) -> None:
    event = make_published_event(
        registration_store, category=_category(registration_store), organizer=organizer
    )
    url = f"{_events_api(event.id)}/registrations/export"

    for _ in range(5):
        response = await client.get(url, headers=auth_header(organizer))
        assert response.status_code == 200

    limited = await client.get(url, headers=auth_header(organizer))
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMITED"
    assert "Retry-After" in limited.headers


async def test_export_audit_failure_blocks_stream(
    registration_store, organizer, application, auth_header
) -> None:
    class FailingSession:
        def add(self, log) -> None:
            raise RuntimeError("audit unavailable")

        async def commit(self) -> None:  # pragma: no cover - add 先失败
            raise RuntimeError("audit unavailable")

        async def rollback(self) -> None:
            return None

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc_info):
            return False

    class FailingFactory:
        def __call__(self):
            return FailingSession()

    from app.api.deps import get_audit_session_factory

    application.dependency_overrides[get_audit_session_factory] = lambda: FailingFactory()
    event = make_published_event(
        registration_store, category=_category(registration_store), organizer=organizer
    )

    # 审计写失败时异常必须冒泡到 500，而不是先返回 CSV 流。
    import httpx

    transport = httpx.ASGITransport(app=application, raise_app_exceptions=False)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as unhandled_client:
        response = await unhandled_client.get(
            f"{_events_api(event.id)}/registrations/export",
            headers=auth_header(organizer),
        )

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
