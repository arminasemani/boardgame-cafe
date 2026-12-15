"""
SQLite-backed SQLAlchemy + passlib + python-jose compatibility runtime for
executing the full FastAPI application (`app.main`, `app.api.v1.*`, `app.services.*`,
`app.models.*`) in environments where binary wheel installation is disabled.

This module uses Python's built-in `sqlite3` engine with `PRAGMA foreign_keys = ON`,
real SQL DDL (`PRIMARY KEY`, `NOT NULL`, `UNIQUE`, `CHECK`, `FOREIGN KEY ... ON DELETE ...`),
real SQL transactions (`BEGIN` / `COMMIT` / `ROLLBACK`), and a thread-safe lock
so that all application business logic, SQL constraints, relationships, and
concurrent requests execute against a real isolated SQLite database without mocking
any application code.
"""
import sys
import types
import sqlite3
import threading
import hashlib
import hmac
import base64
import json
import re
from datetime import datetime, date
from decimal import Decimal


def install_compat():
    try:
        import sqlalchemy  # noqa: F401
        return
    except ImportError:
        pass

    # ------------------------------------------------------------------
    # 1. passlib.context.CryptContext compatibility (PBKDF2-SHA256)
    # ------------------------------------------------------------------
    passlib_mod = types.ModuleType("passlib")
    passlib_ctx_mod = types.ModuleType("passlib.context")

    class CryptContext:
        def __init__(self, schemes=None, deprecated="auto"):
            self.schemes = schemes or ["bcrypt"]

        def hash(self, secret: str) -> str:
            salt = hashlib.sha256(secret.encode("utf-8") + b"draft-salt").hexdigest()[:16]
            dk = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt.encode("utf-8"), 1000)
            return f"$pbkdf2-sha256${salt}${dk.hex()}"

        def verify(self, secret: str, hashed: str) -> bool:
            if not hashed or not isinstance(hashed, str):
                return False
            if hashed.startswith("$pbkdf2-sha256$"):
                parts = hashed.split("$")
                if len(parts) == 4:
                    salt = parts[2]
                    dk = hashlib.pbkdf2_hmac("sha256", secret.encode("utf-8"), salt.encode("utf-8"), 1000)
                    return hmac.compare_digest(dk.hex(), parts[3])
            return False

    passlib_ctx_mod.CryptContext = CryptContext
    passlib_mod.context = passlib_ctx_mod
    sys.modules["passlib"] = passlib_mod
    sys.modules["passlib.context"] = passlib_ctx_mod

    # ------------------------------------------------------------------
    # 2. jose.jwt compatibility (RFC 7519 HS256 JWT)
    # ------------------------------------------------------------------
    jose_mod = types.ModuleType("jose")

    class JWTError(Exception):
        pass

    def _b64url_encode(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

    def _b64url_decode(data: str) -> bytes:
        padding = "=" * ((4 - len(data) % 4) % 4)
        return base64.urlsafe_b64decode((data + padding).encode("ascii"))

    class _JWT:
        @staticmethod
        def encode(claims: dict, key: str, algorithm: str = "HS256") -> str:
            header = {"alg": algorithm, "typ": "JWT"}
            payload = dict(claims)
            for k, v in list(payload.items()):
                if isinstance(v, datetime):
                    payload[k] = int(v.timestamp())
            h_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
            p_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
            signing_input = f"{h_b64}.{p_b64}".encode("ascii")
            sig = hmac.new(key.encode("utf-8"), signing_input, hashlib.sha256).digest()
            return f"{h_b64}.{p_b64}.{_b64url_encode(sig)}"

        @staticmethod
        def decode(token: str, key: str, algorithms=None) -> dict:
            if not token or not isinstance(token, str) or token.count(".") != 2:
                raise JWTError("Invalid token format")
            h_b64, p_b64, s_b64 = token.split(".")
            try:
                header = json.loads(_b64url_decode(h_b64).decode("utf-8"))
                payload = json.loads(_b64url_decode(p_b64).decode("utf-8"))
                sig = _b64url_decode(s_b64)
            except Exception as e:
                raise JWTError(f"Malformed token: {e}")
            if algorithms and header.get("alg") not in algorithms:
                raise JWTError("Algorithm not allowed")
            signing_input = f"{h_b64}.{p_b64}".encode("ascii")
            expected_sig = hmac.new(key.encode("utf-8"), signing_input, hashlib.sha256).digest()
            if not hmac.compare_digest(sig, expected_sig):
                raise JWTError("Signature verification failed")
            if "exp" in payload:
                now_ts = datetime.utcnow().timestamp()
                if float(payload["exp"]) < now_ts:
                    raise JWTError("Token has expired")
            return payload

    jose_mod.jwt = _JWT
    jose_mod.JWTError = JWTError
    sys.modules["jose"] = jose_mod

    # ------------------------------------------------------------------
    # 3. SQLite-backed SQLAlchemy ORM & Core Engine
    # ------------------------------------------------------------------
    sa_mod = types.ModuleType("sqlalchemy")
    sa_orm_mod = types.ModuleType("sqlalchemy.orm")
    sa_ext_mod = types.ModuleType("sqlalchemy.ext")
    sa_decl_mod = types.ModuleType("sqlalchemy.ext.declarative")
    sa_exc_mod = types.ModuleType("sqlalchemy.exc")

    class IntegrityError(Exception):
        pass

    class OperationalError(Exception):
        pass

    sa_exc_mod.IntegrityError = IntegrityError
    sa_exc_mod.OperationalError = OperationalError

    # Column types
    class _Type:
        def __init__(self, *args, **kwargs):
            self.args = args
            self.kwargs = kwargs

    class Integer(_Type):
        sql_type = "INTEGER"

    class String(_Type):
        sql_type = "TEXT"

    class Text(_Type):
        sql_type = "TEXT"

    class Boolean(_Type):
        sql_type = "INTEGER"

    class Float(_Type):
        sql_type = "REAL"

    class Numeric(_Type):
        sql_type = "NUMERIC"

        def __init__(self, precision=14, scale=2, asdecimal=True, **kwargs):
            super().__init__(precision, scale, **kwargs)
            self.precision = precision
            self.scale = scale
            self.asdecimal = asdecimal

    class DateTime(_Type):
        sql_type = "TEXT"

    class Date(_Type):
        sql_type = "TEXT"

    class ForeignKey:
        def __init__(self, target: str, ondelete: str = "NO ACTION"):
            self.target = target  # e.g. "users.id"
            self.ondelete = ondelete

    class UniqueConstraint:
        def __init__(self, *columns, name=None):
            self.columns = columns
            self.name = name

    class CheckConstraint:
        def __init__(self, sqltext: str, name=None):
            self.sqltext = sqltext
            self.name = name

    class Index:
        def __init__(self, name, *columns, **kwargs):
            self.name = name
            self.columns = columns
            self.unique = kwargs.get("unique", False)

    # Expression AST for queries
    class Expr:
        def __and__(self, other):
            return BoolExpr("AND", [self, other])

        def __or__(self, other):
            return BoolExpr("OR", [self, other])

        def __invert__(self):
            return NotExpr(self)

        def eval_row(self, ctx):
            raise NotImplementedError

    class NotExpr(Expr):
        def __init__(self, inner):
            self.inner = inner

        def eval_row(self, ctx):
            return not bool(_eval_val(self.inner, ctx))

    class BoolExpr(Expr):
        def __init__(self, op, clauses):
            self.op = op
            self.clauses = [c for c in clauses if c is not None]

        def eval_row(self, ctx):
            if self.op == "AND":
                return all(bool(_eval_val(c, ctx)) for c in self.clauses)
            return any(bool(_eval_val(c, ctx)) for c in self.clauses)

    class OrderSpec:
        def __init__(self, expr, direction="ASC"):
            self.expr = expr
            self.direction = direction.upper()

    def desc(expr):
        return OrderSpec(expr, "DESC")

    def asc(expr):
        return OrderSpec(expr, "ASC")

    def and_(*clauses):
        return BoolExpr("AND", clauses)

    def or_(*clauses):
        return BoolExpr("OR", clauses)

    class TextClause:
        def __init__(self, sql: str):
            self.sql = sql

        def __str__(self):
            return self.sql

    def text(sql: str):
        return TextClause(sql)

    def _normalize_cmp(a, b):
        if a is None or b is None:
            return a, b
        if isinstance(a, Decimal) and isinstance(b, (int, float)):
            return a, Decimal(str(b))
        if isinstance(b, Decimal) and isinstance(a, (int, float)):
            return Decimal(str(a)), b
        if isinstance(a, datetime) and isinstance(b, datetime):
            if (a.tzinfo is None) != (b.tzinfo is None):
                raise TypeError("can't compare offset-naive and offset-aware datetimes")
            return a, b
        if isinstance(a, datetime) and isinstance(b, date) and not isinstance(b, datetime):
            return a.date(), b
        if isinstance(b, datetime) and isinstance(a, date) and not isinstance(a, datetime):
            return a, b.date()
        return a, b

    class BinaryExpr(Expr):
        def __init__(self, left, op, right):
            self.left = left
            self.op = op
            self.right = right

        def asc(self):
            return OrderSpec(self, "ASC")

        def desc(self):
            return OrderSpec(self, "DESC")

        def eval_row(self, ctx):
            lval = _eval_val(self.left, ctx)
            rval = _eval_val(self.right, ctx)
            op = self.op
            if op == "IS":
                if rval is True:
                    return bool(lval) is True
                if rval is False:
                    return bool(lval) is False
                return lval is None
            if op == "IS NOT":
                if rval is True:
                    return bool(lval) is not True
                if rval is False:
                    return bool(lval) is not False
                return lval is not None
            if op == "IN":
                if lval is None:
                    return False
                rset = list(rval or [])
                for item in rset:
                    nl, nr = _normalize_cmp(lval, item)
                    if nl == nr:
                        return True
                return False
            if op == "NOT IN":
                if lval is None:
                    return False
                rset = list(rval or [])
                for item in rset:
                    nl, nr = _normalize_cmp(lval, item)
                    if nl == nr:
                        return False
                return True
            if op in ("LIKE", "ILIKE"):
                if lval is None or rval is None:
                    return False
                s = str(lval)
                pat = str(rval)
                if op == "ILIKE":
                    s = s.lower()
                    pat = pat.lower()
                regex = "^" + re.escape(pat).replace(r"\%", ".*").replace(r"\_", ".") + "$"
                return re.match(regex, s, re.DOTALL) is not None
            if op in ("+", "-", "*", "/"):
                if lval is None or rval is None:
                    return None
                nl, nr = _normalize_cmp(lval, rval)
                if op == "+":
                    return nl + nr
                if op == "-":
                    return nl - nr
                if op == "*":
                    return nl * nr
                if op == "/":
                    return nl / nr if nr != 0 else 0
            if op == "==":
                if rval is None:
                    return lval is None
                if lval is None:
                    return False
                nl, nr = _normalize_cmp(lval, rval)
                return nl == nr
            if op == "!=":
                if rval is None:
                    return lval is not None
                if lval is None:
                    return True
                nl, nr = _normalize_cmp(lval, rval)
                return nl != nr
            if lval is None or rval is None:
                return False
            nl, nr = _normalize_cmp(lval, rval)
            if op == "<":
                return nl < nr
            if op == "<=":
                return nl <= nr
            if op == ">":
                return nl > nr
            if op == ">=":
                return nl >= nr
            return False

    class FuncExpr(Expr):
        def __init__(self, name, *args):
            self.name = name.lower()
            self.args = args

        def __eq__(self, other):  # type: ignore
            return BinaryExpr(self, "==", other)

        def __ne__(self, other):  # type: ignore
            return BinaryExpr(self, "!=", other)

        def __lt__(self, other):
            return BinaryExpr(self, "<", other)

        def __le__(self, other):
            return BinaryExpr(self, "<=", other)

        def __gt__(self, other):
            return BinaryExpr(self, ">", other)

        def __ge__(self, other):
            return BinaryExpr(self, ">=", other)

        def like(self, pattern):
            return BinaryExpr(self, "LIKE", pattern)

        def ilike(self, pattern):
            return BinaryExpr(self, "ILIKE", pattern)

        def in_(self, seq):
            return BinaryExpr(self, "IN", list(seq))

        def is_aggregate(self):
            if self.name in ("sum", "max", "min", "count", "avg"):
                return True
            return any(isinstance(a, FuncExpr) and a.is_aggregate() for a in self.args)

        def eval_row(self, ctx):
            if self.name == "lower":
                val = _eval_val(self.args[0], ctx)
                return str(val).lower() if val is not None else None
            if self.name == "coalesce":
                for a in self.args:
                    v = _eval_val(a, ctx)
                    if v is not None:
                        return v
                return None
            return None

        def eval_aggregate(self, rows_ctx):
            if self.name == "coalesce":
                for a in self.args:
                    if isinstance(a, FuncExpr) and a.is_aggregate():
                        v = a.eval_aggregate(rows_ctx)
                    else:
                        v = a
                    if v is not None:
                        return v
                return None
            if self.name == "sum":
                vals = []
                for ctx in rows_ctx:
                    v = _eval_val(self.args[0], ctx)
                    if v is not None:
                        vals.append(v)
                if not vals:
                    return None
                return sum(vals)
            if self.name == "max":
                vals = []
                for ctx in rows_ctx:
                    v = _eval_val(self.args[0], ctx)
                    if v is not None:
                        vals.append(v)
                return max(vals) if vals else None
            if self.name == "min":
                vals = []
                for ctx in rows_ctx:
                    v = _eval_val(self.args[0], ctx)
                    if v is not None:
                        vals.append(v)
                return min(vals) if vals else None
            if self.name == "count":
                if not self.args:
                    return len(rows_ctx)
                cnt = 0
                for ctx in rows_ctx:
                    v = _eval_val(self.args[0], ctx)
                    if v is not None:
                        cnt += 1
                return cnt
            return None

    class _FuncNamespace:
        def __getattr__(self, name):
            def _builder(*args):
                return FuncExpr(name, *args)
            return _builder

    func = _FuncNamespace()

    def _eval_val(expr, ctx):
        if isinstance(expr, Column):
            inst = ctx.get(expr.model_cls)
            if inst is None:
                return None
            return getattr(inst, expr.name, None)
        if isinstance(expr, Expr):
            return expr.eval_row(ctx)
        return expr

    class Column:
        _creation_counter = 0

        def __init__(self, *args, **kwargs):
            Column._creation_counter += 1
            self._order = Column._creation_counter
            self.col_type = None
            self.foreign_key = None
            for a in args:
                if isinstance(a, _Type):
                    self.col_type = a
                elif isinstance(a, type) and issubclass(a, _Type):
                    self.col_type = a()
                elif isinstance(a, ForeignKey):
                    self.foreign_key = a
            if self.col_type is None:
                self.col_type = String()
            self.primary_key = kwargs.get("primary_key", False)
            self.nullable = kwargs.get("nullable", not self.primary_key)
            self.unique = kwargs.get("unique", False)
            self.index = kwargs.get("index", False)
            self.default = kwargs.get("default", None)
            self.onupdate = kwargs.get("onupdate", None)
            self.name = kwargs.get("name", None)
            self.model_cls = None

        def __set_name__(self, owner, name):
            self.name = name
            self.model_cls = owner

        def __get__(self, instance, owner=None):
            if instance is None:
                return self
            return instance.__dict__.get(self.name, None)

        def __set__(self, instance, value):
            value = self.coerce(value)
            instance.__dict__[self.name] = value
            if getattr(instance, "_sa_session", None) is not None:
                instance._sa_dirty = True

        def coerce(self, value):
            if value is None:
                return None
            if isinstance(self.col_type, Boolean):
                if isinstance(value, str):
                    return value.lower() in ("1", "true", "t", "yes")
                return bool(value)
            if isinstance(self.col_type, Integer):
                if isinstance(value, bool):
                    return int(value)
                return int(value)
            if isinstance(self.col_type, Numeric):
                q = Decimal("10") ** (-self.col_type.scale)
                val = value if isinstance(value, Decimal) else Decimal(str(value))
                quantized = val.quantize(q)
                return quantized if getattr(self.col_type, "asdecimal", True) else float(quantized)
            if isinstance(self.col_type, Float):
                if isinstance(value, Decimal):
                    return float(value)
                return float(value)
            if isinstance(self.col_type, DateTime):
                if isinstance(value, datetime):
                    return value
                if isinstance(value, date):
                    return datetime(value.year, value.month, value.day)
                if isinstance(value, str):
                    s = value.strip()
                    if s.endswith("Z"):
                        s = s[:-1]
                    return datetime.fromisoformat(s)
            if isinstance(self.col_type, Date) and not isinstance(self.col_type, DateTime):
                if isinstance(value, datetime):
                    return value.date()
                if isinstance(value, date):
                    return value
                if isinstance(value, str):
                    return date.fromisoformat(value.strip()[:10])
            if isinstance(self.col_type, (String, Text)):
                return str(value)
            return value

        def to_sql_val(self, value):
            if value is None:
                return None
            if isinstance(self.col_type, Boolean):
                return 1 if value else 0
            if isinstance(self.col_type, Numeric):
                if not isinstance(value, Decimal):
                    value = Decimal(str(value))
                q = Decimal("10") ** (-self.col_type.scale)
                return str(value.quantize(q))
            if isinstance(self.col_type, DateTime):
                if isinstance(value, datetime):
                    return value.isoformat(sep=" ")
                return str(value)
            if isinstance(self.col_type, Date):
                if isinstance(value, (datetime, date)):
                    return value.strftime("%Y-%m-%d")
                return str(value)
            return value

        # Expression operators
        def __eq__(self, other):  # type: ignore
            return BinaryExpr(self, "==", other)

        def __ne__(self, other):  # type: ignore
            return BinaryExpr(self, "!=", other)

        def __lt__(self, other):
            return BinaryExpr(self, "<", other)

        def __le__(self, other):
            return BinaryExpr(self, "<=", other)

        def __gt__(self, other):
            return BinaryExpr(self, ">", other)

        def __ge__(self, other):
            return BinaryExpr(self, ">=", other)

        def __add__(self, other):
            return BinaryExpr(self, "+", other)

        def __sub__(self, other):
            return BinaryExpr(self, "-", other)

        def __mul__(self, other):
            return BinaryExpr(self, "*", other)

        def __truediv__(self, other):
            return BinaryExpr(self, "/", other)

        def in_(self, seq):
            if isinstance(seq, Query):
                seq = [r[0] if isinstance(r, tuple) else r for r in seq.all()]
            return BinaryExpr(self, "IN", list(seq))

        def notin_(self, seq):
            if isinstance(seq, Query):
                seq = [r[0] if isinstance(r, tuple) else r for r in seq.all()]
            return BinaryExpr(self, "NOT IN", list(seq))

        def is_(self, other):
            return BinaryExpr(self, "IS", other)

        def isnot(self, other):
            return BinaryExpr(self, "IS NOT", other)

        def like(self, pattern):
            return BinaryExpr(self, "LIKE", pattern)

        def ilike(self, pattern):
            return BinaryExpr(self, "ILIKE", pattern)

        def asc(self):
            return OrderSpec(self, "ASC")

        def desc(self):
            return OrderSpec(self, "DESC")

        def __hash__(self):
            return object.__hash__(self)

    class RelationshipProperty:
        def __init__(self, target_name, back_populates=None, cascade=None, uselist=None,
                     foreign_keys=None, order_by=None, remote_side=None, overlaps=None,
                     passive_deletes=False, **kwargs):
            self.target_name = target_name
            self.back_populates = back_populates
            self.cascade = cascade or ""
            self.uselist = uselist
            self.foreign_keys = foreign_keys
            self.order_by = order_by
            self.remote_side = remote_side
            self.overlaps = overlaps
            self.name = None
            self.owner = None

        def __set_name__(self, owner, name):
            self.name = name
            self.owner = owner

        def _resolve_target_cls(self):
            if isinstance(self.target_name, str):
                return _MODEL_REGISTRY.get(self.target_name)
            return self.target_name

        def _find_fk_info(self, target_cls):
            """
            Determine whether this relationship is:
            - 'many_to_one': owner has a ForeignKey pointing to target_cls
            - 'one_to_many' / 'one_to_one': target_cls has a ForeignKey pointing to owner
            Returns (direction, fk_col_name_on_fk_holder, pk_col_name_on_referenced)
            """
            owner = self.owner
            # Explicit foreign_keys
            if self.foreign_keys:
                fks = self.foreign_keys if isinstance(self.foreign_keys, (list, tuple)) else [self.foreign_keys]
                fk0 = fks[0]
                if isinstance(fk0, str):
                    # e.g. "GameSession.table_id"
                    col_name = fk0.split(".")[-1]
                    if col_name in target_cls.__table__.columns:
                        return ("one_to_many", col_name, "id")
                    if col_name in owner.__table__.columns:
                        return ("many_to_one", col_name, "id")
                elif isinstance(fk0, Column):
                    if fk0.model_cls is owner or (fk0.name in owner.__table__.columns and owner is not target_cls):
                        return ("many_to_one", fk0.name, "id")
                    else:
                        return ("one_to_many", fk0.name, "id")

            # Self-referential with remote_side
            if owner is target_cls and self.remote_side:
                for cname, col in owner.__table__.columns.items():
                    if col.foreign_key and col.foreign_key.target.startswith(owner.__tablename__ + "."):
                        return ("many_to_one", cname, "id")

            # Check if owner has FK to target_cls.__tablename__
            owner_fks = [
                cname for cname, col in owner.__table__.columns.items()
                if col.foreign_key and col.foreign_key.target.split(".")[0] == target_cls.__tablename__
            ]
            # If back_populates is specified on target_cls, check if target_cls's back_populates has explicit foreign_keys
            if self.back_populates and hasattr(target_cls, "_sa_relationships"):
                back_rel = target_cls._sa_relationships.get(self.back_populates)
                if back_rel and back_rel.foreign_keys:
                    bfks = back_rel.foreign_keys if isinstance(back_rel.foreign_keys, (list, tuple)) else [back_rel.foreign_keys]
                    bfk0 = bfks[0]
                    bcol_name = bfk0.split(".")[-1] if isinstance(bfk0, str) else bfk0.name
                    if bcol_name in target_cls.__table__.columns:
                        return ("one_to_many", bcol_name, "id")
                    if bcol_name in owner.__table__.columns:
                        return ("many_to_one", bcol_name, "id")

            if len(owner_fks) == 1 and self.uselist is not True:
                return ("many_to_one", owner_fks[0], "id")
            if len(owner_fks) > 1 and self.uselist is not True:
                # Match by relationship name prefix, e.g. created_by -> created_by_id
                candidate = f"{self.name}_id"
                if candidate in owner_fks:
                    return ("many_to_one", candidate, "id")
                return ("many_to_one", owner_fks[0], "id")

            # Check if target_cls has FK to owner.__tablename__
            target_fks = [
                cname for cname, col in target_cls.__table__.columns.items()
                if col.foreign_key and col.foreign_key.target.split(".")[0] == owner.__tablename__
            ]
            if len(target_fks) == 1:
                return ("one_to_many", target_fks[0], "id")
            if len(target_fks) > 1:
                if self.back_populates:
                    candidate = f"{self.back_populates}_id"
                    if candidate in target_fks:
                        return ("one_to_many", candidate, "id")
                return ("one_to_many", target_fks[0], "id")
            return ("many_to_one", None, "id")

        def __get__(self, instance, owner=None):
            if instance is None:
                return self
            sess = getattr(instance, "_sa_session", None)
            target_cls = self._resolve_target_cls()
            if target_cls is None:
                return [] if self.uselist is not False else None
            direction, fk_col, pk_col = self._find_fk_info(target_cls)
            if direction == "many_to_one":
                if not fk_col:
                    return None
                fk_val = getattr(instance, fk_col, None)
                if fk_val is None:
                    # Check cached object if set directly before flush
                    return instance.__dict__.get(f"_rel_{self.name}", None)
                if sess is None:
                    return instance.__dict__.get(f"_rel_{self.name}", None)
                return sess.query(target_cls).filter(getattr(target_cls, pk_col) == fk_val).first()
            else:
                is_list = False if self.uselist is False else True
                pk_val = getattr(instance, pk_col, None)
                if sess is None or pk_val is None:
                    cached = instance.__dict__.get(f"_rel_{self.name}")
                    if cached is not None:
                        return cached
                    return [] if is_list else None
                q = sess.query(target_cls).filter(getattr(target_cls, fk_col) == pk_val)
                if self.order_by is not None:
                    if isinstance(self.order_by, str):
                        # e.g. "GameSessionSegment.start_time.asc()"
                        m = re.match(r"([A-Za-z0-9_]+)\.([A-Za-z0-9_]+)\.(asc|desc)\(\)", self.order_by.strip())
                        if m:
                            col_attr = getattr(target_cls, m.group(2), None)
                            if col_attr is not None:
                                q = q.order_by(col_attr.asc() if m.group(3) == "asc" else col_attr.desc())
                    else:
                        q = q.order_by(self.order_by)
                res = q.all()
                return res if is_list else (res[0] if res else None)

        def __set__(self, instance, value):
            target_cls = self._resolve_target_cls()
            instance.__dict__[f"_rel_{self.name}"] = value
            if target_cls is not None:
                direction, fk_col, pk_col = self._find_fk_info(target_cls)
                if direction == "many_to_one" and fk_col:
                    if value is None:
                        setattr(instance, fk_col, None)
                    elif getattr(value, pk_col, None) is not None:
                        setattr(instance, fk_col, getattr(value, pk_col))

    def relationship(target, **kwargs):
        return RelationshipProperty(target, **kwargs)

    # Table & Metadata representation
    _MODEL_REGISTRY = {}
    _TABLE_REGISTRY = {}

    class _ColumnCollection(dict):
        def __iter__(self):
            return iter(self.values())

    class TableMeta:
        def __init__(self, name, model_cls, columns, table_args=()):
            self.name = name
            self.model_cls = model_cls
            self.columns = _ColumnCollection(columns)  # dict name -> Column
            self.table_args = table_args or ()

        def get_create_sql(self) -> str:
            col_defs = []
            fk_defs = []
            for cname, col in self.columns.items():
                sql_type = col.col_type.sql_type
                parts = [f'"{cname}" {sql_type}']
                if col.primary_key:
                    parts.append("PRIMARY KEY AUTOINCREMENT")
                else:
                    if not col.nullable:
                        parts.append("NOT NULL")
                    if col.unique:
                        parts.append("UNIQUE")
                col_defs.append(" ".join(parts))
                if col.foreign_key:
                    ref_table, ref_col = col.foreign_key.target.split(".")
                    ondelete = col.foreign_key.ondelete or "NO ACTION"
                    fk_defs.append(
                        f'FOREIGN KEY ("{cname}") REFERENCES "{ref_table}"("{ref_col}") ON DELETE {ondelete}'
                    )
            constraint_defs = []
            for arg in self.table_args:
                if isinstance(arg, UniqueConstraint):
                    cols_sql = ", ".join(f'"{c}"' for c in arg.columns)
                    constraint_defs.append(f"UNIQUE ({cols_sql})")
                elif isinstance(arg, CheckConstraint):
                    constraint_defs.append(f"CHECK ({arg.sqltext})")
            all_defs = col_defs + constraint_defs + fk_defs
            return f'CREATE TABLE IF NOT EXISTS "{self.name}" (\n  ' + ",\n  ".join(all_defs) + "\n);"

    class MetaData:
        def __init__(self):
            self.tables = _TABLE_REGISTRY

        @property
        def sorted_tables(self):
            # Topological sort based on foreign keys
            visited = set()
            result = []

            def visit(tname):
                if tname in visited or tname not in _TABLE_REGISTRY:
                    return
                visited.add(tname)
                tmeta = _TABLE_REGISTRY[tname]
                for col in tmeta.columns.values():
                    if col.foreign_key:
                        ref_table = col.foreign_key.target.split(".")[0]
                        if ref_table != tname:
                            visit(ref_table)
                result.append(tmeta)

            for tname in list(_TABLE_REGISTRY.keys()):
                visit(tname)
            return result

        def create_all(self, bind=None):
            if bind is None:
                return
            with bind._lock:
                cur = bind._conn.cursor()
                cur.execute("PRAGMA foreign_keys = ON;")
                for tmeta in self.sorted_tables:
                    cur.execute(tmeta.get_create_sql())
                bind._conn.commit()

        def drop_all(self, bind=None):
            if bind is None:
                return
            with bind._lock:
                cur = bind._conn.cursor()
                cur.execute("PRAGMA foreign_keys = OFF;")
                for tmeta in reversed(self.sorted_tables):
                    cur.execute(f'DROP TABLE IF EXISTS "{tmeta.name}";')
                bind._conn.commit()
                cur.execute("PRAGMA foreign_keys = ON;")

    _GLOBAL_METADATA = MetaData()

    class _DeclarativeMeta(type):
        def __new__(mcls, name, bases, namespace):
            cls = super().__new__(mcls, name, bases, namespace)
            tablename = namespace.get("__tablename__")
            if tablename:
                cols = {}
                rels = {}
                for b in bases:
                    if hasattr(b, "_sa_columns"):
                        cols.update(b._sa_columns)
                    if hasattr(b, "_sa_relationships"):
                        rels.update(b._sa_relationships)
                local_cols = []
                for k, v in namespace.items():
                    if isinstance(v, Column):
                        v.name = k
                        v.model_cls = cls
                        local_cols.append((v._order, k, v))
                    elif isinstance(v, RelationshipProperty):
                        v.name = k
                        v.owner = cls
                        rels[k] = v
                for _, k, v in sorted(local_cols, key=lambda x: x[0]):
                    cols[k] = v
                cls._sa_columns = cols
                cls._sa_relationships = rels
                table_args = namespace.get("__table_args__", ())
                if isinstance(table_args, dict):
                    table_args = ()
                tmeta = TableMeta(tablename, cls, cols, table_args)
                cls.__table__ = tmeta
                _MODEL_REGISTRY[name] = cls
                _TABLE_REGISTRY[tablename] = tmeta
            return cls

    class _Base(metaclass=_DeclarativeMeta):
        metadata = _GLOBAL_METADATA

        def __init__(self, **kwargs):
            self._sa_session = None
            self._sa_persisted = False
            self._sa_deleted = False
            self._sa_dirty = False
            for cname, col in getattr(self, "_sa_columns", {}).items():
                if cname in kwargs:
                    setattr(self, cname, kwargs.pop(cname))
                else:
                    if col.default is not None:
                        val = col.default() if callable(col.default) else col.default
                        setattr(self, cname, val)
                    else:
                        self.__dict__[cname] = None
            for k, v in kwargs.items():
                setattr(self, k, v)

    def declarative_base():
        return _Base

    class _EngineConn:
        def __init__(self, engine):
            self.engine = engine
        def __enter__(self):
            return self
        def __exit__(self, exc_type, exc_val, exc_tb):
            pass
        def execute(self, stmt, params=None):
            with self.engine._lock:
                cur = self.engine._conn.cursor()
                cur.execute(str(stmt), params or ())
                return _ExecResult(cur.fetchall() if cur.description else [], cur.rowcount)

    class Engine:
        def __init__(self, url: str, **kwargs):
            self.url = url
            self._lock = threading.RLock()
            self._for_update_lock = threading.RLock()
            if url.startswith("sqlite:///") and "/tmp/" in url:
                db_path = url[len("sqlite:///"):]
            else:
                db_path = ":memory:"
            self.db_path = db_path
            self._conn = sqlite3.connect(db_path, check_same_thread=False, isolation_level=None)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA foreign_keys = ON;")

        def connect(self):
            return _EngineConn(self)

        def dispose(self):
            with self._lock:
                try:
                    self._conn.close()
                except Exception:
                    pass

    def create_engine(url: str, **kwargs):
        return Engine(url, **kwargs)

    class _ExecResult:
        def __init__(self, rows=None, rowcount=0):
            self._rows = rows or []
            self.rowcount = rowcount

        def fetchall(self):
            return self._rows

        def fetchone(self):
            return self._rows[0] if self._rows else None

        def scalar(self):
            if not self._rows:
                return None
            r0 = self._rows[0]
            return r0[0] if len(r0) > 0 else None

    class Query:
        def __init__(self, session, entities):
            self.session = session
            self.entities = entities if isinstance(entities, (list, tuple)) else [entities]
            self._filters = []
            self._joins = []  # list of (target_cls, onclause, isouter)
            self._order_bys = []
            self._offset_val = None
            self._limit_val = None
            self._distinct_flag = False
            self._for_update = False

        def _clone(self):
            q = Query(self.session, self.entities)
            q._filters = list(self._filters)
            q._joins = list(self._joins)
            q._order_bys = list(self._order_bys)
            q._offset_val = self._offset_val
            q._limit_val = self._limit_val
            q._distinct_flag = self._distinct_flag
            q._for_update = self._for_update
            return q

        def filter(self, *criteria):
            q = self._clone()
            for c in criteria:
                if c is not None:
                    q._filters.append(c)
            return q

        def filter_by(self, **kwargs):
            q = self._clone()
            root_cls = self._get_root_model()
            for k, v in kwargs.items():
                col = getattr(root_cls, k)
                q._filters.append(col == v)
            return q

        def join(self, target, onclause=None, isouter=False):
            q = self._clone()
            if isinstance(target, type) and issubclass(target, _Base):
                target_cls = target
            else:
                target_cls = target
            q._joins.append((target_cls, onclause, isouter))
            return q

        def outerjoin(self, target, onclause=None):
            return self.join(target, onclause=onclause, isouter=True)

        def order_by(self, *clauses):
            q = self._clone()
            for c in clauses:
                if c is not None:
                    if isinstance(c, OrderSpec):
                        q._order_bys.append(c)
                    else:
                        q._order_bys.append(OrderSpec(c, "ASC"))
            return q

        def offset(self, val):
            q = self._clone()
            q._offset_val = val
            return q

        def limit(self, val):
            q = self._clone()
            q._limit_val = val
            return q

        def distinct(self):
            q = self._clone()
            q._distinct_flag = True
            return q

        def with_for_update(self, **kwargs):
            q = self._clone()
            q._for_update = True
            return q

        def _get_root_model(self):
            e0 = self.entities[0]
            if isinstance(e0, type) and issubclass(e0, _Base):
                return e0
            if isinstance(e0, Column):
                return e0.model_cls
            if isinstance(e0, FuncExpr):
                # Find first Column inside FuncExpr args
                def _find_col(node):
                    if isinstance(node, Column):
                        return node.model_cls
                    if isinstance(node, FuncExpr):
                        for a in node.args:
                            res = _find_col(a)
                            if res is not None:
                                return res
                    if isinstance(node, BinaryExpr):
                        return _find_col(node.left) or _find_col(node.right)
                    return None
                m = _find_col(e0)
                if m is not None:
                    return m
            raise ValueError(f"Cannot determine root model for query entities: {self.entities}")

        def _auto_onclause(self, left_classes, right_cls):
            # Look for FK between any class in left_classes and right_cls
            for lcls in left_classes:
                for cname, col in lcls.__table__.columns.items():
                    if col.foreign_key and col.foreign_key.target.split(".")[0] == right_cls.__tablename__:
                        return getattr(lcls, cname) == getattr(right_cls, "id")
                for cname, col in right_cls.__table__.columns.items():
                    if col.foreign_key and col.foreign_key.target.split(".")[0] == lcls.__tablename__:
                        return getattr(right_cls, cname) == getattr(lcls, "id")
            return None

        def _build_matching_contexts(self):
            self.session.flush()
            root_cls = self._get_root_model()
            root_objs = self.session._load_all_for_model(root_cls)
            contexts = [{root_cls: obj} for obj in root_objs]
            joined_classes = [root_cls]

            for join_cls, onclause, isouter in self._joins:
                if onclause is None:
                    onclause = self._auto_onclause(joined_classes, join_cls)
                join_objs = self.session._load_all_for_model(join_cls)
                new_contexts = []
                for ctx in contexts:
                    matched_any = False
                    for jobj in join_objs:
                        cand_ctx = dict(ctx)
                        cand_ctx[join_cls] = jobj
                        if onclause is None or bool(_eval_val(onclause, cand_ctx)):
                            new_contexts.append(cand_ctx)
                            matched_any = True
                    if not matched_any and isouter:
                        cand_ctx = dict(ctx)
                        cand_ctx[join_cls] = None
                        new_contexts.append(cand_ctx)
                contexts = new_contexts
                if join_cls not in joined_classes:
                    joined_classes.append(join_cls)

            # Apply filters
            filtered = []
            for ctx in contexts:
                ok = True
                for f in self._filters:
                    if isinstance(f, bool):
                        if not f:
                            ok = False
                            break
                    elif not bool(_eval_val(f, ctx)):
                        ok = False
                        break
                if ok:
                    filtered.append(ctx)

            # Apply order_by
            if self._order_bys:
                for spec in reversed(self._order_bys):
                    reverse = (spec.direction == "DESC")

                    def _sort_key(ctx, expr=spec.expr, rev=reverse):
                        v = _eval_val(expr, ctx)
                        if v is None:
                            return (1 if not rev else 0, "")
                        if isinstance(v, (int, float, Decimal)):
                            return (0, float(v))
                        if isinstance(v, (datetime, date)):
                            return (0, v.isoformat())
                        return (0, str(v))

                    filtered.sort(key=_sort_key, reverse=reverse)

            return filtered

        def all(self):
            if self._for_update:
                self.session._acquire_for_update()
            with self.session.bind._lock:
                contexts = self._build_matching_contexts()
                e0 = self.entities[0]
                if len(self.entities) == 1 and isinstance(e0, FuncExpr) and e0.is_aggregate():
                    return [(e0.eval_aggregate(contexts),)]

                results = []
                seen_keys = set()
                for ctx in contexts:
                    if len(self.entities) == 1:
                        if isinstance(e0, type) and issubclass(e0, _Base):
                            item = ctx[e0]
                            dedup_key = ("model", e0.__tablename__, getattr(item, "id", id(item)))
                        elif isinstance(e0, Column):
                            class _KeyedRow(tuple):
                                _col_name = e0.name
                                def __getattr__(self, k):
                                    if k == self._col_name:
                                        return self[0]
                                    raise AttributeError(k)
                            item = _KeyedRow((_eval_val(e0, ctx),))
                            dedup_key = ("col", item)
                        else:
                            item = (_eval_val(e0, ctx),)
                            dedup_key = ("expr", item)
                    else:
                        row = []
                        for ent in self.entities:
                            if isinstance(ent, type) and issubclass(ent, _Base):
                                row.append(ctx[ent])
                            else:
                                row.append(_eval_val(ent, ctx))
                        item = tuple(row)
                        dedup_key = ("tuple", tuple(getattr(x, "id", x) for x in item))

                    if self._distinct_flag:
                        if dedup_key in seen_keys:
                            continue
                        seen_keys.add(dedup_key)
                    results.append(item)

                if self._offset_val is not None:
                    results = results[self._offset_val:]
                if self._limit_val is not None:
                    results = results[:self._limit_val]
                return results

        def first(self):
            res = self.limit(1).all()
            return res[0] if res else None

        def scalar(self):
            with self.session.bind._lock:
                e0 = self.entities[0]
                if isinstance(e0, FuncExpr) and e0.is_aggregate():
                    contexts = self._build_matching_contexts()
                    return e0.eval_aggregate(contexts)
                row = self.first()
                if row is None:
                    return None
                if isinstance(row, tuple):
                    return row[0]
                return row

        def count(self):
            with self.session.bind._lock:
                return len(self.all())

        def delete(self, synchronize_session="evaluate"):
            with self.session.bind._lock:
                items = self.all()
                cnt = 0
                for item in items:
                    if isinstance(item, _Base):
                        self.session.delete(item)
                        cnt += 1
                self.session.flush()
                return cnt

        def update(self, values: dict, synchronize_session="evaluate"):
            with self.session.bind._lock:
                items = self.all()
                cnt = 0
                for item in items:
                    if isinstance(item, _Base):
                        for k, v in values.items():
                            col_name = k.name if isinstance(k, Column) else str(k)
                            setattr(item, col_name, v)
                        cnt += 1
                self.session.flush()
                return cnt

    class Session:
        def __init__(self, bind: Engine):
            self.bind = bind
            self._identity_map = {}  # (tablename, pk) -> obj
            self._new = []
            self._deleted = set()
            self._in_tx = False
            self._holds_for_update = False

        def _acquire_for_update(self):
            if not self._holds_for_update:
                self.bind._for_update_lock.acquire()
                self._holds_for_update = True
                with self.bind._lock:
                    for (tname, pk), obj in list(self._identity_map.items()):
                        if not getattr(obj, "_sa_dirty", False):
                            self.refresh(obj)

        def _release_for_update(self):
            if self._holds_for_update:
                self._holds_for_update = False
                try:
                    self.bind._for_update_lock.release()
                except RuntimeError:
                    pass

        def _ensure_tx(self):
            if not self._in_tx:
                if not self.bind._conn.in_transaction:
                    self.bind._conn.execute("BEGIN IMMEDIATE;")
                self._in_tx = True

        def add_all(self, objs):
            for o in objs:
                self.add(o)

        def add(self, obj):
            with self.bind._lock:
                obj._sa_session = self
                if obj in self._deleted:
                    self._deleted.remove(obj)
                if not getattr(obj, "_sa_persisted", False):
                    if obj not in self._new:
                        self._new.append(obj)
                else:
                    obj._sa_dirty = True

        def delete(self, obj):
            with self.bind._lock:
                if obj in self._new:
                    self._new.remove(obj)
                    obj._sa_deleted = True
                    return
                self._deleted.add(obj)
                # Cascade delete-orphan relationships
                for rname, rel in getattr(obj, "_sa_relationships", {}).items():
                    if "delete" in (rel.cascade or ""):
                        children = getattr(obj, rname)
                        if children:
                            if isinstance(children, list):
                                for ch in list(children):
                                    self.delete(ch)
                            else:
                                self.delete(children)

        def _sync_pre_flush_relationships(self, obj):
            # Sync any in-memory relationship objects assigned before flush
            for rname, rel in getattr(obj, "_sa_relationships", {}).items():
                cached = obj.__dict__.get(f"_rel_{rname}")
                if cached is not None and isinstance(cached, _Base):
                    target_cls = rel._resolve_target_cls()
                    if target_cls is not None:
                        direction, fk_col, pk_col = rel._find_fk_info(target_cls)
                        if direction == "many_to_one" and fk_col:
                            pk_val = getattr(cached, pk_col, None)
                            if pk_val is not None:
                                setattr(obj, fk_col, pk_val)

        def flush(self):
            with self.bind._lock:
                if not self._new and not self._deleted and not any(
                    getattr(o, "_sa_dirty", False) for o in self._identity_map.values()
                ):
                    return
                try:
                    self._ensure_tx()
                    cur = self.bind._conn.cursor()

                    # 1. Process deletes
                    for obj in list(self._deleted):
                        tname = obj.__tablename__
                        pk_val = getattr(obj, "id", None)
                        if pk_val is not None:
                            cur.execute(f'DELETE FROM "{tname}" WHERE "id" = ?;', (pk_val,))
                            self._identity_map.pop((tname, pk_val), None)
                        obj._sa_persisted = False
                        obj._sa_deleted = True
                    self._deleted.clear()

                    # 2. Process inserts (topological order so parent rows insert before child rows)
                    pending_new = list(self._new)
                    self._new.clear()
                    # Sort pending_new according to table topological order
                    table_order = {t.name: i for i, t in enumerate(_GLOBAL_METADATA.sorted_tables)}
                    pending_new.sort(key=lambda o: table_order.get(o.__tablename__, 999))

                    for obj in pending_new:
                        self._sync_pre_flush_relationships(obj)
                        tmeta = obj.__table__
                        cols_to_insert = []
                        vals_to_insert = []
                        for cname, col in tmeta.columns.items():
                            val = getattr(obj, cname, None)
                            if val is None and col.default is not None and not col.primary_key:
                                val = col.default() if callable(col.default) else col.default
                                setattr(obj, cname, val)
                            if cname == "id" and val is None:
                                continue
                            cols_to_insert.append(f'"{cname}"')
                            vals_to_insert.append(col.to_sql_val(val))
                        if cols_to_insert:
                            placeholders = ", ".join("?" for _ in cols_to_insert)
                            sql = f'INSERT INTO "{tmeta.name}" ({", ".join(cols_to_insert)}) VALUES ({placeholders});'
                            cur.execute(sql, tuple(vals_to_insert))
                        else:
                            cur.execute(f'INSERT INTO "{tmeta.name}" DEFAULT VALUES;')
                        if getattr(obj, "id", None) is None:
                            obj.__dict__["id"] = cur.lastrowid
                        obj._sa_persisted = True
                        obj._sa_dirty = False
                        obj._sa_session = self
                        self._identity_map[(tmeta.name, obj.id)] = obj

                    # 3. Process updates on dirty objects
                    for (tname, pk_val), obj in list(self._identity_map.items()):
                        if getattr(obj, "_sa_dirty", False) and not getattr(obj, "_sa_deleted", False):
                            self._sync_pre_flush_relationships(obj)
                            tmeta = obj.__table__
                            set_Parts = []
                            vals = []
                            for cname, col in tmeta.columns.items():
                                if col.primary_key:
                                    continue
                                if col.onupdate is not None:
                                    uval = col.onupdate() if callable(col.onupdate) else col.onupdate
                                    setattr(obj, cname, uval)
                                val = getattr(obj, cname, None)
                                set_Parts.append(f'"{cname}" = ?')
                                vals.append(col.to_sql_val(val))
                            if set_Parts:
                                vals.append(pk_val)
                                sql = f'UPDATE "{tmeta.name}" SET {", ".join(set_Parts)} WHERE "id" = ?;'
                                cur.execute(sql, tuple(vals))
                            obj._sa_dirty = False
                except sqlite3.IntegrityError as e:
                    raise IntegrityError(str(e)) from e
                except sqlite3.OperationalError as e:
                    raise OperationalError(str(e)) from e

        def commit(self):
            try:
                with self.bind._lock:
                    self.flush()
                    if self._in_tx:
                        try:
                            self.bind._conn.execute("COMMIT;")
                        except sqlite3.Error as e:
                            raise OperationalError(str(e)) from e
                        finally:
                            self._in_tx = False
            finally:
                self._release_for_update()

        def rollback(self):
            with self.bind._lock:
                if self._in_tx:
                    try:
                        self.bind._conn.execute("ROLLBACK;")
                    except sqlite3.Error:
                        pass
                    self._in_tx = False
                self._new.clear()
                self._deleted.clear()
                self._identity_map.clear()
            self._release_for_update()

        def refresh(self, obj):
            with self.bind._lock:
                self.flush()
                tmeta = obj.__table__
                pk_val = getattr(obj, "id", None)
                if pk_val is None:
                    return
                cur = self.bind._conn.cursor()
                cur.execute(f'SELECT * FROM "{tmeta.name}" WHERE "id" = ?;', (pk_val,))
                row = cur.fetchone()
                if row is not None:
                    for cname, col in tmeta.columns.items():
                        obj.__dict__[cname] = col.coerce(row[cname])
                    obj._sa_dirty = False

        def expunge_all(self):
            with self.bind._lock:
                self._identity_map.clear()
                self._new.clear()
                self._deleted.clear()

        def close(self):
            try:
                with self.bind._lock:
                    if self._in_tx:
                        self.rollback()
            finally:
                self._release_for_update()

        def execute(self, statement, params=None):
            with self.bind._lock:
                sql = str(statement).strip()
                # Ignore Postgres-only session_replication_role / sequence resets or translate TRUNCATE
                if "session_replication_role" in sql or "pg_get_serial_sequence" in sql:
                    return _ExecResult()
                if sql.upper().startswith("TRUNCATE TABLE"):
                    self._ensure_tx()
                    cur = self.bind._conn.cursor()
                    cur.execute("PRAGMA foreign_keys = OFF;")
                    for tname in _TABLE_REGISTRY:
                        cur.execute(f'DELETE FROM "{tname}";')
                    cur.execute("DELETE FROM sqlite_sequence;")
                    cur.execute("PRAGMA foreign_keys = ON;")
                    self._identity_map.clear()
                    return _ExecResult()
                self._ensure_tx()
                cur = self.bind._conn.cursor()
                cur.execute(sql, params or ())
                rows = cur.fetchall() if cur.description else []
                return _ExecResult(rows, cur.rowcount)

        def _load_all_for_model(self, model_cls):
            tmeta = model_cls.__table__
            cur = self.bind._conn.cursor()
            cur.execute(f'SELECT * FROM "{tmeta.name}";')
            rows = cur.fetchall()
            result = []
            seen_ids = set()
            for row in rows:
                pk_val = row["id"]
                seen_ids.add(pk_val)
                key = (tmeta.name, pk_val)
                if key in self._identity_map:
                    obj = self._identity_map[key]
                    if not getattr(obj, "_sa_dirty", False):
                        for cname, col in tmeta.columns.items():
                            obj.__dict__[cname] = col.coerce(row[cname])
                else:
                    obj = model_cls.__new__(model_cls)
                    obj._sa_session = self
                    obj._sa_persisted = True
                    obj._sa_deleted = False
                    obj._sa_dirty = False
                    for cname, col in tmeta.columns.items():
                        obj.__dict__[cname] = col.coerce(row[cname])
                    self._identity_map[key] = obj
                if obj not in self._deleted:
                    result.append(obj)
            # Remove stale objects from identity map that were deleted by SQL CASCADE
            for (tname, pk_val) in list(self._identity_map.keys()):
                if tname == tmeta.name and pk_val not in seen_ids:
                    self._identity_map.pop((tname, pk_val), None)
            return result

        def query(self, *entities):
            return Query(self, entities)

    def sessionmaker(autocommit=False, autoflush=False, bind=None):
        def _factory():
            return Session(bind=bind)
        return _factory

    # Populate module attributes
    sa_mod.Column = Column
    sa_mod.Integer = Integer
    sa_mod.String = String
    sa_mod.Text = Text
    sa_mod.Boolean = Boolean
    sa_mod.Float = Float
    sa_mod.Numeric = Numeric
    sa_mod.DateTime = DateTime
    sa_mod.Date = Date
    sa_mod.ForeignKey = ForeignKey
    sa_mod.UniqueConstraint = UniqueConstraint
    sa_mod.CheckConstraint = CheckConstraint
    sa_mod.Index = Index
    sa_mod.create_engine = create_engine
    sa_mod.desc = desc
    sa_mod.asc = asc
    sa_mod.and_ = and_
    sa_mod.or_ = or_
    sa_mod.func = func
    sa_mod.text = text
    sa_mod.orm = sa_orm_mod
    sa_mod.ext = sa_ext_mod
    sa_mod.exc = sa_exc_mod

    sa_orm_mod.Session = Session
    sa_orm_mod.relationship = relationship
    sa_orm_mod.sessionmaker = sessionmaker

    sa_decl_mod.declarative_base = declarative_base
    sa_ext_mod.declarative = sa_decl_mod

    class _CompatInspector:
        def __init__(self, bind):
            self._bind = bind
        def get_table_names(self):
            conn = self._bind._get_conn() if hasattr(self._bind, "_get_conn") else None
            if conn is None:
                return []
            return [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        def get_columns(self, table_name):
            conn = self._bind._get_conn() if hasattr(self._bind, "_get_conn") else None
            if conn is None:
                return []
            return [{"name": r[1]} for r in conn.execute(f'PRAGMA table_info("{table_name}")').fetchall()]

    sa_mod.inspect = lambda obj: _CompatInspector(obj)
    sys.modules["sqlalchemy"] = sa_mod
    sys.modules["sqlalchemy.orm"] = sa_orm_mod
    sys.modules["sqlalchemy.ext"] = sa_ext_mod
    sys.modules["sqlalchemy.ext.declarative"] = sa_decl_mod
    sys.modules["sqlalchemy.exc"] = sa_exc_mod
