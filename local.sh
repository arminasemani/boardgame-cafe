#!/usr/bin/env bash
# ==============================================================================
# 🎲 Boardgame Café Management System — Local Runner (Without Docker)
# اجرای محلی سامانه مدیریت کافه بردگیم بدون داکر
# ==============================================================================

set -e

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

# ANSI Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

echo -e "${CYAN}======================================================================${NC}"
echo -e "${CYAN}   🎲 سامانه مدیریت کافه بردگیم — اجرای محلی مستقیم (بدون داکر)${NC}"
echo -e "${CYAN}======================================================================${NC}"

# 1. Check prerequisites
if ! command -v python3 &> /dev/null; then
    echo -e "${RED}❌ پایتون ۳ یافت نشد. لطفاً Python 3.10 یا بالاتر را نصب نمایید.${NC}"
    exit 1
fi

if ! command -v node &> /dev/null || ! command -v npm &> /dev/null; then
    echo -e "${RED}❌ Node.js یا npm یافت نشد. لطفاً Node.js نسخه 18 یا بالاتر را نصب نمایید.${NC}"
    exit 1
fi

# 2. Trap for clean exit
cleanup() {
    echo ""
    echo -e "${YELLOW}🛑 در حال توقف سرویس‌های محلی...${NC}"
    kill $(jobs -p) 2>/dev/null || true
    echo -e "${GREEN}✅ تمامی سرویس‌ها با موفقیت متوقف شدند.${NC}"
    exit 0
}
trap cleanup SIGINT SIGTERM EXIT

# Free ports 8000 and 3000 if previously occupied by orphaned processes or containers
echo -e "${YELLOW}🧹 آزادسازی خودکار پورت‌های 8000 و 3000 در صورت اشغال بودن...${NC}"
if command -v docker &> /dev/null; then
    docker stop boardgame_cafe_backend boardgame_cafe_frontend 2>/dev/null || true
fi
fuser -k 8000/tcp 2>/dev/null || true
fuser -k 3000/tcp 2>/dev/null || true
pkill -f "uvicorn.*app.main:app" 2>/dev/null || true
sleep 1

# 3. Setup and Run Backend
echo -e "${BLUE}⚙️  [1/2] آماده‌سازی و راه‌اندازی بک‌اند (FastAPI)...${NC}"
cd "$PROJECT_DIR/backend"

# If venv directory exists but activate script is missing (broken/incomplete venv)
if [ -d "venv" ] && [ ! -f "venv/bin/activate" ]; then
    echo -e "${YELLOW}⚠️ پوشه venv ناقص شناسایی شد. حذف و بازسازی مجدد...${NC}"
    rm -rf venv
fi

if [ ! -f "venv/bin/activate" ]; then
    echo -e "📦 ایجاد محیط مجازی پایتون (venv)..."
    if ! python3 -m venv venv 2>/dev/null; then
        echo -e "${YELLOW}⚠️ ماژول python3-venv در اوبونتو نصب نیست. در حال نصب خودکار...${NC}"
        if command -v apt-get &> /dev/null; then
            if [ "$(id -u)" -eq 0 ]; then
                apt-get update && apt-get install -y python3-venv python3-pip
            elif command -v sudo &> /dev/null; then
                sudo apt-get update && sudo apt-get install -y python3-venv python3-pip
            fi
            python3 -m venv venv || true
        fi
    fi
fi

if [ -f "venv/bin/activate" ]; then
    source venv/bin/activate
    PIP_CMD="pip"
    PYTHON_CMD="python"
    UVICORN_CMD="uvicorn"
else
    echo -e "${YELLOW}⚠️ محیط مجازی venv ساخته نشد. در حال استفاده از پایتون اصلی سیستم...${NC}"
    PIP_CMD="pip3"
    PYTHON_CMD="python3"
    UVICORN_CMD="uvicorn"
fi

# Check DNS name resolution and auto-fix if broken
if ! python3 -c "import socket; socket.gethostbyname('pypi.org')" 2>/dev/null; then
    echo -e "${YELLOW}⚠️ خطای DNS سرور شناسایی شد. تنظیم خودکار DNS های معتبر (شکن، کلودفلر و گوگل)...${NC}"
    if [ "$(id -u)" -eq 0 ]; then
        echo -e "nameserver 178.22.122.100\nnameserver 185.51.200.2\nnameserver 1.1.1.1\nnameserver 8.8.8.8" > /etc/resolv.conf 2>/dev/null || true
    fi
fi

# Install Python dependencies only when requirements.txt changed since the last
# successful install (hash stamp). Repeat launches skip pip entirely.
hash_file() {
    if command -v shasum &> /dev/null; then
        shasum -a 256 "$1" | awk '{print $1}'
    elif command -v sha256sum &> /dev/null; then
        sha256sum "$1" | awk '{print $1}'
    else
        cksum "$1" | awk '{print $1"-"$2}'
    fi
}

