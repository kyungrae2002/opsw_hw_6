"""FastAPI 앱."""
from datetime import datetime
from typing import Callable

from fastapi import FastAPI

from app.llm import LLMClient
from app.storage import Storage


def create_app(storage: Storage, llm: LLMClient | None, now_fn: Callable[[], datetime], version: str) -> FastAPI:
    return FastAPI()
