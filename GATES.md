# Gates: BUG_HUNT_REPORT_2026-12-13 remaining time/UTC findings (H3, H4, H5, M10)

OWNS: backend/app/**, backend/tests/test_time_utc_regressions.py, backend/alembic/versions/024_reservations_utc.py, docs/BUG_HUNT_REPORT_2026-12-13.md, tools/verify_bugfixes.py, GATES.md

Scope: fix the four remaining time/UTC findings in `docs/BUG_HUNT_REPORT_2026-12-13.md` (H3, H4, H5, M10), verify them, and upgrade the report.

- [x] G0: this ledger states outcomes that can fail
  CHECK: node /Users/armin/.gapcode/skills/unlazy/scripts/gate-lint.mjs GATES.md
  EXPECT: LINT OK
  EVIDENCE: automatic-evidence=v1; definition-sha256=681a51a71705b0668499f62172c6ce5521a9aef85dc118a82f89eb2b4e2a6d85; exit=0; EXPECT=matched; output-sha256=48630b7361dd44ee870917b12c3d19b9d7bdea738aaca16bb04d4cab83b772d2; output-bytes=8; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe; path=c6e15245f1e1/20 entries

- [x] G1: shared Tehran time helpers convert UTC-naive storage to Tehran days and wall clock correctly
  CHECK: DATABASE_URL=sqlite:///./_gate_time_utc.db ALLOW_SQLITE_FALLBACK=true LICENSE_ENFORCEMENT_ENABLED=false python3 -m pytest tests/test_time_utc_regressions.py -q -k "time_helpers" && echo TIME_HELPERS_OK
  EXPECT: TIME_HELPERS_OK
  CWD: backend
  EVIDENCE: automatic-evidence=v1; definition-sha256=b43722c76e27004cf4a45ef046c3e768beaf1e1ed2a377f0854221a44c04a440; exit=0; EXPECT=matched; output-sha256=9c842c501c09809cccbdcaa7b67419984e082af4449afd2d69a11c549ecf159a; output-bytes=1921; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe/backend; path=c6e15245f1e1/20 entries

- [x] G2: H3 dashboard "today" window uses Tehran midnight, not UTC midnight
  CHECK: DATABASE_URL=sqlite:///./_gate_time_utc.db ALLOW_SQLITE_FALLBACK=true LICENSE_ENFORCEMENT_ENABLED=false python3 -m pytest tests/test_time_utc_regressions.py -q -k "h3_dashboard" && echo H3_OK
  EXPECT: H3_OK
  CWD: backend
  EVIDENCE: automatic-evidence=v1; definition-sha256=dd5b1307272505e4ff33542a8b90b7111ac4b027748da484bb7c786933a86f7e; exit=0; EXPECT=matched; output-sha256=966d8c1b18b16f2cb6ebd7257d9c1daf83cf0ad9f884c614dbef965618b54825; output-bytes=2443; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe/backend; path=c6e15245f1e1/20 entries

- [x] G3: H4 printed receipts, kitchen tickets, exports and audit render Tehran wall-clock time
  CHECK: DATABASE_URL=sqlite:///./_gate_time_utc.db ALLOW_SQLITE_FALLBACK=true LICENSE_ENFORCEMENT_ENABLED=false python3 -m pytest tests/test_time_utc_regressions.py -q -k "h4_" && echo H4_OK
  EXPECT: H4_OK
  CWD: backend
  EVIDENCE: automatic-evidence=v1; definition-sha256=ebd43c196bb8f1bde7d143ad0989d5bc8204de023ac8f91ae866187ff4027801; exit=0; EXPECT=matched; output-sha256=960e72944520ae82d5b527c6ef07a35bfb0a72becd0de63ec9ae5a83d40242f1; output-bytes=2778; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe/backend; path=c6e15245f1e1/20 entries

- [x] G4: H5 daily and Jalali-month report buckets use Tehran day boundaries
  CHECK: DATABASE_URL=sqlite:///./_gate_time_utc.db ALLOW_SQLITE_FALLBACK=true LICENSE_ENFORCEMENT_ENABLED=false python3 -m pytest tests/test_time_utc_regressions.py -q -k "h5_" && echo H5_OK
  EXPECT: H5_OK
  CWD: backend
  EVIDENCE: automatic-evidence=v1; definition-sha256=38022ba6da07fc28fef3f9e09d0db4a82c29a5eacb1c0522584c45ceb32a19e9; exit=0; EXPECT=matched; output-sha256=141fb06d651a1d352730d4bf18dbcd6a472ae089f4f0dd99169c8df505fea44c; output-bytes=2455; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe/backend; path=c6e15245f1e1/20 entries

- [x] G5: M10 reservations are stored UTC-naive, round-trip as UTC, and compare consistently
  CHECK: DATABASE_URL=sqlite:///./_gate_time_utc.db ALLOW_SQLITE_FALLBACK=true LICENSE_ENFORCEMENT_ENABLED=false python3 -m pytest tests/test_time_utc_regressions.py -q -k "m10_" && echo M10_OK
  EXPECT: M10_OK
  CWD: backend
  EVIDENCE: automatic-evidence=v1; definition-sha256=7d941e23c789336e1486cec0d6c1ab45bb14b68152986384e66a0eb77f1b2801; exit=0; EXPECT=matched; output-sha256=fb37d27de0d712126af5ab9daee40a6976d32301d6e9f94db47e9501b9d02b26; output-bytes=2771; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe/backend; path=c6e15245f1e1/20 entries

- [x] G6: the report marks every finding fixed and the source/report verification passes
  CHECK: python3 tools/verify_bugfixes.py && python3 tools/verify_bugfixes.py --report && echo REPORT_VERIFIED
  EXPECT: REPORT_VERIFIED
  EVIDENCE: automatic-evidence=v1; definition-sha256=40b44c996b3676f2a8dbd3e6f2c6446912466a088e5c708308df216a308196df; exit=0; EXPECT=matched; output-sha256=6cd62810731e9dcd1da6fc01128950612d1a8f16a8cc4724b91bf9a49c2697e0; output-bytes=191; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe; path=c6e15245f1e1/20 entries

- [x] G7: the working tree adds no new backend test failures versus HEAD
  CHECK: python3 tools/check_no_regressions.py
  EXPECT: NO NEW TEST FAILURES
  EVIDENCE: automatic-evidence=v1; definition-sha256=ecd3b7874953b215553088b5587372aca7aa4cf28e431f96238623340b8eedf6; exit=0; EXPECT=matched; output-sha256=987d598e6d47c03907149ebedca6b330c0c0dab396bcdebaf7bfbdaba6e106f6; output-bytes=193; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe; path=c6e15245f1e1/20 entries

- [x] G8: the frontend still type-checks cleanly
  CHECK: npx tsc --noEmit && echo FRONTEND_TYPECHECK_OK
  EXPECT: FRONTEND_TYPECHECK_OK
  CWD: frontend
  EVIDENCE: automatic-evidence=v1; definition-sha256=3eda467ea30645b38dc205e33c0780ef4879625d95e4d96bd6cc6f30529e98f8; exit=0; EXPECT=matched; output-sha256=471140ccc5e09362ca091dda0786a8e196327e7812a46f50f50e2bc50cddab83; output-bytes=22; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe/frontend; path=c6e15245f1e1/20 entries
