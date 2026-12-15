import hashlib
import hmac
import secrets
import threading
import time
from collections import deque
from flask import abort, current_app, request, session

# =====================================================================
# 1. Rate Limiting login
# =====================================================================

class LoginRateLimiter:
    """Rate limiter a finestra scorrevole in memoria per /auth/login."""

    # un contatore in memoria finestra temporale,max 5 tentativi falliti ogni 60 secondi per chiave
    def __init__(self, max_attempts: int = 5, window_seconds: int = 60):
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self._lock = threading.Lock() # contatore
        self._attempts: dict[str, deque[float]] = {}

    # i tentativi di lorg più vecchi di 60 secondi vengono eliminati da prune_old
    def _prune_old(self, timestamps: deque[float], now: float) -> None:
        cutoff = now - self.window_seconds
        while timestamps and timestamps[0] <= cutoff:
            timestamps.popleft()

    # registra il timestamp di ogni fallimento e restituisce il conteggio
    def is_limited(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            timestamps = self._attempts.get(key)
            if not timestamps:
                return False
            self._prune_old(timestamps, now)
            if not timestamps:
                self._attempts.pop(key, None)
                # sempre che i tentativi siano avvenuti negli ultimi 60 secondi
                return False
            return len(timestamps) >= self.max_attempts
        
    # Al 5° tentativo fallito: record_failure(key) porta il conteggio a 5
    def record_failure(self, key: str) -> int:
        now = time.monotonic()
        with self._lock:
            timestamps = self._attempts.setdefault(key, deque())
            self._prune_old(timestamps, now)
            timestamps.append(now)
            return len(timestamps)

    def reset(self, key: str) -> None:
        with self._lock:
            self._attempts.pop(key, None)

# crea l'istanza condivisa
login_rate_limiter = LoginRateLimiter(max_attempts=5, window_seconds=60)


def get_client_ip() -> str:
    forwarded = (request.headers.get("X-Forwarded-For") or "").split(",")[0].strip()
    return forwarded or (request.remote_addr or "unknown")

# aggiunto helper per mascherare l'IP
def mask_ip(ip: str) -> str:
    """Maschera l'ultimo ottetto IPv4 per i log (ex.127.0.0.1 -> 127.0.0.x)."""
    if not ip or ip == "unknown":
        return "unknown"
    if "." in ip and ":" not in ip:
        parts = ip.split(".")
        if len(parts) == 4:
            parts[-1] = "x"
            return ".".join(parts)
    return ip

def build_login_rate_key(identifier: str) -> str:
    ip = get_client_ip()
    norm_id = (identifier or "").strip().lower()
    digest = hashlib.sha256(norm_id.encode("utf-8")).hexdigest()[:12] if norm_id else "empty"
    return f"{ip}:{digest}"

# =====================================================================
# 2. Protezione CSRF
# =====================================================================
# generazione di un token
def generate_csrf_token() -> str:
    token = session.get("_csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        # salvato in
        session["_csrf_token"] = token
    return token


def validate_csrf_token() -> None:
    if request.method not in ("POST", "PUT", "PATCH", "DELETE"):
        return
    session_token = session.get("_csrf_token") or ""
    submitted_token = (
        request.form.get("csrf_token")
        or request.headers.get("X-CSRF-Token")
        or ""
    )
    
    # aggiunto mask_ip
    masked_ip = mask_ip(get_client_ip())
    #Logging / monitoraggio dei tentativi falliti: registrazione
    if not session_token or not submitted_token:
        # finito con IP mascherato per privacy 
        current_app.logger.warning("CSRF token mancante su %s da IP %s", request.path, masked_ip
        )
        abort(400, description="Token CSRF mancante o non valido.")
    # verifica token sulle richeste POST (login, registrazione, logout)
    if not hmac.compare_digest(session_token, submitted_token):
        # finito con ip mascherato
        current_app.logger.warning("CSRF token non valido su %s da IP %s", request.path, masked_ip
        )
        abort(400, description="Token CSRF mancante o non valido.")