"""Web Push (docs/OFFLINE_SYNC.md §9, DEC-039) on the standard library of the project.

- Payload encryption: RFC 8291 (``aes128gcm`` content coding, RFC 8188), one record.
- Server identification: VAPID (RFC 8292), an ES256 JWT signed with the server key.
- Only the push services of the major browsers are contacted (no request to an arbitrary URL
  supplied by a client: SSRF).

No third-party Web Push library: ``cryptography`` and ``httpx`` are already dependencies.
Keys: ``python -m app.integrations.webpush`` prints a fresh pair for the local ``.env``.
"""

import base64
import json
import os
import struct
import time
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx
from cryptography.hazmat.primitives import hashes, hmac, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

RECORD_SIZE = 4096
TTL_SECONDS = 12 * 3600
MAX_PAYLOAD = 3000  # well under the 4 KB record, encryption overhead included

# Push services of Chrome/Edge/Android (FCM), Firefox (Mozilla autopush), Edge legacy (WNS)
# and Safari (Apple). An endpoint elsewhere is refused at subscription time.
ALLOWED_HOSTS = (
    "fcm.googleapis.com",
    "android.googleapis.com",
    "updates.push.services.mozilla.com",
    "push.services.mozilla.com",
    "web.push.apple.com",
)
ALLOWED_SUFFIXES = (".notify.windows.com", ".push.apple.com", ".push.services.mozilla.com")


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def b64url_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def endpoint_allowed(endpoint: str) -> bool:
    try:
        parts = urlsplit(endpoint)
        host = (parts.hostname or "").lower()
        port = parts.port
    except ValueError:  # malformed port or IPv6 literal: refused, never a 500
        return False
    if parts.scheme != "https" or port not in (None, 443) or parts.username:
        return False
    return host in ALLOWED_HOSTS or any(host.endswith(s) for s in ALLOWED_SUFFIXES)


def _hkdf(salt: bytes, ikm: bytes, info: bytes, length: int) -> bytes:
    """HKDF-SHA256 (RFC 5869) for one output block (length <= 32)."""
    extract = hmac.HMAC(salt, hashes.SHA256())
    extract.update(ikm)
    prk = extract.finalize()
    expand = hmac.HMAC(prk, hashes.SHA256())
    expand.update(info + b"\x01")
    return expand.finalize()[:length]


def _public_bytes(key: ec.EllipticCurvePublicKey) -> bytes:
    return key.public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )


def encrypt(
    payload: bytes,
    p256dh: str,
    auth: str,
    *,
    salt: bytes | None = None,
    server_key: ec.EllipticCurvePrivateKey | None = None,
) -> bytes:
    """RFC 8291 message body for the subscription keys ``p256dh`` / ``auth`` (base64url)."""
    if len(payload) > MAX_PAYLOAD:
        raise ValueError("payload too large")
    ua_public = b64url_decode(p256dh)
    auth_secret = b64url_decode(auth)
    if len(ua_public) != 65 or len(auth_secret) != 16:
        raise ValueError("invalid subscription keys")
    ua_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_public)
    as_private = server_key or ec.generate_private_key(ec.SECP256R1())
    as_public = _public_bytes(as_private.public_key())
    shared = as_private.exchange(ec.ECDH(), ua_key)
    ikm = _hkdf(auth_secret, shared, b"WebPush: info\x00" + ua_public + as_public, 32)
    salt = salt or os.urandom(16)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    ciphertext = AESGCM(cek).encrypt(nonce, payload + b"\x02", None)
    header = salt + struct.pack("!IB", RECORD_SIZE, len(as_public)) + as_public
    return header + ciphertext


@dataclass(frozen=True)
class VapidKeys:
    private_key: ec.EllipticCurvePrivateKey
    public_key: str  # base64url uncompressed point, given to the browser
    subject: str

    @classmethod
    def from_settings(cls, private: str, subject: str) -> "VapidKeys | None":
        if not private:
            return None
        value = int.from_bytes(b64url_decode(private), "big")
        key = ec.derive_private_key(value, ec.SECP256R1())
        return cls(key, b64url(_public_bytes(key.public_key())), subject)

    def authorization(self, endpoint: str, now: float | None = None) -> str:
        parts = urlsplit(endpoint)
        claims = {
            "aud": f"{parts.scheme}://{parts.netloc}",
            "exp": int((now or time.time()) + TTL_SECONDS),
            "sub": self.subject,
        }
        header = b64url(json.dumps({"typ": "JWT", "alg": "ES256"}).encode())
        body = b64url(json.dumps(claims, separators=(",", ":")).encode())
        signing_input = f"{header}.{body}".encode()
        r, s = decode_dss_signature(self.private_key.sign(signing_input, ec.ECDSA(hashes.SHA256())))
        signature = r.to_bytes(32, "big") + s.to_bytes(32, "big")
        return f"vapid t={header}.{body}.{b64url(signature)}, k={self.public_key}"


@dataclass(frozen=True)
class PushResult:
    status: int
    gone: bool  # the subscription no longer exists: delete it


async def send(
    client: httpx.AsyncClient,
    keys: VapidKeys,
    endpoint: str,
    p256dh: str,
    auth: str,
    data: dict[str, str],
) -> PushResult:
    if not endpoint_allowed(endpoint):
        return PushResult(status=0, gone=True)
    body = encrypt(json.dumps(data, ensure_ascii=False).encode(), p256dh, auth)
    response = await client.post(
        endpoint,
        content=body,
        headers={
            "Authorization": keys.authorization(endpoint),
            "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream",
            "TTL": str(TTL_SECONDS),
            "Urgency": "normal",
        },
        timeout=10,
    )
    return PushResult(status=response.status_code, gone=response.status_code in (404, 410))


def generate() -> tuple[str, str]:
    """A new VAPID pair: (private, public), base64url."""
    key = ec.generate_private_key(ec.SECP256R1())
    private = key.private_numbers().private_value.to_bytes(32, "big")
    return b64url(private), b64url(_public_bytes(key.public_key()))


if __name__ == "__main__":
    private, public = generate()
    print(f"VAPID_PRIVATE_KEY={private}")
    print(f"VAPID_PUBLIC_KEY={public}")
