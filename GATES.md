# Gates: BUG_HUNT_REPORT_2026-12-13 remediation

OWNS: backend/app/**, backend/tests/_orm_compat.py, backend/tests/test_bugfix_regressions.py, backend/alembic/versions/022_money_numeric.py, frontend/**, docs/BUG_HUNT_REPORT_2026-12-13.md, tools/verify_bugfixes.py, tools/check_no_regressions.py, local.sh, .env.example, render.yaml, GATES.md

Scope: fix every in-scope finding in `docs/BUG_HUNT_REPORT_2026-12-13.md` (all except the time/UTC findings H3/H4/H5/M10), verify them, and upgrade the report.

- [x] G0: this ledger states outcomes that can fail
  CHECK: node /Users/armin/.gapcode/skills/unlazy/scripts/gate-lint.mjs GATES.md
  EXPECT: LINT OK
  EVIDENCE: automatic-evidence=v1; definition-sha256=681a51a71705b0668499f62172c6ce5521a9aef85dc118a82f89eb2b4e2a6d85; exit=0; EXPECT=matched; output-sha256=48630b7361dd44ee870917b12c3d19b9d7bdea738aaca16bb04d4cab83b772d2; output-bytes=8; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe; path=578b02ea31f9/22 entries

- [x] G1: every in-scope fix is present in the source tree
  CHECK: python3 tools/verify_bugfixes.py
  EXPECT: bugfix source verification passed
  EVIDENCE: automatic-evidence=v1; definition-sha256=dbbd759d778ac3bff7a7e98a0bb52edaa8b4174afc739bdf519e0e29f01afc9d; exit=0; EXPECT=matched; output-sha256=c0752149f6518d20d8dfd712da26894509538e6990564ad3919fee7c6bb2d5d7; output-bytes=86; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe; path=578b02ea31f9/22 entries

- [x] G2: behavioural regressions for C1/C2/H1/M2/M3/M7/L3/L4/L5/M9 pass
  CHECK: DATABASE_URL=sqlite:///./_gate_regressions.db ALLOW_SQLITE_FALLBACK=true LICENSE_ENFORCEMENT_ENABLED=false python3 -m pytest tests/test_bugfix_regressions.py -q && echo BUGFIX_REGRESSION_OK
  EXPECT: BUGFIX_REGRESSION_OK
  CWD: backend
  EVIDENCE: automatic-evidence=v1; definition-sha256=faf434a07bc7cb9b7efeecc9e91f3beda9487bfda284071933a5dba3e9651597; exit=0; EXPECT=matched; output-sha256=de70b1202f4f4f86a3eb84153ccb3a52bfb6f045d1c59cd8beda0b92397275c0; output-bytes=3270; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe/backend; path=578b02ea31f9/22 entries

- [x] G3: adjacent billing/invoice/session/backup suites still pass
  CHECK: DATABASE_URL=sqlite:///./_gate_adjacent.db ALLOW_SQLITE_FALLBACK=true LICENSE_ENFORCEMENT_ENABLED=false python3 -m pytest tests/test_h2_void_invoice_session_lifecycle.py tests/test_grouped_orders_and_partial_settlement.py tests/test_invoice_boardgame_share_split.py tests/test_v17_normal_cafe_mode.py tests/test_backup_registry_coverage.py -q && echo ADJACENT_SUITES_OK
  EXPECT: ADJACENT_SUITES_OK
  CWD: backend
  EVIDENCE: automatic-evidence=v1; definition-sha256=178365be10e6dff0398d4eb1c57c828d67b1714bf5de07da57cd9596120b80d4; exit=0; EXPECT=matched; output-sha256=393cad10f64bdf724b9b4edbd8bdc6c42ada94cd151466b6fddd4f7f2eeccb4a; output-bytes=19528; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe/backend; path=578b02ea31f9/22 entries

- [x] G4: the report carries an upgraded per-finding remediation status
  CHECK: python3 tools/verify_bugfixes.py --report
  EXPECT: bugfix report verification passed
  EVIDENCE: automatic-evidence=v1; definition-sha256=1029f5567eccba27147219c39c169a6d13bf3bdcf308464e44fdc8298b07f01e; exit=0; EXPECT=matched; output-sha256=4c0da76bda13fcca77b7878be9448437d6e323cf9a2a3d0ba0a3278752505f0f; output-bytes=97; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe; path=578b02ea31f9/22 entries

- [x] G5: the frontend type-checks with build errors no longer ignored
  CHECK: npx tsc --noEmit && echo FRONTEND_TYPECHECK_OK
  EXPECT: FRONTEND_TYPECHECK_OK
  CWD: frontend
  EVIDENCE: automatic-evidence=v1; definition-sha256=3eda467ea30645b38dc205e33c0780ef4879625d95e4d96bd6cc6f30529e98f8; exit=0; EXPECT=matched; output-sha256=471140ccc5e09362ca091dda0786a8e196327e7812a46f50f50e2bc50cddab83; output-bytes=22; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe/frontend; path=578b02ea31f9/22 entries

- [x] G6: the working tree adds no new backend test failures versus HEAD
  CHECK: python3 tools/check_no_regressions.py
  EXPECT: NO NEW TEST FAILURES
  EVIDENCE: automatic-evidence=v1; definition-sha256=ecd3b7874953b215553088b5587372aca7aa4cf28e431f96238623340b8eedf6; exit=0; EXPECT=matched; output-sha256=987d598e6d47c03907149ebedca6b330c0c0dab396bcdebaf7bfbdaba6e106f6; output-bytes=193; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe; path=578b02ea31f9/22 entries
