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
| `FACTCHAT_API_KEY` | FactChat(ChatKHU) API 키 (GitHub Secrets / `.env`에만) | 없음 → 규칙 기반 |
| `FACTCHAT_BASE_URL` | `https://factchat-cloud.mindlogic.ai/v1/gateway` | 없음 → 규칙 기반 |
| `FACTCHAT_MODEL` | 모델 이름 (빈 값이면 기본값) | `gpt-5.4-nano` |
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
| R4 | 연도 없는 날짜 → 올해. 단 60일 넘게 지났으면 내년 (12월에 "1/5" → 내년, 11/30에 "11/29" → 어제=지남) | `test_dates.py` |
| R5 | 남은 시간 <0 `overdue` / <24h `urgent` / <72h `soon` / 그 외 `normal` | `test_deadlines.py` |
| R6 | 과목·정규화 제목·마감이 같으면 → 하나로 병합 (DB에서도 중복 저장 안 함) | `test_deadlines.py`, `test_storage.py` |
| R7 | 같은 KST 날짜에 마감 3개 이상 → 몰림 경고 | `test_deadlines.py`, `test_api.py` |
| R8 | D-day는 KST 자정 기준 (오늘 마감 = `D-DAY`) | `test_dates.py` |
| R9 | 다른 사용자의 마감은 보거나 지울 수 없다 | `test_storage.py`, `test_api.py` |
| R10 | 같은 DB로 앱을 다시 띄우면 계정·마감이 남아 있다 (재배포) | `test_storage.py`, `test_api.py` |
| R11 | 근거에 "12/18 자정"이 있고 LLM이 12/18 00:00을 주면 → 12/18 23:59:59 (실제 LLM 실행에서 발견) | `test_extract.py` |
| R12 | 근거에 날짜가 적혀 있는데 LLM의 `due`가 그 날짜가 아니면 → 버리고 `date_mismatch`, 기준 시각 −30일~+400일 밖이면 `out_of_range` | `test_extract.py` |
| R13 | 규칙 기반 추출도 `12/9(수) 18:00`, `오후 6시 30분`, `18시` 같은 시각을 읽는다 | `test_fallback.py` |

## LLM 계약과 fallback

| LLM이… | 제품은… | 테스트 |
|---|---|---|
| 원문에 없는 문장을 근거로 인용 | 항목을 버림 (`no_evidence`) | `test_extract.py` |
| 잘못된 날짜를 줌 | 항목을 버림 (`invalid_date`) | `test_extract.py` |
| 근거 문장과 다른 날짜를 줌 | 항목을 버림 (`date_mismatch`) | `test_extract.py` |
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
| `DOCKERHUB_USERNAME` | Secret | build (이미지 이름은 deploy에서도 사용) |
| `DOCKERHUB_TOKEN` | Secret (Read & Write) | build만 — deploy는 public 이미지를 pull만 함 |
| `FACTCHAT_API_KEY` | Secret | deploy만 |
| `FACTCHAT_BASE_URL`, `FACTCHAT_MODEL` | Variable | deploy만 |

---

## 진행 보고 (2026-11-30)

