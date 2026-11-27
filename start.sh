#!/usr/bin/env bash
# ==============================================================================
# 🎲 Boardgame Café Management System — Unified Startup Script
# سامانه جامع مدیریت کافه بردگیم — اسکریپت خودکار راه‌اندازی و مدیریت
# ==============================================================================

set -e

# ANSI Color codes for clean output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m' # No Color

# Determine project directory (where start.sh is located)
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$PROJECT_DIR"

print_banner() {
    echo -e "${CYAN}"
    echo "======================================================================"
    echo "       🎲 سامانه جامع مدیریت کافه بردگیم | Boardgame Café ERP"
    echo "======================================================================"
    echo -e "${NC}"
}

log_info() {
    echo -e "${BLUE}ℹ️  [INFO]${NC} $1"
}

log_success() {
    echo -e "${GREEN}✅ [SUCCESS]${NC} $1"
}

log_warning() {
    echo -e "${YELLOW}⚠️  [WARNING]${NC} $1"
}

log_error() {
    echo -e "${RED}❌ [ERROR]${NC} $1"
}

# 1. Detect Docker Compose Command (supports both 'docker compose' and 'docker-compose')
detect_docker() {
    if ! command -v docker &> /dev/null; then
        log_error "نرم‌افزار Docker نصب نیست یا در PATH سیستم یافت نشد."
        echo "لطفاً ابتدا Docker Desktop را از آدرس زیر دانلود و نصب فرمایید:"
        echo "👉 https://www.docker.com/products/docker-desktop/"
        exit 1
    fi

    # Check if Docker daemon is running
    if ! docker info &> /dev/null; then
        log_error "موتور داکر (Docker Daemon) در حال اجرا نیست."
        echo "💡 لطفاً نرم‌افزار Docker Desktop را باز کنید و منتظر بمانید تا وضعیت آن سبز (Engine running) شود."
        exit 1
    fi

    if docker compose version &> /dev/null; then
        DOCKER_COMPOSE="docker compose"
    elif command -v docker-compose &> /dev/null; then
        DOCKER_COMPOSE="docker-compose"
    else
        log_error "دستور docker compose یافت نشد. لطفاً داکر دسکتاپ را به آخرین نسخه بروزرسانی کنید."
        exit 1
    fi
}

# 2. Synchronize config files to avoid Docker Desktop warnings
sync_configs() {
    # If compose.yaml exists with obsolete version or duplicates, ensure docker-compose.yml is standard
    if [ -f "docker-compose.yml" ]; then
        rm -f compose.yaml 2>/dev/null || true
    fi

    # Create .env from template if missing
    if [ ! -f ".env" ] && [ -f ".env.example" ]; then
        cp .env.example .env
        log_info "فایل .env از روی .env.example ایجاد شد."
    fi
}

# 3. Stop containers
stop_services() {
    print_banner
    log_info "در حال توقف و خاموش کردن کانتینرهای سامانه..."
    $DOCKER_COMPOSE down
    log_success "تمامی سرویس‌ها با موفقیت متوقف شدند."
    exit 0
}

# 4. View logs
view_logs() {
    log_info "نمایش زنده لاگ‌های سامانه (برای خروج کلید CTRL+C را بزنید)..."
    $DOCKER_COMPOSE logs -f
    exit 0
}

# 5. Status check
show_status() {
    print_banner
    log_info "وضعیت کانتینرهای سامانه:"
    $DOCKER_COMPOSE ps
    exit 0
}

# 6. Re-seed data
seed_database() {
    print_banner
    log_info "در حال اجرای اسکریپت تزریق و پاک‌سازی داده‌ها (seed.py)..."
    $DOCKER_COMPOSE exec -T backend python seed.py --force-reset
    log_success "داده‌های ۹۸ بردگیم، ۱۲۳ آیتم منو و قفسه‌ها با موفقیت تزریق شدند."
    exit 0
}

