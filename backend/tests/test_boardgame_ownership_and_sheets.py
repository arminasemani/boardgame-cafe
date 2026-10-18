from app.models.shelf import Shelf, ShelfPosition
from app.models.boardgame import Boardgame
from app.models.employee import Employee
from app.services.google_sheets_service import (
    SHEET_HEADERS,
    format_boardgame_to_sheet_row,
    parse_sheet_row_to_boardgame_dict,
)


def test_boardgame_personnel_saved_and_restored_in_backup(client, admin_headers, db):
    """تست بند ۱: ذخیره و بازیابی کامل پرسنل آموزش‌دهنده بردگیم در فایل پشتیبان (Backup)"""
    # ایجاد یک پرسنل در بخش کارکنان
    emp = Employee(name="امیر مربی بردگیم", phone="09121112233", role="گیم مستر", is_active=True)
    db.add(emp)
    db.commit()
    db.refresh(emp)

    # ثبت بازی جدید با پرسنل آموزش‌دهنده (هم کاربر ادمین و هم پرسنل)
    res_create = client.post(
        "/api/v1/boardgames",
        headers=admin_headers,
        json={
            "name": "Terraforming Mars",
            "persian_name": "مریخ‌سازی",
            "english_name": "Terraforming Mars",
            "category": "استراتژی",
            "difficulty": "سخت",
            "min_players": 1,
            "max_players": 5,
            "estimated_play_time": 120,
            "owner_name": "کافه",
            "ownership_type": "cafe",
            "is_original": True,
            "personnel_ids": [1, -emp.id],
        },
    )
    assert res_create.status_code == 200
    game_data = res_create.json()
    game_id = game_data["id"]
    assert len(game_data["personnel"]) == 2

    # تهیه خروجی پشتیبان (Export Backup)
    res_export = client.post("/api/v1/backup/export", headers=admin_headers)
    assert res_export.status_code == 200
    bundle = res_export.json()["backup_bundle"]

    # بررسی وجود پرسنل آموزش‌دهنده هم در جدول boardgame_personnel و هم داخل رکورد boardgames
    assert len(bundle["data"]["boardgame_personnel"]) >= 2
    exported_game = next(g for g in bundle["data"]["boardgames"] if g["id"] == game_id)
    assert len(exported_game["personnel"]) == 2
    assert exported_game["personnel_json"] is not None

    # بازیابی کامل دیتابیس (Import Backup با wipe_existing=True)
    res_import = client.post(
        "/api/v1/backup/import",
        headers=admin_headers,
        json={"backup_data": bundle, "wipe_existing": True},
    )
    assert res_import.status_code == 200

    # بررسی اینکه پس از بازیابی، پرسنل آموزش‌دهنده بازی دقیقاً حفظ شده‌اند
    res_after = client.get(f"/api/v1/boardgames/{game_id}", headers=admin_headers)
    assert res_after.status_code == 200
    restored_game = res_after.json()
    assert len(restored_game["personnel"]) == 2
    names = {p["full_name"] for p in restored_game["personnel"]}
    assert "امیر مربی بردگیم" in names


def test_google_sheets_position_contains_only_shelf_and_level(client, admin_headers, db):
    """تست بند ۲: ارسال موقعیت به گوگل شیت صرفاً شامل قفسه و طبقه (بدون جایگاه)"""
    shelf = Shelf(name="قفسه A", description="تست")
    db.add(shelf)
    db.flush()
    pos = ShelfPosition(
        shelf_id=shelf.id,
        level=2,
        position=4,
        label="قفسه A ← طبقه 2 ← جایگاه 4",
        is_occupied=False,
    )
    db.add(pos)
    db.commit()
    db.refresh(pos)

    res_create = client.post(
        "/api/v1/boardgames",
        headers=admin_headers,
        json={
            "name": "Brass Birmingham",
            "persian_name": "برس بیرمنگام",
            "category": "استراتژی",
            "difficulty": "سخت",
            "min_players": 2,
            "max_players": 4,
            "estimated_play_time": 120,
            "shelf_position_id": pos.id,
            "owner_name": "کافه",
            "ownership_type": "cafe",
            "is_original": True,
        },
    )
    assert res_create.status_code == 200
    gid = res_create.json()["id"]

    game_obj = db.query(Boardgame).filter(Boardgame.id == gid).first()
    # در داخل برنامه position_display شامل جایگاه است، اما در ردیف گوگل شیت فقط قفسه و طبقه قرار می‌گیرد
    assert game_obj.position_display == "قفسه A ← طبقه 2 ← جایگاه 4"
    assert game_obj.sheet_position_display == "قفسه A ← طبقه 2"

    sheet_row = format_boardgame_to_sheet_row(game_obj, db=db)
    assert len(sheet_row) == len(SHEET_HEADERS) == 9
    assert sheet_row[4] == "قفسه A ← طبقه 2"
    assert "جایگاه" not in sheet_row[4]