### 요구사항 체크
| 요구사항 | 상태 | 증거 |
|---|---|---|
| 실제 문제를 푸는 제품 | ✅ | 공지 → 마감 추출 → D-day 대시보드, 로그인·데이터 유지 |
| 규칙 3개 이상 test-first | ✅ | R1–R13, `test:` 커밋이 항상 `fix:`/`feat:`보다 먼저 (아래 기록) |
| LLM 1회 이상 + 검증 + fallback | ✅ | FactChat gateway `gpt-5.4-nano` 실제 호출 성공, 검증·재시도·규칙 기반 fallback |
| 실패하면 배포를 막는 CI | ✅ | run [46394996966](https://github.com/kyungrae2002/opsw_hw_6/actions/runs/46394996966): test ✗ → build·deploy skipped |
| Docker 자동 배포, 비밀값 없음 | ✅ | run [46395972612](https://github.com/kyungrae2002/opsw_hw_6/actions/runs/46395972612): test → build → deploy ✓, `/health` version = commit sha |
| AGENTS.md, 코드 전 계획 | ✅ | `AGENTS.md`, `docs/plan.md` (PR #1) |
| 서브에이전트 리뷰 → 수정 | ✅ | 아래 "리뷰 반영" (10건 중 6건 반영) |
| feature 브랜치 → PR 머지 | ✅ | PR #1–#6 |
| 보고서·스크린샷 | ⬜ | 사용자 작업 (아래 "스크린샷 가이드") |

### 배포·운영 중 만난 에러와 해결
| # | 에러 (로그) | 원인 | 해결 |
|---|---|---|---|
| 1 | build: `Username and password required` | Secrets 등록 전에 run 실행 | Secrets 등록 후 재실행 |
| 2 | build: `401 Unauthorized: access token has insufficient scopes` | Docker Hub 토큰이 읽기 전용 | **Read & Write** 토큰으로 교체 |
| 3 | deploy: `error storing credentials ... User interaction is not allowed. (-25308)` | launchd로 도는 Mac runner가 키체인(`credsStore: desktop`)에 접근 불가 | deploy job에서 `docker login` 제거 (public 이미지 pull만) — PR #3 |
| 4 | deploy: `failed to connect to the docker API at unix:///Users/.../docker.sock` | Docker Desktop이 꺼져 있음 | Docker Desktop 실행 후 deploy 재실행 (운영 메모: Mac 로그인 시 Docker 자동 시작 필요) |
| 5 | (LLM) `FACTCHAT_BASE_URL=https://chat.khu.ac.kr/` → 404 HTML | 웹 UI 주소였음 | 공식 문서에서 gateway 주소 확인 → `https://factchat-cloud.mindlogic.ai/v1/gateway` |
| 6 | (LLM) 모델 `gpt-5-nano` | gateway 모델 목록에 없음 | `gpt-5.4-nano`로 변경 |

### 실제 LLM 실행에서 배운 것 (PR #5)
원문 `최종 결과물은 12/18 자정까지 깃헙에 올리세요.` → LLM 응답 `2026-12-18T00:00` (하루 앞당겨짐).
형식은 정상이라 기존 검증으로는 못 잡음 → R11 `test:` → `fix:`. 같은 실행에서 LLM은 과거 날짜("지난번 과제는 11월 20일")를 올바르게 제외했고, `calls 1 / failures 0 / discarded 0`.

### 서브에이전트 리뷰 반영 (PR #6)
| # | 지적 | 심각도 | 결정 | 커밋 |
|---|---|---|---|---|
| 1 | fallback이 `12/9(수) 18:00`, `오후 6시`의 시각을 놓쳐 23:59로 저장 | high | ✅ 반영 (R13) | test → fix |
| 2 | LLM `due`가 근거 날짜와 달라도(12/9 ↔ 12/19) 통과 | high | ✅ 반영 (R12) | test → fix |
| 3 | 어제 마감("11/29")이 내년으로 넘어가 D-364 | medium | ✅ 반영 (R4 수정, 60일) | test → fix |
| 4 | `FACTCHAT_MODEL=""`이면 `model:""`로 호출 → 항상 실패 | medium | ✅ 반영 | test → fix |
| 6 | `2026-12-05T23:59`, `…23:59:00` 형식을 `invalid_date`로 버림 | low-med | ✅ 반영 | test → fix |
| 9 | 직전 컨테이너가 멈춰 있으면 롤백 대상 이미지를 못 찾음 | low | ✅ 반영 (`ps -a`) | fix (셸) |
| 5 | 서버 측 세션 만료 없음 | medium | ⏸ 보류 — 스키마 변경 필요, 과제 범위 밖. 쿠키 max_age 30일로 완화 | — |
| 7 | 로그인 CSRF (Origin 검사 없음) | low | ⏸ 보류 — `samesite=lax`로 로그인 후 POST는 보호됨 | — |
| 8 | "3/4 이상" 같은 비율을 날짜로 오인 | low | ⏸ 보류 — R12와 fallback 표시("규칙 기반")로 사용자가 확인 가능 | — |
| 10 | 쿠키 `Secure` 미설정, PBKDF2 10만 회 | low | ❌ 반려(Secure) — 서비스가 http localhost라 켜면 로그인 불가. HTTPS 뒤에 두면 `COOKIE_SECURE=1` | — |

### PR 기록
| PR | 내용 |
|---|---|
| #1 | AGENTS.md, 계획 (`docs/plan.md`) |
| #2 | 핵심 기능 (TDD 5쌍) + CI/CD |
| #3 | deploy에서 docker login 제거 (키체인 에러) |
| #4 | 차단 데모(`demo:`) 되돌리기 |
| #5 | R11 자정 규칙 (실제 LLM 실행에서 발견) |
| #6 | 서브에이전트 리뷰 반영 |

차단 데모는 **한 번만** 의도적으로 main에 직접 push했습니다 (`315d6d4 demo: …`, AGENTS.md의 "main 직접 push 금지"에 대한 유일한 예외). 복구는 PR #4로 했습니다.

### 테스트 현황
| 파일 | 개수 |
|---|---|
| `test_dates.py` | 21 |
| `test_extract.py` | 21 |
| `test_deadlines.py` | 14 |
| `test_fallback.py` | 11 |
| `test_llm.py` | 16 |
| `test_storage.py` | 11 |
| `test_api.py` | 15 |
| **합계** | **109** |

### 스크린샷 가이드 (제출용)
1. **차단된 run**: https://github.com/kyungrae2002/opsw_hw_6/actions/runs/46394996966 — test ✗, build·deploy skipped
2. **성공한 run**: 가장 최근 main run (PR #6 머지 후) — test → build → deploy 모두 ✓
3. **동작 중인 서비스**: http://localhost:8000 (로그인 후 대시보드), http://localhost:8000/health, http://localhost:8000/stats
