"""Web Push encryption (RFC 8291) and VAPID (RFC 8292): the browser side is played here by an
independent decryption, so the message really is readable by the subscription's owner only."""

import base64
import json
import struct

import pytest
from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, hmac
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.integrations import webpush


def _hkdf(salt: bytes, ikm: bytes, info: bytes, length: int) -> bytes:
    h = hmac.HMAC(salt, hashes.SHA256())
    h.update(ikm)
    prk = h.finalize()
    e = hmac.HMAC(prk, hashes.SHA256())
    e.update(info + b"\x01")
    return e.finalize()[:length]


def _browser() -> tuple[ec.EllipticCurvePrivateKey, str, bytes, str]:
    key = ec.generate_private_key(ec.SECP256R1())
    public = webpush._public_bytes(key.public_key())
    auth = b"0123456789abcdef"
    return key, webpush.b64url(public), auth, webpush.b64url(auth)


def _decrypt(body: bytes, ua_key: ec.EllipticCurvePrivateKey, auth: bytes) -> bytes:
    salt, (rs, idlen) = body[:16], struct.unpack("!IB", body[16:21])
    as_public = body[21 : 21 + idlen]
    assert rs == 4096 and idlen == 65
    ua_public = webpush._public_bytes(ua_key.public_key())
    as_key = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_public)
    shared = ua_key.exchange(ec.ECDH(), as_key)
    ikm = _hkdf(auth, shared, b"WebPush: info\x00" + ua_public + as_public, 32)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    plain = AESGCM(cek).decrypt(nonce, body[21 + idlen :], None)
    assert plain.endswith(b"\x02")  # last record delimiter
    return plain[:-1]


def test_only_the_subscriber_can_read_the_message() -> None:
    key, p256dh, auth, auth64 = _browser()
    message = json.dumps({"title": "Tes révisions du jour", "url": "/app/review"}).encode()
    body = webpush.encrypt(message, p256dh, auth64)
    assert _decrypt(body, key, auth) == message
    # Fresh salt and server key each time: two sends never look alike.
    assert webpush.encrypt(message, p256dh, auth64)[:16] != body[:16]
    other, *_ = _browser()
    with pytest.raises(InvalidTag):  # another browser's key cannot open it
        _decrypt(body, other, auth)


def test_bad_keys_and_oversized_payloads_are_refused() -> None:
    _, p256dh, _, auth64 = _browser()
    with pytest.raises(ValueError, match="too large"):
        webpush.encrypt(b"x" * 4000, p256dh, auth64)
    with pytest.raises(ValueError, match="invalid"):
        webpush.encrypt(b"x", p256dh[:20], auth64)


def test_vapid_header_is_a_valid_es256_token_for_the_push_service() -> None:
    private, public = webpush.generate()
    keys = webpush.VapidKeys.from_settings(private, "mailto:admin@lingua.local")
    assert keys is not None and keys.public_key == public
    header = keys.authorization("https://fcm.googleapis.com/fcm/send/abc", now=1_000_000)
    token, k = header.removeprefix("vapid t=").split(", k=")
    assert k == public
    head, claims, signature = token.split(".")
    payload = json.loads(webpush.b64url_decode(claims))
    assert payload == {
        "aud": "https://fcm.googleapis.com",
        "exp": 1_000_000 + webpush.TTL_SECONDS,
        "sub": "mailto:admin@lingua.local",
    }
    raw = webpush.b64url_decode(signature)
    der = encode_dss_signature(int.from_bytes(raw[:32], "big"), int.from_bytes(raw[32:], "big"))
    verifier = ec.EllipticCurvePublicKey.from_encoded_point(
        ec.SECP256R1(), webpush.b64url_decode(public)
    )
    verifier.verify(der, f"{head}.{claims}".encode(), ec.ECDSA(hashes.SHA256()))
    with pytest.raises(InvalidSignature):
        verifier.verify(der, f"{head}.x{claims}".encode(), ec.ECDSA(hashes.SHA256()))
    assert webpush.VapidKeys.from_settings("", "mailto:x") is None


@pytest.mark.parametrize(
    ("endpoint", "allowed"),
    [
        ("https://fcm.googleapis.com/fcm/send/abc", True),
        ("https://updates.push.services.mozilla.com/wpush/v2/abc", True),
        ("https://web.push.apple.com/QGv", True),
        ("https://db5p.notify.windows.com/w/?token=x", True),
        ("http://fcm.googleapis.com/fcm/send/abc", False),
        ("https://fcm.googleapis.com:8443/x", False),
        ("https://user@fcm.googleapis.com/x", False),
        ("https://fcm.googleapis.com.evil.example/x", False),
        ("https://169.254.169.254/latest/meta-data", False),
        ("https://localhost/x", False),
        ("https://fcm.googleapis.com:abc/x", False),
        ("https://[fcm.googleapis.com/x", False),
    ],
)
def test_only_browser_push_services_are_contacted(endpoint: str, allowed: bool) -> None:
    assert webpush.endpoint_allowed(endpoint) is allowed


def test_b64url_round_trip() -> None:
    raw = bytes(range(40))
    assert webpush.b64url_decode(webpush.b64url(raw)) == raw
    assert "=" not in webpush.b64url(raw)
    assert base64.urlsafe_b64decode(webpush.b64url(raw) + "==") == raw