REQ_HASH="$(hash_file requirements.txt)"
if [ -f "venv/bin/activate" ]; then
    REQ_STAMP="venv/.requirements.sha256"
else
    REQ_STAMP=".requirements.sha256"
fi

if [ -f "$REQ_STAMP" ] && [ "$(cat "$REQ_STAMP" 2>/dev/null)" = "$REQ_HASH" ] \
        && $PYTHON_CMD -c "import sqlalchemy, fastapi, uvicorn" 2>/dev/null; then
    echo -e "${GREEN}✅ کتابخانه‌های بک‌اند از قبل نصب شده‌اند (بدون تغییر در requirements.txt).${NC}"
else
    echo -e "📥 بررسی و نصب کتابخانه‌های بک‌اند..."
    if ! $PIP_CMD install --quiet -r requirements.txt 2>/dev/null; then
        echo -e "${YELLOW}⚠️ ارتباط با سرور اصلی PyPI برقرار نشد. در حال نصب از طریق میرورهای جایگزین...${NC}"
        $PIP_CMD install --quiet -i https://mirror.iranserver.com/pypi/simple/ --trusted-host mirror.iranserver.com -r requirements.txt 2>/dev/null ||     $PIP_CMD install --quiet -i https://pypi.tuna.tsinghua.edu.cn/simple/ --trusted-host pypi.tuna.tsinghua.edu.cn -r requirements.txt 2>/dev/null ||     $PIP_CMD install -r requirements.txt
    fi
    if $PYTHON_CMD -c "import sqlalchemy, fastapi, uvicorn" 2>/dev/null; then
        mkdir -p "$(dirname "$REQ_STAMP")"
        echo "$REQ_HASH" > "$REQ_STAMP"
    fi
fi

if ! $PYTHON_CMD -c "import sqlalchemy, fastapi, uvicorn" 2>/dev/null; then
    echo -e "${RED}❌ کتابخانه‌های پایتون نصب نشدند. لطفاً اتصال اینترنت یا DNS سرور را بررسی فرمایید.${NC}"
    exit 1
fi

# Run migrations and seed data
echo -e "🌱 بررسی پایگاه داده و بارگذاری داده‌های اولیه..."
$PYTHON_CMD init_db.py || $PYTHON_CMD -c "from app.core.database import engine, Base; import app.models; Base.metadata.create_all(bind=engine)"

# Start backend in background
echo -e "🚀 اجرای وب‌سرویس بک‌اند روی پورت 8000..."
# Dev-only default: run without a signed licence unless the caller overrides it.
export LICENSE_ENFORCEMENT_ENABLED="${LICENSE_ENFORCEMENT_ENABLED:-false}"
$UVICORN_CMD app.main:app --host 0.0.0.0 --port 8000 &
BACKEND_PID=$!

# Wait briefly for backend port
sleep 2

# 4. Setup and Run Frontend
echo -e "${BLUE}🌐 [2/2] آماده‌سازی و راه‌اندازی فرانت‌اند (Next.js)...${NC}"
cd "$PROJECT_DIR/frontend"

if [ ! -d "node_modules" ]; then
    echo -e "📦 نصب پکیج‌های فرانت‌اند با npm..."
    if [ -f "package-lock.json" ]; then
        npm ci || npm install
    else
        npm install
    fi
fi

# Start frontend in background
echo -e "🚀 اجرای رابط کاربری فرانت‌اند روی پورت 3000..."
BACKEND_INTERNAL_URL="http://127.0.0.1:8000" NEXT_PUBLIC_API_URL="" npm run dev &
FRONTEND_PID=$!

# 5. Ready message
echo ""
echo -e "${GREEN}======================================================================${NC}"
echo -e "${GREEN}🎉 سامانه با موفقیت به صورت محلی اجرا شد!${NC}"
echo -e "${GREEN}======================================================================${NC}"
echo -e "  🌐 ${BOLD}رابط کاربری (Frontend):${NC}    http://localhost:3000"
echo -e "  ⚙️  ${BOLD}وب‌سرویس بک‌اند (Backend):${NC}  http://localhost:8000"
echo -e "  📚 ${BOLD}مستندات Swagger:${NC}          http://localhost:8000/docs"
echo ""
echo -e "  🔑 ${BOLD}نام کاربری / رمز پیش‌فرض مدیر:${NC} admin / admin123"
echo -e "  ${YELLOW}💡 برای توقف سامانه، کلیدهای Ctrl + C را فشار دهید.${NC}"
echo -e "${GREEN}======================================================================${NC}"

# Wait for background jobs
wait
