"""pytest 夹具：内存仓储 + ASGI 客户端，不依赖 PostgreSQL。"""

from __future__ import annotations

import os

# 必须在导入 app 之前设置，create_app 会用它们校验配置。
# 直接覆盖（而非 setdefault），保证测试结果不受开发者本机环境变量影响。
os.environ["APP_ENV"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-0123456789abcdef0123456789abcdef"
os.environ["DATABASE_URL"] = (
    "postgresql+asyncpg://test:test@localhost:5432/event_registration_test"
)
os.environ["ARGON2_MEMORY_COST"] = "8192"
os.environ["ACCESS_TOKEN_EXPIRE_MINUTES"] = "30"

from collections.abc import AsyncIterator  # noqa: E402

import httpx  # noqa: E402
import pytest  # noqa: E402

from app.api.deps import get_session, get_uow  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.core.enums import UserRole, UserStatus  # noqa: E402
from app.core.security import create_access_token  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.user import User  # noqa: E402
from tests.constants import (  # noqa: E402
    ADMIN_PASSWORD,
    DISABLED_PASSWORD,
    ORGANIZER_PASSWORD,
    PARTICIPANT_PASSWORD,
)
from tests.factories import make_category, make_user  # noqa: E402
from tests.fakes import FakeStore, FakeUnitOfWork  # noqa: E402


class FakeSession:
    """只服务 /readyz 的选择 1 探测。"""

    def __init__(self) -> None:
        self.fail = False

    async def execute(self, statement: object) -> None:
        if self.fail:
            raise RuntimeError("database is down")
        return None


@pytest.fixture
def settings() -> Settings:
    return Settings()


@pytest.fixture
def store() -> FakeStore:
    store = FakeStore()
    users = [
        make_user(
            username="admin",
            password=ADMIN_PASSWORD,
            role=UserRole.ADMIN,
            display_name="系统管理员",
        ),
        make_user(
            username="organizer01",
            password=ORGANIZER_PASSWORD,
            role=UserRole.ORGANIZER,
            display_name="张组织",
        ),
        make_user(
            username="participant01",
            password=PARTICIPANT_PASSWORD,
            role=UserRole.PARTICIPANT,
            display_name="李参与",
        ),
        make_user(
            username="disabled01",
            password=DISABLED_PASSWORD,
            role=UserRole.PARTICIPANT,
            status=UserStatus.DISABLED,
            display_name="停用用户",
        ),
    ]
    for user in users:
        store.users[user.id] = user
    for index, name in enumerate(("培训", "会议", "文体活动")):
        category = make_category(name=name, sort_order=(index + 1) * 10)
        store.categories[category.id] = category
    inactive = make_category(name="历史分类", is_active=False, sort_order=99)
    store.categories[inactive.id] = inactive
    return store


@pytest.fixture
def user_by_name(store: FakeStore) -> dict[str, User]:
    return {user.username: user for user in store.users.values()}


@pytest.fixture
def admin(user_by_name: dict[str, User]) -> User:
    return user_by_name["admin"]


@pytest.fixture
def organizer(user_by_name: dict[str, User]) -> User:
    return user_by_name["organizer01"]


@pytest.fixture
def participant(user_by_name: dict[str, User]) -> User:
    return user_by_name["participant01"]


@pytest.fixture
def disabled_user(user_by_name: dict[str, User]) -> User:
    return user_by_name["disabled01"]


@pytest.fixture
def uow(store: FakeStore) -> FakeUnitOfWork:
    return FakeUnitOfWork(store)


@pytest.fixture
def fake_session() -> FakeSession:
    return FakeSession()


@pytest.fixture
def application(uow: FakeUnitOfWork, fake_session: FakeSession):
    app = create_app()
    app.dependency_overrides[get_uow] = lambda: uow
    app.dependency_overrides[get_session] = lambda: fake_session
    return app


@pytest.fixture
async def client(application) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as http_client:
        yield http_client


@pytest.fixture
def token_for(settings: Settings):
    def _token(user: User) -> str:
        token, _ = create_access_token(user.id, user.role, settings)
        return token

    return _token


@pytest.fixture
def auth_header(token_for):
    def _header(user: User) -> dict[str, str]:
        return {"Authorization": f"Bearer {token_for(user)}"}

    return _header
