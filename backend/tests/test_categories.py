"""分类接口测试（03 #9–#12）：可见性、唯一性、引用保护与审计。"""

from __future__ import annotations

from uuid import uuid4

from app.models.category import Category

API = "/api/v1/categories"


def _category_named(store, name: str) -> Category:
    return next(c for c in store.categories.values() if c.name == name)


async def test_list_requires_authentication(client) -> None:
    response = await client.get(API)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_TOKEN_INVALID"


async def test_list_defaults_to_active_sorted_by_sort_order(
    client, participant, auth_header
) -> None:
    response = await client.get(API, headers=auth_header(participant))

    assert response.status_code == 200
    body = response.json()
    assert [item["name"] for item in body["data"]] == ["培训", "会议", "文体活动"]
    assert body["meta"] == {
        "page": 1,
        "page_size": 20,
        "total": 3,
        "total_pages": 1,
    }


async def test_include_inactive_only_honored_for_admin(
    client, admin, participant, auth_header
) -> None:
    admin_view = await client.get(
        f"{API}?include_inactive=true", headers=auth_header(admin)
    )
    assert admin_view.status_code == 200
    assert [item["name"] for item in admin_view.json()["data"]] == [
        "培训",
        "会议",
        "文体活动",
        "历史分类",
    ]

    participant_view = await client.get(
        f"{API}?include_inactive=true", headers=auth_header(participant)
    )
    assert [item["name"] for item in participant_view.json()["data"]] == [
        "培训",
        "会议",
        "文体活动",
    ]


async def test_list_filters_by_query(client, participant, auth_header) -> None:
    response = await client.get(f"{API}?q=会议", headers=auth_header(participant))

    assert response.status_code == 200
    assert [item["name"] for item in response.json()["data"]] == ["会议"]


async def test_list_rejects_unknown_sort_field(
    client, participant, auth_header
) -> None:
    response = await client.get(
        f"{API}?sort=deleted_at", headers=auth_header(participant)
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["fields"][0]["field"] == "sort"


async def test_create_category_success_writes_audit(
    client, admin, auth_header, store, uow
) -> None:
    response = await client.post(
        API,
        headers=auth_header(admin),
        json={
            "name": "  新分类  ",
            "description": "描述",
            "sort_order": 40,
        },
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["name"] == "新分类"  # name 去除首尾空白
    assert data["sort_order"] == 40
    assert data["is_active"] is True
    created = _category_named(store, "新分类")
    assert uow.commit_calls == 1
    log = store.audit_logs[0]
    assert log.action == "category.create"
    assert log.resource_type == "category"
    assert log.resource_id == created.id
    assert log.detail["name"] == "新分类"


async def test_create_category_duplicate_name_returns_409(
    client, admin, auth_header
) -> None:
    response = await client.post(
        API, headers=auth_header(admin), json={"name": "会议"}
    )

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "CATEGORY_NAME_TAKEN"
    assert error["details"] == {"field": "name"}


async def test_create_category_duplicate_inactive_name_returns_409(
    client, admin, auth_header
) -> None:
    response = await client.post(
        API, headers=auth_header(admin), json={"name": "历史分类"}
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CATEGORY_NAME_TAKEN"


async def test_create_category_requires_admin(
    client, organizer, participant, auth_header
) -> None:
    for user in (organizer, participant):
        response = await client.post(
            API, headers=auth_header(user), json={"name": "越权分类"}
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "FORBIDDEN"


async def test_create_category_rejects_blank_name(
    client, admin, auth_header
) -> None:
    response = await client.post(
        API, headers=auth_header(admin), json={"name": "   "}
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_update_category_success_writes_audit(
    client, admin, auth_header, store
) -> None:
    category = _category_named(store, "会议")

    response = await client.patch(
        f"{API}/{category.id}",
        headers=auth_header(admin),
        json={"name": "大型会议", "is_active": False},
    )

    assert response.status_code == 200
    assert category.name == "大型会议"
    assert category.is_active is False
    log = store.audit_logs[0]
    assert log.action == "category.update"
    assert log.detail == {"name": "大型会议", "is_active": False}


async def test_update_category_can_clear_description(
    client, admin, auth_header, store
) -> None:
    category = _category_named(store, "会议")
    category.description = "旧描述"

    response = await client.patch(
        f"{API}/{category.id}",
        headers=auth_header(admin),
        json={"description": None},
    )

    assert response.status_code == 200
    assert response.json()["data"]["description"] is None
    assert store.audit_logs[0].detail == {"description": None}


async def test_update_category_duplicate_name_returns_409(
    client, admin, auth_header, store
) -> None:
    category = _category_named(store, "培训")

    response = await client.patch(
        f"{API}/{category.id}",
        headers=auth_header(admin),
        json={"name": "会议"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CATEGORY_NAME_TAKEN"


async def test_update_category_rejects_explicit_null_name(
    client, admin, auth_header, store
) -> None:
    category = _category_named(store, "培训")

    response = await client.patch(
        f"{API}/{category.id}",
        headers=auth_header(admin),
        json={"name": None},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_update_category_missing_returns_404(
    client, admin, auth_header
) -> None:
    response = await client.patch(
        f"{API}/{uuid4()}",
        headers=auth_header(admin),
        json={"name": "不存在"},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


async def test_deactivate_hides_from_default_list(
    client, admin, participant, auth_header, store
) -> None:
    category = _category_named(store, "培训")
    await client.patch(
        f"{API}/{category.id}",
        headers=auth_header(admin),
        json={"is_active": False},
    )

    default_view = await client.get(API, headers=auth_header(participant))
    assert "培训" not in {item["name"] for item in default_view.json()["data"]}

    admin_view = await client.get(
        f"{API}?include_inactive=true", headers=auth_header(admin)
    )
    assert "培训" in {item["name"] for item in admin_view.json()["data"]}


async def test_delete_category_soft_deletes_and_audits(
    client, admin, auth_header, store, uow
) -> None:
    category = _category_named(store, "文体活动")

    response = await client.delete(
        f"{API}/{category.id}", headers=auth_header(admin)
    )

    assert response.status_code == 204
    assert response.content == b""
    assert category.deleted_at is not None
    assert uow.commit_calls == 1
    assert store.audit_logs[0].action == "category.delete"

    listed = await client.get(
        f"{API}?include_inactive=true", headers=auth_header(admin)
    )
    assert "文体活动" not in {item["name"] for item in listed.json()["data"]}


async def test_delete_referenced_category_returns_409(
    client, admin, auth_header, store
) -> None:
    category = _category_named(store, "培训")
    store.category_event_counts[category.id] = 2

    response = await client.delete(
        f"{API}/{category.id}", headers=auth_header(admin)
    )

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "CATEGORY_IN_USE"
    assert error["details"] == {"events": 2}
    assert category.deleted_at is None
    assert store.audit_logs == []


async def test_delete_missing_category_returns_404(
    client, admin, auth_header
) -> None:
    response = await client.delete(
        f"{API}/{uuid4()}", headers=auth_header(admin)
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


async def test_write_operations_require_admin(
    client, organizer, participant, auth_header, store
) -> None:
    category = _category_named(store, "培训")
    for user in (organizer, participant):
        headers = auth_header(user)
        for method, path, payload in (
            ("patch", f"{API}/{category.id}", {"name": "越权改名"}),
            ("delete", f"{API}/{category.id}", None),
        ):
            response = await getattr(client, method)(
                path, headers=headers, **({"json": payload} if payload else {})
            )
            assert response.status_code == 403
            assert response.json()["error"]["code"] == "FORBIDDEN"
