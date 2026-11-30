#!/usr/bin/env bash
# 새 이미지로 교체 → /health 가 ok + 새 버전이 될 때까지 대기 → 실패하면 이전 이미지로 되돌린다.
# 필요한 환경 변수: IMAGE, APP_VERSION (+ 선택: FACTCHAT_API_KEY, FACTCHAT_BASE_URL, FACTCHAT_MODEL, HOST_PORT)
set -euo pipefail

: "${IMAGE:?IMAGE is required}"
: "${APP_VERSION:?APP_VERSION is required}"
PROJECT=deadline-inbox
HOST_PORT="${HOST_PORT:-8000}"
HEALTH_URL="http://127.0.0.1:${HOST_PORT}/health"
export HOST_PORT

compose() { docker compose -p "$PROJECT" -f compose.yml "$@"; }

# 직전 컨테이너의 이미지 (롤백용). 멈춰 있거나 재시작 중이어도 찾도록 -a. 첫 배포면 비어 있다.
CID="$(compose ps -a -q web 2>/dev/null || true)"
PREV_IMAGE=""
if [ -n "$CID" ]; then
  PREV_IMAGE="$(docker inspect --format '{{.Config.Image}}' "$CID" 2>/dev/null || true)"
fi
PREV_VERSION=""
if [ -n "$CID" ]; then
  PREV_VERSION="$(docker inspect --format '{{range .Config.Env}}{{println .}}{{end}}' "$CID" | sed -n 's/^APP_VERSION=//p' || true)"
fi
echo "previous image: ${PREV_IMAGE:-<none>} (version ${PREV_VERSION:-<none>})"
echo "new image:      $IMAGE (version $APP_VERSION)"

compose pull web
compose up -d --no-build web

wait_healthy() {
  local want="$1"
  for _ in $(seq 1 30); do
    body="$(curl -fsS "$HEALTH_URL" 2>/dev/null || true)"
    if echo "$body" | grep -q '"status":"ok"' && echo "$body" | grep -q "\"version\":\"$want\""; then
      echo "healthy: $body"
      return 0
    fi
    sleep 2
  done
  return 1
}

if wait_healthy "$APP_VERSION"; then
  echo "deploy ok"
  exit 0
fi

echo "::error::new version did not become healthy"
compose logs --tail 50 web || true
if [ -n "$PREV_IMAGE" ]; then
  echo "rolling back to $PREV_IMAGE"
  IMAGE="$PREV_IMAGE" APP_VERSION="${PREV_VERSION:-rollback}" compose up -d --no-build web
  IMAGE="$PREV_IMAGE" wait_healthy "${PREV_VERSION:-rollback}" || echo "::error::rollback also unhealthy"
fi
exit 1