# 7. Main startup routine
start_services() {
    local NO_CACHE=""
    if [ "$1" == "--reset" ] || [ "$1" == "reset" ]; then
        NO_CACHE="--no-cache"
        log_info "گزینه بیلد مجدد و ریست پایگاه‌داده فعال شد..."
        log_info "در حال توقف کانتینرها و حذف کامل والیوم دیتابیس (docker compose down -v)..."
        $DOCKER_COMPOSE down -v --remove-orphans 2>/dev/null || true
    fi

    print_banner
    detect_docker
    sync_configs

    log_info "در حال بیلد و راه‌اندازی کانتینرهای سامانه (PostgreSQL + Backend + Frontend)..."
    
    if [ -n "$NO_CACHE" ]; then
        $DOCKER_COMPOSE build --no-cache
    fi

    if ! $DOCKER_COMPOSE up -d --build; then
        echo ""
        log_error "بیلد یا دانلود ایمیج‌های داکر به دلیل اختلال ارتباط یا تحریم Docker Hub (registry-1.docker.io) با تایم‌اوت متوقف شد."
        echo -e "${YELLOW}💡 راهنمای حل سریع مشکل تایم‌اوت و تحریم داکر در ایران:${NC}"
        echo "۱. افزودن میرور معتبر داکر در تنظیمات Docker Desktop (Settings -> Docker Engine) یا فایل /etc/docker/daemon.json:"
        echo '   "registry-mirrors": ["https://docker.arvancloud.ir", "https://docker.iranserver.com", "https://registry.docker.ir"]'
        echo "۲. تنظیم DNS ضدتحریم شکن (178.22.122.100 و 185.51.200.2) یا ۴۰۳ (10.202.10.202)"
        echo "۳. یا راه‌اندازی مستقیم سامانه بدون نیاز به داکر و دانلود ایمیج:"
        echo "   ./local.sh"
        exit 1
    fi

    echo ""
    log_info "در حال بررسی سلامت و آمادگی سرویس‌ها..."

    # Wait for Backend to respond
    local RETRIES=30
    local WAIT_COUNT=0
    local BACKEND_READY=false

    echo -ne "⏳ شکیبایی تا بالا آمدن وب‌سرویس بک‌اند: "
    while [ $WAIT_COUNT -lt $RETRIES ]; do
        if curl -s http://localhost:8000/docs > /dev/null 2>&1; then
            BACKEND_READY=true
            break
        fi
        echo -ne "."
        sleep 2
        WAIT_COUNT=$((WAIT_COUNT + 1))
    done
    echo ""

    if [ "$BACKEND_READY" = true ]; then
        log_success "سرویس بک‌اند FastAPI با موفقیت راه‌اندازی شد."
    else
        log_warning "پاسخ اولیه از بک‌اند دریافت نشد. در حال ادامه بررسی..."
    fi

    # Wait for Frontend
    WAIT_COUNT=0
    local FRONTEND_READY=false
    echo -ne "⏳ شکیبایی تا کامپایل و اجرای فرانت‌اند: "
    while [ $WAIT_COUNT -lt $RETRIES ]; do
        if curl -s http://localhost:3000 > /dev/null 2>&1; then
            FRONTEND_READY=true
            break
        fi
        echo -ne "."
        sleep 2
        WAIT_COUNT=$((WAIT_COUNT + 1))
    done
    echo ""

    if [ "$FRONTEND_READY" = true ]; then
        log_success "رابط کاربری Next.js با موفقیت آماده استفاده شد."
    fi

    # Check Cloudflare Tunnel URL
    local TUNNEL_URL=""
    local T_COUNT=0
    echo -ne "⏳ در حال دریافت آدرس اینترنتی امن تونل Cloudflare: "
    while [ $T_COUNT -lt 10 ]; do
        TUNNEL_URL=$($DOCKER_COMPOSE logs tunnel 2>&1 | grep -o 'https://[-a-zA-Z0-9@:%._\+~#=]*\.trycloudflare\.com' | tail -n 1 || true)
        if [ -n "$TUNNEL_URL" ]; then
            break
        fi
        echo -ne "."
        sleep 2
        T_COUNT=$((T_COUNT + 1))
    done
    echo ""

    if [ -n "$TUNNEL_URL" ]; then
        log_success "آدرس تونل امن اینترنتی با موفقیت آماده شد: $TUNNEL_URL"
    fi

    # Display final summary card
    echo ""
    echo -e "${GREEN}======================================================================${NC}"
    echo -e "${GREEN}🎉 سامانه مدیریت کافه بردگیم با موفقیت راه‌اندازی شد!${NC}"
    echo -e "${GREEN}======================================================================${NC}"
    echo ""
    echo -e "  🌐 ${BOLD}رابط کاربری داخل شبکه کافه (Local):${NC}    http://localhost:3000"
    if [ -n "$TUNNEL_URL" ]; then
        echo -e "  🌍 ${BOLD}دسترسی اینترنتی از راه دور (Cloudflare):${NC} ${CYAN}${BOLD}${TUNNEL_URL}${NC}"
    else
        echo -e "  🌍 ${BOLD}دسترسی اینترنتی از راه دور (Cloudflare):${NC} اجرای دستور ${BOLD}./start.sh --tunnel${NC}"
    fi
    echo -e "  ⚙️  ${BOLD}وب‌سرویس و API بک‌اند (Backend):${NC}         http://localhost:8000"
    echo -e "  📚 ${BOLD}مستندات تعاملی Swagger:${NC}                 http://localhost:8000/docs"
    echo ""
    echo -e "${BOLD}🔑 مشخصات ورود اولیه مدیر سیستم (Admin):${NC}"
    echo -e "   • نام کاربری: ${CYAN}${BOLD}admin${NC}"
    echo -e "   • رمز عبور:   ${CYAN}${BOLD}admin123${NC}"
    echo ""
    echo -e "${YELLOW}💡 دستورات پرکاربرد:${NC}"
    echo -e "   • مشاهده لاگ‌های زنده:      ${BOLD}./start.sh --logs${NC}  یا  ${BOLD}docker compose logs -f${NC}"
    echo -e "   • ریست و راه‌اندازی مجدد دیتابیس: ${BOLD}./start.sh --seed${NC}  یا  ${BOLD}docker compose exec backend python seed.py --force-reset${NC}"
    echo -e "   • بیلد و ریست کامل دیتابیس: ${BOLD}./start.sh --build${NC} یا  ${BOLD}./start.sh --reset${NC}"
    echo -e "   • توقف کامل سامانه:         ${BOLD}./start.sh --stop${NC}  یا  ${BOLD}docker compose down${NC}"
    echo ""
    echo -e "${GREEN}======================================================================${NC}"
}

