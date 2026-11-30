# 구현 계획 — Deadline Inbox

> 코드를 쓰기 전에 세운 계획. 이 문서가 커밋된 뒤에 첫 테스트 커밋이 나온다.

## 한 줄 설명

e-campus 공지나 단톡방 메시지를 붙여넣으면 LLM이 과제·시험 마감을 뽑고, 검증을 통과한 항목만 저장해 D-day·긴급도 순으로 보여주는 서비스.

## 구조

```
Browser ─▶ FastAPI (페이지, API, /health) ─▶ ChatKHU (OpenAI 호환, FACTCHAT_API_KEY)
                  │
           SQLite (Docker volume /data)
```

## 순수 로직 모듈 (DB·네트워크 없이 테스트)

| 파일 | 역할 |
|---|---|
| `app/dates.py` | 날짜 해석(연도·시간 생략), KST 기준 D-day |
| `app/extract.py` | LLM 항목 검증, 버린 이유 기록 |
| `app/deadlines.py` | 긴급도 분류, 중복 병합, 몰림 감지 |
| `app/fallback.py` | 정규식 기반 마감 추출 (LLM 실패 시) |
| `app/llm.py` | `post` 주입형 LLM 클라이언트, 재시도/fallback |

## 테스트로 고정할 규칙 ("X이면 Y")

| # | 규칙 | 테스트 |
|---|---|---|
| R1 | 근거 문장이 없거나 원문에 없으면 → 버리고 `no_evidence` | test_extract.py |
| R2 | 날짜 해석 불가·존재하지 않는 날짜(2/30) → 버리고 `invalid_date` | test_extract.py |
| R3 | 시간 없이 날짜만 있으면 → 그날 23:59:59 KST | test_dates.py |
| R4 | 연도 없는 날짜("1/5") → 기준 시각 이후 가장 가까운 날짜 | test_dates.py |
| R5 | 남은 시간 <0 → `overdue`, <24h → `urgent`, <72h → `soon`, 그 외 `normal` | test_deadlines.py |
| R6 | 과목·정규화한 제목·마감 시각이 같으면 → 하나로 병합 | test_deadlines.py |
| R7 | 같은 날 마감 3개 이상 → 몰림 경고 | test_deadlines.py |
| R8 | D-day는 KST 자정 기준 (오늘 마감 = `D-DAY`) | test_dates.py |

## LLM 계약

| LLM이… | 제품은… | 테스트 |
|---|---|---|
| 원문에 없는 문장을 근거로 인용 | 항목을 버림 | test_extract.py |
| 날짜 형식이 틀리거나 존재하지 않는 날짜 | 항목을 버림 | test_extract.py |
| JSON이 아닌 텍스트로 답함 | 정확히 1회 재시도 | test_llm.py |
| 2회 실패 / 타임아웃 / 키 없음 | 정규식 fallback으로 계속 동작 | test_llm.py |
| (항상) | 호출·실패·버림·fallback 횟수 집계 → `/stats` | test_llm.py, test_api.py |

## 커밋 순서

```
test: date parsing and D-day rules         → feat: ...
test: LLM item validation                  → feat: ...
test: urgency, dedupe, crowding            → feat: ...
test: regex fallback and LLM client        → feat: ...
test: storage, API, /health                → feat: ...
```

## 배포

- `.github/workflows/ci.yml`: `test` → `build`(needs: test, Docker Hub) → `deploy`(needs: build, self-hosted)
- `compose.yml`: `/data` 볼륨, `FACTCHAT_API_KEY`는 deploy 단계에서만 주입
- `/health`: status, db, llm, version(커밋 SHA). 새 버전이 안 뜨면 이전 이미지로 롤백.

## 리뷰

서브에이전트 3개(정확성·보안·배포) 리뷰 → 받아들인 지적마다 `test:` → `fix:` 커밋.
