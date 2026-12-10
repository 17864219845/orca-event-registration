"""查询参数辅助：排序白名单与分页（依据 03 §1）。"""

from __future__ import annotations

from app.core.errors import ApiError, ErrorCode


def parse_sort(
    sort: str | None,
    allowed: set[str],
    default: list[str],
) -> list[tuple[str, bool]]:
    """把 ``sort=field,-other`` 解析为 ``[(field, descending)]``。

    未识别的字段返回 422 ``VALIDATION_ERROR``；服务端总会在末尾追加 ``id``
    tie-breaker，由仓储层负责（见 db/repositories）。
    """
    tokens = [token.strip() for token in (sort or "").split(",") if token.strip()]
    raw = tokens or default
    parsed: list[tuple[str, bool]] = []
    for token in raw:
        descending = token.startswith("-")
        field_name = token.lstrip("+-")
        if field_name not in allowed:
            raise ApiError(
                422,
                ErrorCode.VALIDATION_ERROR,
                details={
                    "fields": [
                        {
                            "field": "sort",
                            "message": f"排序字段不合法：{field_name}；允许 {sorted(allowed)}",
                        }
                    ]
                },
            )
        parsed.append((field_name, descending))
    return parsed


def pagination_bounds(page: int, page_size: int) -> tuple[int, int]:
    """返回 (limit, offset)。"""
    return page_size, (page - 1) * page_size
