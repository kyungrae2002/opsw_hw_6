"""SQLite 저장소 (계정, 세션, 마감, LLM 통계)."""
from app.extract import Deadline
from app.llm import LLMStats


class Storage:
    def __init__(self, path: str):
        self.path = path

    def create_user(self, username: str, password: str) -> int:
        return 0

    def authenticate(self, username: str, password: str) -> int | None:
        return None

    def create_session(self, user_id: int) -> str:
        return ""

    def user_for_session(self, token: str) -> int | None:
        return None

    def delete_session(self, token: str) -> None:
        pass

    def add_deadlines(self, user_id: int, items: list[Deadline]) -> int:
        return 0

    def list_deadlines(self, user_id: int) -> list[tuple[int, Deadline]]:
        return [(0, None)]

    def delete_deadline(self, user_id: int, deadline_id: int) -> bool:
        return False

    def add_stats(self, delta: LLMStats) -> None:
        pass

    def get_stats(self) -> LLMStats:
        return LLMStats(calls=-1)

    def ping(self) -> bool:
        return False

    def schema_version(self) -> int:
        return 0
