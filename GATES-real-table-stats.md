# Gates: Real/non-real table statistics (cafe_tables.is_real)

OWNS: backend/app/models/table.py, backend/app/schemas/table.py, backend/app/api/v1/tables.py, backend/app/api/v1/reports.py, backend/app/services/dashboard_service.py, backend/init_db.py, backend/alembic/versions/022_cafe_tables_is_real.py, backend/scripts/verify_real_table_migration.py, backend/tests/test_real_table_statistics.py, frontend/src/types/index.ts, frontend/src/app/tables/page.tsx, frontend/src/app/reports/page.tsx, README.md

Scope: non-real cafe tables (personnel, events, bookkeeping) are excluded only from dashboard table KPIs, the table report, and the table-report Excel export; every operational screen keeps showing them.

- [x] G0: this ledger states outcomes that can fail
  CHECK: node /Users/armin/.gapcode/skills/unlazy/scripts/gate-lint.mjs GATES.md
  EXPECT: LINT OK
  EVIDENCE: automatic-evidence=v1; definition-sha256=681a51a71705b0668499f62172c6ce5521a9aef85dc118a82f89eb2b4e2a6d85; exit=0; EXPECT=matched; output-sha256=48630b7361dd44ee870917b12c3d19b9d7bdea738aaca16bb04d4cab83b772d2; output-bytes=8; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe; path=578b02ea31f9/22 entries

- [x] G1: dashboard/report/export/normal-mode/backup tests prove only real tables are counted
  CHECK: DATABASE_URL=sqlite:///./test_real_table_gate.db ALLOW_SQLITE_FALLBACK=true LICENSE_ENFORCEMENT_ENABLED=false python3 -m pytest tests/test_real_table_statistics.py -q && echo REAL_TABLE_TESTS_OK
  EXPECT: REAL_TABLE_TESTS_OK
  CWD: backend
  EVIDENCE: automatic-evidence=v1; definition-sha256=d8348f7ea8310eaf971b52fd4823255d58fa3ef1d55b8b6dacfa604133621aab; exit=0; EXPECT=matched; output-sha256=16a56be2ee4aea971305742ffea582cb2eca39d1470e43368e95b8d419fff8f5; output-bytes=6085; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe/backend; path=578b02ea31f9/22 entries

- [x] G2: adjacent invoice, normal-cafe-mode, and backup-registry regressions still pass
  CHECK: DATABASE_URL=sqlite:///./test_regression_gate.db ALLOW_SQLITE_FALLBACK=true LICENSE_ENFORCEMENT_ENABLED=false python3 -m pytest tests/test_invoice_boardgame_share_split.py tests/test_v17_normal_cafe_mode.py tests/test_backup_registry_coverage.py -q && echo REGRESSION_OK
  EXPECT: REGRESSION_OK
  CWD: backend
  EVIDENCE: automatic-evidence=v1; definition-sha256=26a1b12fe728724e7f2ca0320823d5ee7b3f8a8293921de3fe3846b7782f5c23; exit=0; EXPECT=matched; output-sha256=1aeacea4ca54706ec599c9de2f9acbc41b6408a650adf4e50fa9487e8131a4cf; output-bytes=7824; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe/backend; path=578b02ea31f9/22 entries

- [x] G3: model, bootstrap patch, and 022 migration define is_real as NOT NULL with a truthy default
  CHECK: ALLOW_SQLITE_FALLBACK=true LICENSE_ENFORCEMENT_ENABLED=false python3 scripts/verify_real_table_migration.py
  EXPECT: MIGRATION_022_OK
  CWD: backend
  EVIDENCE: automatic-evidence=v1; definition-sha256=13ab010bb9984b99e9b3aa7d9fe960fb39b63a90ba995849a51f557067a69527; exit=0; EXPECT=matched; output-sha256=1479f2b39a7311287b35493436a6794c7885b1e575599f947d2c3a6d876974bd; output-bytes=606; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe/backend; path=578b02ea31f9/22 entries

- [x] G4: the tables screen wires the real/non-real tag through create, edit, badge, and bulk tab actions
  CHECK: python3 -c 'import sys; s=open("src/app/tables/page.tsx", encoding="utf-8").read(); toks=["is_real","newIsReal","editIsReal","handleBulkSetReal","غیرواقعی"]; m=[t for t in toks if t not in s]; print("FRONTEND_WIRING_OK") if not m else sys.exit("FRONTEND_MISSING:" + ",".join(m))'
  EXPECT: FRONTEND_WIRING_OK
  CWD: frontend
  EVIDENCE: automatic-evidence=v1; definition-sha256=7f8795443127575ca7811a2948c1f38815b3d5d82b29e051eca9fa3bc50e13f3; exit=0; EXPECT=matched; output-sha256=31735f6dded700020a0982ff1891b3fc3f820fff688170fe64aa193611f2db68; output-bytes=19; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe/frontend; path=578b02ea31f9/22 entries

- [x] G5: the frontend builds against the new field
  CHECK: npm run build && echo FRONTEND_BUILD_OK
  EXPECT: FRONTEND_BUILD_OK
  CWD: frontend
  EVIDENCE: automatic-evidence=v1; definition-sha256=41f45e3caab634eedeb5da56e60a7b06d292e398592d2ec64eedcd281bf92f73; exit=0; EXPECT=matched; output-sha256=85574357d4cce6a727d55c4b14f8149a48410b75a64f7b6c7d3fbc876acbae52; output-bytes=2854; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe/frontend; path=578b02ea31f9/22 entries
