"""Local account authentication and durable, expiring sessions."""
import hashlib
import hmac
import secrets
import time

SESSION_SECONDS = 8 * 60 * 60
SCRYPT_N = 2 ** 15

def password_hash(password: str) -> str:
    if not 12 <= len(password) <= 256:
        raise ValueError("Choose a password with 12 to 256 characters")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=8, p=1, maxmem=64*1024*1024)
    return salt.hex() + ":" + digest.hex()

def matches(password: str, stored: str) -> bool:
    if len(password) > 256:
        return False
    salt, expected = stored.split(":", 1)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=SCRYPT_N, r=8, p=1, maxmem=64*1024*1024)
    return hmac.compare_digest(digest.hex(), expected)

def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()

def issue(db, user_id, lifetime=SESSION_SECONDS):
    token = secrets.token_urlsafe(32)
    with db.connect() as conn:
        conn.execute("INSERT INTO sessions VALUES (?,?,?)", (token_hash(token), user_id, time.time()+lifetime))
    return token

def lookup(db, token):
    if not token or len(token) != 43:
        return None
    with db.connect() as conn:
        row = conn.execute("""SELECT users.id,username FROM sessions JOIN users ON user_id=users.id
                           WHERE token_hash=? AND expires>?""", (token_hash(token), time.time())).fetchone()
        return dict(row) if row else None

def revoke(db, token):
    if token:
        with db.connect() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash=?", (token_hash(token),))
