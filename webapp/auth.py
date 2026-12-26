"""
MarketPulse — Authentication Blueprint

SQLite user store · werkzeug password hashing · PyJWT tokens
"""

import os
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from functools import wraps
from pathlib import Path

import jwt
from flask import Blueprint, g, jsonify, request
from werkzeug.security import check_password_hash, generate_password_hash

auth_bp = Blueprint("auth", __name__, url_prefix="/api/auth")

# ------------------------------------------------------------------
# Config
# ------------------------------------------------------------------
ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "users.db"
_SECRET_FILE = ROOT / ".jwt_secret"

if os.environ.get("JWT_SECRET"):
    JWT_SECRET = os.environ["JWT_SECRET"]
elif _SECRET_FILE.exists():
    JWT_SECRET = _SECRET_FILE.read_text().strip()
else:
    JWT_SECRET = secrets.token_hex(32)
    _SECRET_FILE.write_text(JWT_SECRET)

JWT_ALGORITHM = "HS256"
TOKEN_EXPIRY_DAYS = 7

# ------------------------------------------------------------------
# DB helpers
# ------------------------------------------------------------------
def _get_db():
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _init_db():
    with _get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                email         TEXT    UNIQUE NOT NULL COLLATE NOCASE,
                name          TEXT    NOT NULL,
                password_hash TEXT    NOT NULL,
                created_at    TEXT    NOT NULL,
                last_login    TEXT
            )
            """
        )
        conn.commit()


_init_db()


# ------------------------------------------------------------------
# Token helpers  (also imported by api.py before_request)
# ------------------------------------------------------------------
def create_token(user_id: int, email: str) -> str:
    payload = {
        "sub": str(user_id),
        "email": email,
        "exp": datetime.now(timezone.utc) + timedelta(days=TOKEN_EXPIRY_DAYS),
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    # Normalise sub back to int for consistency
    payload["sub"] = int(payload["sub"])
    return payload


def token_required(f):
    """Decorator: validates Bearer token and sets g.user_id / g.user_email."""
    @wraps(f)
    def decorated(*args, **kwargs):
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            return jsonify({"error": "Token requerido"}), 401
        token = auth_header[7:]
        try:
            payload = decode_token(token)
        except jwt.ExpiredSignatureError:
            return jsonify({"error": "Sesión expirada"}), 401
        except jwt.InvalidTokenError:
            return jsonify({"error": "Token inválido"}), 401
        g.user_id = payload["sub"]
        g.user_email = payload["email"]
        return f(*args, **kwargs)
    return decorated


# ------------------------------------------------------------------
# Routes
# ------------------------------------------------------------------
@auth_bp.route("/register", methods=["POST"])
def register():
    body = request.get_json(silent=True) or {}
    email = str(body.get("email", "")).strip().lower()
    name = str(body.get("name", "")).strip()
    password = str(body.get("password", ""))

    if not email or "@" not in email or "." not in email.split("@")[-1]:
        return jsonify({"error": "Email inválido"}), 400
    if len(name) < 2:
        return jsonify({"error": "Nombre demasiado corto (mínimo 2 caracteres)"}), 400
    if len(password) < 8:
        return jsonify({"error": "La contraseña debe tener al menos 8 caracteres"}), 400

    pw_hash = generate_password_hash(password, method="pbkdf2:sha256")
    now = datetime.now(timezone.utc).isoformat()
    try:
        with _get_db() as conn:
            conn.execute(
                "INSERT INTO users (email, name, password_hash, created_at) VALUES (?,?,?,?)",
                (email, name, pw_hash, now),
            )
            conn.commit()
            user = conn.execute(
                "SELECT id, email, name, created_at FROM users WHERE email = ?",
                (email,),
            ).fetchone()
    except sqlite3.IntegrityError:
        return jsonify({"error": "Este email ya está registrado"}), 409

    token = create_token(user["id"], user["email"])
    return jsonify({"token": token, "user": dict(user)}), 201


@auth_bp.route("/login", methods=["POST"])
def login():
    body = request.get_json(silent=True) or {}
    email = str(body.get("email", "")).strip().lower()
    password = str(body.get("password", ""))

    if not email or not password:
        return jsonify({"error": "Email y contraseña son requeridos"}), 400

    with _get_db() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE email = ?", (email,)
        ).fetchone()

    if not user or not check_password_hash(user["password_hash"], password):
        return jsonify({"error": "Credenciales incorrectas"}), 401

    with _get_db() as conn:
        conn.execute(
            "UPDATE users SET last_login = ? WHERE id = ?",
            (datetime.now(timezone.utc).isoformat(), user["id"]),
        )
        conn.commit()

    token = create_token(user["id"], user["email"])
    return jsonify({
        "token": token,
        "user": {
            "id": user["id"],
            "email": user["email"],
            "name": user["name"],
            "created_at": user["created_at"],
        },
    })


@auth_bp.route("/me", methods=["GET"])
@token_required
def me():
    with _get_db() as conn:
        user = conn.execute(
            "SELECT id, email, name, created_at, last_login FROM users WHERE id = ?",
            (g.user_id,),
        ).fetchone()
    if not user:
        return jsonify({"error": "Usuario no encontrado"}), 404
    return jsonify(dict(user))


@auth_bp.route("/update", methods=["PUT"])
@token_required
def update():
    body = request.get_json(silent=True) or {}
    name = str(body.get("name", "")).strip()
    current_password = str(body.get("current_password", ""))
    new_password = str(body.get("new_password", ""))

    with _get_db() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE id = ?", (g.user_id,)
        ).fetchone()
        if not user:
            return jsonify({"error": "Usuario no encontrado"}), 404

        updates = {}
        if name and len(name) >= 2:
            updates["name"] = name
        if new_password:
            if len(new_password) < 8:
                return jsonify({"error": "La nueva contraseña debe tener al menos 8 caracteres"}), 400
            if not current_password or not check_password_hash(user["password_hash"], current_password):
                return jsonify({"error": "Contraseña actual incorrecta"}), 401
            updates["password_hash"] = generate_password_hash(new_password)

        if updates:
            set_clause = ", ".join(f"{k} = ?" for k in updates)
            values = list(updates.values()) + [g.user_id]
            conn.execute(f"UPDATE users SET {set_clause} WHERE id = ?", values)  # noqa: S608
            conn.commit()

        updated = conn.execute(
            "SELECT id, email, name, created_at, last_login FROM users WHERE id = ?",
            (g.user_id,),
        ).fetchone()

    return jsonify(dict(updated))
