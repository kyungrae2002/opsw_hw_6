# Deadline Inbox

e-campus 공지나 단톡방 메시지를 붙여넣으면 **LLM이 과제·시험 마감을 뽑고**, 원문 검증을 통과한 항목만 저장해 **D-day·긴급도 순**으로 보여주는 서비스입니다. LLM이 꺼져 있거나 실패해도 규칙 기반 추출로 계속 동작합니다.

> 오픈소스SW개발방법및도구 HW6 — Product-Level Development with TDD

## 실행 방법

### 로컬 (Python 3.12+)
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q                                   # 네트워크 없이 통과해야 한다
uvicorn app.main:build_app --factory --reload         # http://127.0.0.1:8000
```

### Docker
```bash
cp .env.example .env        # 키를 넣지 않으면 규칙 기반으로 동작
docker compose up -d --build
curl http://127.0.0.1:8000/health
```

### 환경 변수
| 이름 | 설명 | 기본값 |
|---|---|---|
| `FACTCHAT_API_KEY` | ChatKHU API 키 (GitHub Secrets / `.env`에만) | 없음 → 규칙 기반 |
| `FACTCHAT_BASE_URL` | OpenAI 호환 엔드포인트 (`.../v1`까지) | 없음 → 규칙 기반 |
| `FACTCHAT_MODEL` | 모델 이름 | `gpt-4o-mini` |
| `DB_PATH` | SQLite 파일 | `data/app.db` (Docker: `/data/app.db`) |
| `APP_VERSION` | `/health`에 표시할 배포 커밋 | `dev` |

## 구조

```
Browser ─▶ FastAPI (페이지, /api, /stats, /health) ─▶ ChatKHU
                  │
           SQLite (Docker volume deadline-data:/data)