def test_shelf_positions_sorted_and_drag_drop_shifts_level_games(client, admin_headers, db):
    """تست بندهای ۳ و ۴: نمایش جایگاه‌ها به ترتیب شماره و اصلاح خودکار جایگاه کل بازی‌های طبقه هنگام Drag & Drop"""
    # ایجاد دو قفسه مجزا از طریق API
    res_s1 = client.post(
        "/api/v1/shelves",
        headers=admin_headers,
        json={"name": "قفسه اول", "levels": 2, "positions_per_level": 3},
    )
    assert res_s1.status_code == 200
    shelf1 = res_s1.json()

    res_s2 = client.post(
        "/api/v1/shelves",
        headers=admin_headers,
        json={"name": "قفسه دوم", "levels": 2, "positions_per_level": 3},
    )
    assert res_s2.status_code == 200
    shelf2 = res_s2.json()

    # بررسی مرتب بودن شماره جایگاه‌ها در هر طبقه
    s2_lvl1_positions = [p for p in shelf2["positions"] if p["level"] == 1]
    assert [p["position"] for p in s2_lvl1_positions] == [1, 2, 3]

    # قرار دادن ۳ بازی در طبقه ۱ قفسه دوم (جایگاه‌های ۱، ۲، ۳)
    g_ids_s2 = []
    for idx, pos_obj in enumerate(s2_lvl1_positions, start=1):
        r = client.post(
            "/api/v1/boardgames",
            headers=admin_headers,
            json={
                "name": f"Game S2-{idx}",
                "persian_name": f"بازی قفسه دوم {idx}",
                "category": "استراتژی",
                "difficulty": "متوسط",
                "min_players": 2,
                "max_players": 4,
                "estimated_play_time": 45,
                "shelf_position_id": pos_obj["id"],
            },
        )
        assert r.status_code == 200
        g_ids_s2.append(r.json()["id"])

    # قرار دادن ۲ بازی در طبقه ۱ قفسه اول (جایگاه‌های ۱ و ۲)
    s1_lvl1_positions = [p for p in shelf1["positions"] if p["level"] == 1]
    g_ids_s1 = []
    for idx in range(2):
        r = client.post(
            "/api/v1/boardgames",
            headers=admin_headers,
            json={
                "name": f"Game S1-{idx+1}",
                "persian_name": f"بازی قفسه اول {idx+1}",
                "category": "خانوادگی",
                "difficulty": "آسان",
                "min_players": 2,
                "max_players": 4,
                "estimated_play_time": 30,
                "shelf_position_id": s1_lvl1_positions[idx]["id"],
            },
        )
        assert r.status_code == 200
        g_ids_s1.append(r.json()["id"])

    # حال بازی اول از «قفسه اول - طبقه ۱ - جایگاه ۱» را با Drag & Drop به «قفسه دوم - طبقه ۱ - جایگاه ۲» منتقل می‌کنیم!
    moved_game_id = g_ids_s1[0]
    remaining_s1_game_id = g_ids_s1[1]

    res_move = client.post(
        "/api/v1/shelves/move-boardgame",
        headers=admin_headers,
        json={
            "boardgame_id": moved_game_id,
            "target_shelf_id": shelf2["id"],
            "target_level": 1,
            "target_position": 2,
        },
    )
    assert res_move.status_code == 200

    # بررسی ۱: در طبقه ۱ قفسه دوم، بازی‌های قبلی جایگاه ۲ و ۳ باید به جایگاه ۳ و ۴ شیفت پیدا کرده باشند!
    db.expire_all()
    g_s2_1 = db.query(Boardgame).filter(Boardgame.id == g_ids_s2[0]).first()
    g_moved = db.query(Boardgame).filter(Boardgame.id == moved_game_id).first()
    g_s2_2 = db.query(Boardgame).filter(Boardgame.id == g_ids_s2[1]).first()
    g_s2_3 = db.query(Boardgame).filter(Boardgame.id == g_ids_s2[2]).first()

    assert g_s2_1.shelf_position.position == 1
    assert g_moved.shelf_position.position == 2
    assert g_s2_2.shelf_position.position == 3
    assert g_s2_3.shelf_position.position == 4

    # بررسی ۲: در طبقه ۱ قفسه اول، بازی دوم که در جایگاه ۲ بود پس از خروج بازی اول به جایگاه ۱ شیفت یافته است!
    g_s1_rem = db.query(Boardgame).filter(Boardgame.id == remaining_s1_game_id).first()
    assert g_s1_rem.shelf_position.position == 1

    # بررسی ۳: جایگاه‌های قفسه دوم در خروجی GET /api/v1/shelves کاملاً به ترتیب ۱، ۲، ۳، ۴ هستند
    res_shelves = client.get("/api/v1/shelves", headers=admin_headers)
    assert res_shelves.status_code == 200
    s2_updated = next(s for s in res_shelves.json() if s["id"] == shelf2["id"])
    s2_lvl1_updated = [p for p in s2_updated["positions"] if p["level"] == 1]
    assert [p["position"] for p in s2_lvl1_updated] == [1, 2, 3, 4]