# Command dispatching
case "$1" in
    --tunnel|-t|tunnel)
        detect_docker
        log_info "در حال دریافت آدرس تونل اینترنتی Cloudflare..."
        T_URL=$($DOCKER_COMPOSE logs tunnel 2>&1 | grep -o 'https://[-a-zA-Z0-9@:%._\+~#=]*\.trycloudflare\.com' | tail -n 1 || true)
        if [ -n "$T_URL" ]; then
            echo ""
            log_success "آدرس اینترنتی فعال سامانه:"
            echo -e "🔗 ${CYAN}${BOLD}$T_URL${NC}"
            echo ""
        else
            log_warning "آدرس تونل هنوز در دسترس نیست یا کانتینر در حال راه‌اندازی است."
            $DOCKER_COMPOSE logs --tail 15 tunnel
        fi
        ;;
    --local|local)
        exec "$PROJECT_DIR/run-local.sh"
        ;;
    --stop|-s|stop)
        detect_docker
        stop_services
        ;;
    --logs|-l|logs)
        detect_docker
        view_logs
        ;;
    --status|ps)
        detect_docker
        show_status
        ;;
    --seed|seed)
        detect_docker
        seed_database
        ;;
    --update|update)
        shift
        exec bash "$PROJECT_DIR/update.sh" "$@"
        ;;
    --restart|restart)
        detect_docker
        log_info "در حال راه‌اندازی مجدد سرویس‌ها..."
        $DOCKER_COMPOSE restart
        log_success "کانتینرها مجدداً راه‌اندازی شدند."
        ;;
    --help|-h|help)
        print_banner
        echo "راهنمای استفاده از اسکریپت start.sh:"
        echo ""
        echo "  ./start.sh           راه‌اندازی خودکار تمامی سرویس‌ها با داکر"
        echo "  ./start.sh --update  بروزرسانی امن (حفظ دیتابیس، لایسنس و چاپگرها + بکاپ و Rollback)"
        echo "  ./start.sh --build   بیلد مجدد بدون حذف اطلاعات دیتابیس"
        echo "  ./start.sh --reset   پاک‌سازی کامل دیتابیس و راه‌اندازی تازه سامانه"
        echo "  ./start.sh --seed    راه‌اندازی مجدد و تنظیم کاربر مدیر
  ./start.sh --tunnel  نمایش آدرس امن اینترنتی Cloudflare Tunnel برای دسترسی از راه دور
  ./start.sh --local   راه‌اندازی مستقیم روی سیستم بدون نیاز به داکر"
        echo "  ./start.sh --logs    مشاهده لحظه‌ای و زنده لاگ‌های سیستم"
        echo "  ./start.sh --status  نمایش وضعیت سلامت و وضعیت کانتینرها"
        echo "  ./start.sh --restart راه‌اندازی مجدد کانتینرها"
        echo "  ./start.sh --stop    توقف و خاموش کردن کامل سرویس‌ها"
        echo ""
        ;;
    *)
        start_services "$@"
        ;;
esac