```

| 파일 | 역할 | 순수 로직 |
|---|---|---|
| `app/dates.py` | 날짜 해석(연도·시간 생략), KST D-day | ✅ |
| `app/extract.py` | LLM 항목 검증, 버린 이유 기록 | ✅ |
| `app/deadlines.py` | 긴급도, 중복 병합, 몰림 감지 | ✅ |
| `app/fallback.py` | 정규식 기반 추출 | ✅ |
| `app/llm.py` | `post` 주입형 클라이언트, 재시도/fallback | (네트워크는 주입) |
| `app/storage.py` | 계정·세션·마감·통계 (SQLite) | |
| `app/main.py` | FastAPI 앱 (`now_fn` 주입) | |

## 규칙과 테스트

| # | 규칙 (X이면 Y) | 테스트 |
|---|---|---|
| R1 | 근거 문장이 없거나 원문에 없으면 → 버리고 `no_evidence` | `test_extract.py` |
| R2 | 날짜 해석 불가·존재하지 않는 날짜(2/30) → 버리고 `invalid_date` | `test_extract.py`, `test_dates.py` |
| R3 | 시간 없이 날짜만 → 그날 23:59:59 KST | `test_dates.py` |
| R4 | 연도 없는 날짜 → 기준 시각 이후 가장 가까운 날짜 (12월에 "1/5" → 내년) | `test_dates.py` |
| R5 | 남은 시간 <0 `overdue` / <24h `urgent` / <72h `soon` / 그 외 `normal` | `test_deadlines.py` |
| R6 | 과목·정규화 제목·마감이 같으면 → 하나로 병합 (DB에서도 중복 저장 안 함) | `test_deadlines.py`, `test_storage.py` |
| R7 | 같은 KST 날짜에 마감 3개 이상 → 몰림 경고 | `test_deadlines.py`, `test_api.py` |
| R8 | D-day는 KST 자정 기준 (오늘 마감 = `D-DAY`) | `test_dates.py` |
| R9 | 다른 사용자의 마감은 보거나 지울 수 없다 | `test_storage.py`, `test_api.py` |
| R10 | 같은 DB로 앱을 다시 띄우면 계정·마감이 남아 있다 (재배포) | `test_storage.py`, `test_api.py` |

## LLM 계약과 fallback

| LLM이… | 제품은… | 테스트 |
|---|---|---|
| 원문에 없는 문장을 근거로 인용 | 항목을 버림 (`no_evidence`) | `test_extract.py` |
| 잘못된 날짜를 줌 | 항목을 버림 (`invalid_date`) | `test_extract.py` |
| `null` 제목/근거 | 문자열 `"None"`으로 바꾸지 않고 버림 | `test_extract.py` |
| JSON이 아닌 텍스트로 답함 | 정확히 1회 재시도 | `test_llm.py` |
| 2회 실패 / 타임아웃 / HTTP 오류 / 키 없음 | 정규식 fallback으로 계속 동작, 화면에 "규칙 기반" 표시 | `test_llm.py`, `test_api.py` |
| (항상) | 호출·실패·버림·fallback 횟수 집계 → `/stats` | `test_llm.py`, `test_api.py` |

테스트는 `LLMClient`에 가짜 `post`를 주입하므로 **API 키와 네트워크 없이** 돌아갑니다.

## CI/CD

`push → test → build → deploy` ([.github/workflows/ci.yml](.github/workflows/ci.yml))

- `test`: `pytest`. 실패하면 `build`, `deploy`는 실행되지 않음 (`needs`).
- `build`: main push에서만, Docker Hub에 `:<sha>`, `:latest` 푸시.
- `deploy`: self-hosted runner에서 [scripts/deploy.sh](scripts/deploy.sh) 실행 → `/health`가 `ok` + 새 커밋 버전이 될 때까지 대기 → 안 되면 이전 이미지로 롤백.
- PR에서는 `test`만 실행.

| 이름 | 종류 | 사용처 |
|---|---|---|
| `DOCKERHUB_USERNAME` | Secret | build, deploy |
| `DOCKERHUB_TOKEN` | Secret | build, deploy |
| `FACTCHAT_API_KEY` | Secret | deploy만 |
| `FACTCHAT_BASE_URL`, `FACTCHAT_MODEL` | Variable | deploy만 |

---

## 진행 보고 (2026-11-30)

### 완료
- [x] **Step 0** — `AGENTS.md` (TDD 순서, 금지 규칙), `docs/plan.md` (코드 전 계획), `.gitignore`(`.env`, `data/`)
- [x] **Step 1–2 (TDD)** — 5쌍의 `test:` → `feat:` 커밋, **93개 테스트 통과 (0.7초, 네트워크 없음)**
- [x] **LLM 계약** — 1회 재시도, 검증 실패 항목 버림·개수 기록, 키 없음/실패 시 규칙 기반 fallback
- [x] **웹 서비스** — 회원가입/로그인, 공지 붙여넣기 → 추출 결과(찾은 수·저장 수·버린 수), D-day 목록, 몰림 경고, `/stats`, `/health`
- [x] **CI/CD 파일** — 테스트 게이트, Docker Hub 빌드, self-hosted 배포, `/health` 확인 후 롤백, 볼륨으로 데이터 유지
- [x] 로컬 스모크 테스트: 키 없이 실행 → 회원가입 → 공지 2줄 추출(규칙 기반) → `/api/deadlines`에 2건, `/health` ok

### 커밋 기록 (test → feat 순서)
```
de44329 chore: initial commit with .gitignore
0161878 docs: add AGENTS.md rules and implementation plan
42fec0e test: date parsing and D-day rules (R2-date, R3, R4, R8)
bb7fad3 feat: parse deadlines in KST and compute D-day labels
9b9bb40 test: LLM item validation (R1 no_evidence, R2 invalid_date)
72c1b6b feat: validate LLM deadline items against source text
7760f4a test: urgency, dedupe and crowding rules (R5, R6, R7)
2f5a612 feat: classify urgency, merge duplicates, detect crowded days
7679ca2 test: regex fallback and LLM client contract (retry once, fallback, discard count)
2c094ba test: assert on user message content instead of escaped JSON dump
e75b81f feat: ChatKHU client with one retry and regex fallback
024680d test: storage, auth, extract flow, per-user isolation and /health
93d1c71 feat: SQLite storage, accounts, web pages, /api and /health
bf22c14 ci: test gate before Docker build and self-hosted deploy with health-check rollback
```
`2c094ba`는 테스트 자체의 실수(`json.dumps`가 줄바꿈을 이스케이프해 비교가 항상 실패)를 고친 커밋으로, 구현 전에 분리해서 커밋했습니다.

### 테스트 현황
| 파일 | 개수 |
|---|---|
| `test_dates.py` | 17 |
| `test_extract.py` | 14 |
| `test_deadlines.py` | 14 |
| `test_fallback.py` | 7 |
| `test_llm.py` | 15 |
| `test_storage.py` | 11 |
| `test_api.py` | 15 |
| **합계** | **93** |

### 브랜치 (PR용으로 아직 main에 머지하지 않음)
```
main        ← chore: initial commit
docs/plan   ← + AGENTS.md, plan                 → PR #1
feat/core   ← + TDD 5쌍                          → PR #2
ci/gate     ← + Dockerfile, compose, ci.yml     → PR #3
```

### 남은 일
- [ ] GitHub 저장소 연결 → 브랜치 푸시 → PR 3개를 순서대로 머지 (CI가 PR에서 `test` 실행)
- [ ] GitHub Secrets/Variables 등록 (위 표)
- [ ] Docker 이미지 로컬 빌드 확인 (오늘은 Docker Desktop이 일시정지 상태라 미확인)
- [ ] **실제 ChatKHU로 1회 실행** → 실제 응답에서 배운 점을 새 test/fix 커밋으로
- [ ] 일부러 테스트 깨뜨려 push → **차단된 run** 캡처 / revert → **성공 run** 캡처
- [ ] 재배포 후 같은 계정 로그인 확인 (데이터 유지)
- [ ] 서브에이전트 3개(정확성·보안·배포) 리뷰 → 받아들인 지적마다 `test:` → `fix:`
- [ ] 스크린샷, 2쪽 보고서
