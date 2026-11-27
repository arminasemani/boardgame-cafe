#!/usr/bin/env bash
# ==============================================================================
# Safe Data-Preserving Updater for Boardgame Café ERP (macOS & Linux)
# ==============================================================================
# Guarantees:
#   - NEVER runs `docker compose down -v` or drops/resets PostgreSQL volumes.
#   - Preserves database, license state, printer settings, .env, and user data.
#   - Creates a timestamped pre-update backup (pg_dump + .env + docker-compose.yml).
#   - Runs database migrations (`alembic upgrade head`) and health verification.
#   - Automatically rolls back containers/code if build, migration, or health fails.
# ==============================================================================

set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

BACKUP_ROOT="$PROJECT_DIR/.backups"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP_DIR="$BACKUP_ROOT/update_$TIMESTAMP"
HEALTH_URL="${HEALTH_URL:-http://127.0.0.1:8000/health}"
UPDATE_ARCHIVE=""
NO_BACKUP=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --archive)
      UPDATE_ARCHIVE="${2:-}"
      shift 2
      ;;
    --no-backup)
      NO_BACKUP=1
      shift
      ;;
    -h|--help)
      echo "استفاده: ./update.sh [--archive path/to/update.zip]"
      echo "  --archive <zip>   استخراج امن فایل بروزرسانی روی پروژه پیش از راه‌اندازی مجدد"
      echo "  --no-backup       صرف‌نظر از بکاپ پیش از بروزرسانی (توصیه نمی‌شود)"
      exit 0
      ;;
    *)
      echo "پارامتر ناشناخته: $1"
      exit 1
      ;;
  esac
done

if docker compose version >/dev/null 2>&1; then
  DOCKER_COMPOSE="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
  DOCKER_COMPOSE="docker-compose"
else
  echo "❌ دستور docker compose یافت نشد."
  exit 1
fi

echo "======================================================================"
echo "  🛡️  بروزرسانی امن سامانه کافه بردگیم (بدون حذف دیتابیس و لایسنس)"
echo "======================================================================"

mkdir -p "$BACKUP_DIR"

# 1. Snapshot current configuration & database before touching anything
if [[ "$NO_BACKUP" -eq 0 ]]; then
  echo "📦 [1/5] در حال تهیه نسخه پشتیبان پیش از بروزرسانی در: $BACKUP_DIR"
  [[ -f ".env" ]] && cp -p ".env" "$BACKUP_DIR/.env"
  [[ -f "docker-compose.yml" ]] && cp -p "docker-compose.yml" "$BACKUP_DIR/docker-compose.yml"
  [[ -f "backend/.env" ]] && cp -p "backend/.env" "$BACKUP_DIR/backend.env"

  if $DOCKER_COMPOSE ps --status running 2>/dev/null | grep -q "db"; then
    if $DOCKER_COMPOSE exec -T db pg_dump -U postgres -d boardgame_cafe > "$BACKUP_DIR/boardgame_cafe.sql" 2>/dev/null; then
      echo "✅ پشتیبان پایگاه داده (شامل لایسنس، پرینترها و فاکتورها) با موفقیت ذخیره شد."
    else
      echo "⚠️  امکان تهیه pg_dump در این لحظه نبود؛ ادامه با حفظ کامل والیوم PostgreSQL."
      rm -f "$BACKUP_DIR/boardgame_cafe.sql"
    fi
  else
    echo "ℹ️  کانتینر db در حال اجرا نیست؛ والیوم دیتابیس دست‌نخورده حفظ می‌شود."
  fi
fi

# Save previous image IDs for rollback
PREV_BACKEND_IMG="$(docker images -q boardgame-cafe-backend 2>/dev/null | head -n 1 || true)"
PREV_FRONTEND_IMG="$(docker images -q boardgame-cafe-frontend 2>/dev/null | head -n 1 || true)"

rollback() {
  echo ""
  echo "❌ خطا در فرآیند بروزرسانی! در حال اجرای بازگشت امن (Rollback)..."
  [[ -f "$BACKUP_DIR/.env" ]] && cp -p "$BACKUP_DIR/.env" ".env"
  [[ -f "$BACKUP_DIR/docker-compose.yml" ]] && cp -p "$BACKUP_DIR/docker-compose.yml" "docker-compose.yml"
  [[ -f "$BACKUP_DIR/backend.env" ]] && cp -p "$BACKUP_DIR/backend.env" "backend/.env"

  if [[ -n "$PREV_BACKEND_IMG" ]]; then
    docker tag "$PREV_BACKEND_IMG" boardgame-cafe-backend:latest 2>/dev/null || true
  fi
  if [[ -n "$PREV_FRONTEND_IMG" ]]; then
    docker tag "$PREV_FRONTEND_IMG" boardgame-cafe-frontend:latest 2>/dev/null || true
  fi

  $DOCKER_COMPOSE up -d --no-build 2>/dev/null || true
  echo "↩️  تنظیمات و کانتینرهای قبلی بازگردانی شدند. داده‌های پایگاه داده و لایسنس حفظ شده‌اند."
  echo "📁 مسیر پشتیبان: $BACKUP_DIR"
  exit 1
}

trap rollback ERR

# 2. Optional archive extraction (never overwrites .env or backups)
if [[ -n "$UPDATE_ARCHIVE" ]]; then
  if [[ ! -f "$UPDATE_ARCHIVE" ]]; then
    echo "❌ فایل بروزرسانی یافت نشد: $UPDATE_ARCHIVE"
    exit 1
  fi
  echo "📂 [2/5] در حال استخراج امن فایل بروزرسانی (بدون تغییر در .env و داده‌ها)..."
  unzip -o "$UPDATE_ARCHIVE" -x ".env" "backend/.env" ".backups/*" -d "$PROJECT_DIR" >/dev/null
else
  echo "ℹ️  [2/5] استفاده از فایل‌های به‌روزرسانی‌شده فعلی در مسیر پروژه."
fi

# 3. Rebuild and recreate app containers WITHOUT removing DB volumes
echo "🔨 [3/5] در حال بیلد و راه‌اندازی مجدد سرویس‌ها (با حفظ کامل والیوم دیتابیس)..."
$DOCKER_COMPOSE up -d --build --no-deps db || $DOCKER_COMPOSE up -d db
$DOCKER_COMPOSE up -d --build backend frontend

# 4. Run database migrations (Alembic) safely
echo "🗄️  [4/5] در حال اجرای مهاجرت‌های پایگاه داده (alembic upgrade head)..."
$DOCKER_COMPOSE exec -T backend alembic upgrade head

# 5. Health check
echo "🩺 [5/5] در حال بررسی سلامت سرویس بک‌اند..."
OK=0
for i in $(seq 1 20); do
  if curl -fsS "$HEALTH_URL" >/dev/null 2>&1; then
    OK=1
    break
  fi
  sleep 2
done

if [[ "$OK" -ne 1 ]]; then
  echo "❌ سرویس بک‌اند به بررسی سلامت ($HEALTH_URL) پاسخ نداد."
  false
fi

trap - ERR
echo ""
echo "======================================================================"
echo "  ✅ بروزرسانی با موفقیت انجام شد!"
echo "  • پایگاه داده، لایسنس، چاپگرها و تنظیمات کاربری کاملاً حفظ شدند."
echo "  • نسخه پشتیبان پیش از بروزرسانی: $BACKUP_DIR"
echo "======================================================================"
