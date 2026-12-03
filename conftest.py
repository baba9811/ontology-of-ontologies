import pytest

# git 훅이 넘기는 저장소 위치 변수 — 남아 있으면 테스트의 임시 저장소 대신 실제 저장소를 건드림
GIT_LOCATION = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_PREFIX",
)


@pytest.fixture(autouse=True)
def _isolated_git(monkeypatch):
    for name in GIT_LOCATION:
        monkeypatch.delenv(name, raising=False)
