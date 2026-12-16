# Gates: UI/UX remediation slice 1

OWNS: frontend/src/**, backend/app/api/v1/pos_html.py, tools/verify_ui_ux.py, .unlazy/ui-ux/GATES.md

Scope: deliver the first accessible UI/UX remediation slice from docs/UI_UX_AUDIT.md: shared modal/confirmation/icon/form primitives, removal of native confirmations, core modal migration, toast/mobile-nav/header fixes, and the orders table-selection fix.

- [x] G0: this ledger states outcomes that can fail
  CHECK: python3 tools/verify_ui_ux.py --lint
  EXPECT: UI_UX_LEDGER_OK
  EVIDENCE: automatic-evidence=v1; definition-sha256=2753285dc54e805da7afc9675022a2313bd24f33f52809f4365aedfe22fe6460; exit=0; EXPECT=matched; output-sha256=e2e900042c18bcea9dc0be9dc8c4c560b273cbbf84607f154f0f90fe70960ebd; output-bytes=16; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe; path=97c41b1ea882/18 entries

- [x] G1: shared accessible UI primitives exist and expose the required contracts
  CHECK: python3 tools/verify_ui_ux.py --primitives
  EXPECT: UI_UX_PRIMITIVES_OK
  EVIDENCE: automatic-evidence=v1; definition-sha256=7a513956d0c9ac755621f8c5cf3e2bcf430e78d9533fb3a716db4661eabf0f4c; exit=0; EXPECT=matched; output-sha256=5109fd9f00088a3a01181150f182e0cd427151cfa1e5a9395122144d25382c47; output-bytes=20; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe; path=97c41b1ea882/18 entries

- [x] G2: native confirmations are removed from the frontend and basic POS
  CHECK: python3 tools/verify_ui_ux.py --no-native-confirm
  EXPECT: UI_UX_NO_NATIVE_CONFIRM_OK
  EVIDENCE: automatic-evidence=v1; definition-sha256=3782ecfdf9c64d23ae8b0e93a6da727d889eae7ea90abf605c9ca52b197f9ffa; exit=0; EXPECT=matched; output-sha256=bc14166bf7dc6b53d927a17ae4cff8ba728c78e8283a4ffcead2292190858b9c; output-bytes=27; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe; path=97c41b1ea882/18 entries

- [x] G3: core modals use the shared dialog primitive and the app mounts the confirmation host
  CHECK: python3 tools/verify_ui_ux.py --modal-migration
  EXPECT: UI_UX_MODAL_MIGRATION_OK
  EVIDENCE: automatic-evidence=v1; definition-sha256=583bc82cd9c957c9c47cc3e5a24445c0021926af12c9c492f5ce5baad6f4f387; exit=0; EXPECT=matched; output-sha256=6252068010d7cf581287cc58467aa351544b21f0952f5b512d9ee1a305537902; output-bytes=25; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe; path=97c41b1ea882/18 entries

- [x] G4: toast, mobile navigation, header safety, and orders table selection are fixed
  CHECK: python3 tools/verify_ui_ux.py --ux-fixes
  EXPECT: UI_UX_FIXES_OK
  EVIDENCE: automatic-evidence=v1; definition-sha256=887917bc869b3014358abf15af1df200d6328dcab5008231d71ed2bc03a3593f; exit=0; EXPECT=matched; output-sha256=1753a2480c9908af39656f82f741554119b2fe107392a04641829daad6ce2e56; output-bytes=15; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe; path=97c41b1ea882/18 entries

- [x] G5: frontend TypeScript check passes
  CHECK: /Users/armin/.nvm/versions/node/v24.22.1/bin/node ./node_modules/typescript/bin/tsc --noEmit && echo FRONTEND_TYPECHECK_OK
  EXPECT: FRONTEND_TYPECHECK_OK
  CWD: frontend
  EVIDENCE: automatic-evidence=v1; definition-sha256=e1c56a444dcb2edca548332e2e13d265a6c6030e0de7a58e007fdc6cf2c0e276; exit=0; EXPECT=matched; output-sha256=471140ccc5e09362ca091dda0786a8e196327e7812a46f50f50e2bc50cddab83; output-bytes=22; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe/frontend; path=97c41b1ea882/18 entries

- [x] G6: the patch has no whitespace errors
  CHECK: git diff --check && echo DIFF_CHECK_OK
  EXPECT: DIFF_CHECK_OK
  EVIDENCE: automatic-evidence=v1; definition-sha256=0abf9db152ab0a1230d4ce3c0027b35177f39fab299d9d12b0e632d2ac7fb8ee; exit=0; EXPECT=matched; output-sha256=feec8486656b648336339cd5da9eb6ef1512a1bb4470510a27158354525dbc4e; output-bytes=14; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe; path=97c41b1ea882/18 entries

- [x] G7: the full UI/UX verification script passes
  CHECK: python3 tools/verify_ui_ux.py && echo UI_UX_VERIFICATION_OK
  EXPECT: UI_UX_VERIFICATION_OK
  EVIDENCE: automatic-evidence=v1; definition-sha256=ded761d0bfc41801d0b81254fb6a3de7c4f656b647f2d51aed135316054c06b8; exit=0; EXPECT=matched; output-sha256=5e4d5034f8a8ec9c1c8744d30e5c072c77114c889227ed8630a4bc95f2d7451b; output-bytes=125; shell=/bin/sh; cwd=/Users/armin/Documents/Projects/boardgame-cafe; path=97c41b1ea882/18 entries
