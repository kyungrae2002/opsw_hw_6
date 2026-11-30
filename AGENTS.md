# AGENTS.md — Deadline Inbox

에이전트(Claude Code / Codex)는 세션 시작 시 이 파일을 읽고 아래 규칙을 따른다.

## 개발 순서 (TDD)

1. 구현 전에 실패하는 테스트를 먼저 쓴다.
2. `python -m pytest -q`로 **기대한 이유로** 실패하는지 확인한다. (ImportError만으로 실패하는 것은 RED로 치지 않는다 — 최소한의 빈 함수 시그니처는 테스트 커밋에 포함해도 된다.)
3. 테스트만 먼저 커밋한다: `test: ...`
4. 테스트를 통과시키는 최소한의 구현을 쓴다.
5. 전체 테스트가 통과하면 커밋한다: `feat: ...` 또는 `fix: ...`
6. 정리가 필요하면 테스트가 통과하는 상태에서만 고치고 `refactor: ...`로 커밋한다.

## 반드시 지킬 것

- 테스트는 실제 LLM이나 네트워크를 부르지 않는다. `LLMClient`에 가짜 `post`를 주입한다.
- 현재 시각이 필요한 함수는 시각(`now`)을 인자로 받는다. 함수 안에서 `datetime.now()`를 부르지 않는다. (웹 계층에서만 현재 시각을 만들어 넘긴다.)
- 모든 시각은 KST(Asia/Seoul, UTC+9) 기준의 timezone-aware `datetime`으로 다룬다.
- API 키는 환경 변수 `FACTCHAT_API_KEY`로만 읽는다. 코드, 테스트, 문서 예시, 로그에 실제 키를 쓰지 않는다.
- LLM 응답은 그대로 믿지 않는다. `app/extract.py`의 검증을 통과한 항목만 저장한다.
- 순수 로직(`app/dates.py`, `app/extract.py`, `app/deadlines.py`, `app/fallback.py`)은 DB·네트워크·파일 I/O를 하지 않는다.
- `data/`, `.env`, `.venv/`는 커밋하지 않는다.
- `main`에 직접 푸시하지 않는다. feature 브랜치 → PR → CI 통과 → 머지.

## 프로젝트 구조

```
app/
  dates.py      날짜 해석, D-day (순수)
  extract.py    LLM 항목 검증 (순수)
  deadlines.py  긴급도, 중복 병합, 몰림 감지 (순수)
  fallback.py   정규식 기반 마감 추출 (순수)
  llm.py        ChatKHU 클라이언트 (post 주입, 재시도, fallback)
  storage.py    SQLite 저장소
  main.py       FastAPI 앱 (/, /api/*, /stats, /health)
tests/          pytest, 네트워크 없음
docs/plan.md    구현 전에 세운 계획
```

## 명령

- 테스트: `python -m pytest -q`
- 로컬 실행: `uvicorn app.main:app --reload`
