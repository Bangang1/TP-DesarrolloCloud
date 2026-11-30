"""Verificación de los JWT de Supabase (ES256 con JWKS y legacy HS256)."""

import time

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from jose import jwk, jwt

from app.core import auth
from app.core.config import settings

SECRET_HS256 = "secreto-legacy-de-prueba-con-largo-suficiente"
KID = "clave-de-prueba"


def _pem_privada(clave) -> bytes:
    return clave.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )


def _jwk_publica(clave, kid: str) -> dict:
    pem = clave.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    datos = jwk.construct(pem, "ES256").to_dict()
    datos["kid"] = kid
    return datos


CLAVE_EC = ec.generate_private_key(ec.SECP256R1())
OTRA_CLAVE_EC = ec.generate_private_key(ec.SECP256R1())


def _claims(**cambios) -> dict:
    claims = {"sub": "user-123", "aud": "authenticated", "exp": int(time.time()) + 3600}
    claims.update(cambios)
    return claims


def token_hs256(secret: str = SECRET_HS256, **cambios) -> str:
    return jwt.encode(_claims(**cambios), secret, algorithm="HS256")


def token_es256(clave=CLAVE_EC, kid: str = KID, **cambios) -> str:
    return jwt.encode(_claims(**cambios), _pem_privada(clave), algorithm="ES256", headers={"kid": kid})


@pytest.fixture(autouse=True)
def supabase_configurado(monkeypatch):
    monkeypatch.setattr(settings, "supabase_url", "https://proyecto.supabase.co")
    monkeypatch.setattr(settings, "supabase_jwt_secret", SECRET_HS256)

    async def jwks_falso(forzar: bool = False):
        return [_jwk_publica(CLAVE_EC, KID)]

    monkeypatch.setattr(auth, "_obtener_jwks", jwks_falso)


async def verificar(token: str) -> dict:
    return await auth.verify_supabase_token(HTTPAuthorizationCredentials(scheme="Bearer", credentials=token))


async def assert_401(token: str):
    with pytest.raises(HTTPException) as exc:
        await verificar(token)
    assert exc.value.status_code == 401


async def test_es256_valido():
    assert (await verificar(token_es256()))["sub"] == "user-123"


async def test_hs256_valido():
    assert (await verificar(token_hs256()))["sub"] == "user-123"


async def test_rechaza_token_vencido():
    await assert_401(token_es256(exp=int(time.time()) - 10))


async def test_rechaza_firma_de_otra_clave():
    await assert_401(token_es256(clave=OTRA_CLAVE_EC))


async def test_rechaza_kid_desconocido():
    await assert_401(token_es256(kid="otro-kid"))


async def test_rechaza_hs256_con_otro_secret():
    await assert_401(token_hs256(secret="otro-secret-cualquiera-con-largo-suficiente"))


async def test_rechaza_audiencia_incorrecta():
    await assert_401(token_es256(aud="anon"))


async def test_rechaza_token_malformado():
    await assert_401("esto.no.es-un-jwt")


async def test_rechaza_hs256_si_no_hay_secret_configurado(monkeypatch):
    monkeypatch.setattr(settings, "supabase_jwt_secret", "")
    await assert_401(token_hs256())


async def test_rechaza_alg_none():
    sin_firma = jwt.encode(_claims(), "", algorithm="HS256").rsplit(".", 1)[0] + "."
    await assert_401(sin_firma)


# ─── Descarga de las claves públicas (JWKS) ──────────────────────────────────

_obtener_jwks_real = auth._obtener_jwks


@pytest.fixture
def supabase_responde(monkeypatch):
    """Simula el endpoint JWKS de Supabase. `estado["ok"] = False` lo hace fallar con 521."""
    estado = {"ok": True, "pedidos": 0}
    clase_original = httpx.AsyncClient

    def handler(request):
        estado["pedidos"] += 1
        if not estado["ok"]:
            return httpx.Response(521, text="Web server is down")
        return httpx.Response(200, json={"keys": [_jwk_publica(CLAVE_EC, KID)]})

    monkeypatch.setattr(auth.httpx, "AsyncClient", lambda **kw: clase_original(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setattr(auth, "_jwks_cache", {"keys": [], "fetched_at": 0.0})
    return estado


async def test_si_supabase_se_cae_usa_las_claves_ya_descargadas(supabase_responde):
    assert (await _obtener_jwks_real())[0]["kid"] == KID

    # Vence el cache y Supabase está caído: siguen valiendo las claves que ya teníamos
    auth._jwks_cache["fetched_at"] = 0.0
    supabase_responde["ok"] = False
    assert (await _obtener_jwks_real())[0]["kid"] == KID
    assert supabase_responde["pedidos"] == 2


async def test_si_supabase_esta_caido_y_no_hay_claves_falla(supabase_responde):
    supabase_responde["ok"] = False
    with pytest.raises(httpx.HTTPError):
        await _obtener_jwks_real()


# ─── Acceso restringido (USUARIOS_PERMITIDOS) ────────────────────────────────

async def test_sin_lista_de_permitidos_entra_cualquier_usuario(monkeypatch):
    monkeypatch.setattr(settings, "usuarios_permitidos", "")
    payload = await verificar(token_es256(email="cualquiera@ejemplo.com"))
    assert payload["sub"] == "user-123"


async def test_usuario_en_la_lista_entra_sin_importar_mayusculas(monkeypatch):
    monkeypatch.setattr(settings, "usuarios_permitidos", "admin@ejemplo.com, Otro@Ejemplo.com")
    payload = await verificar(token_es256(email="OTRO@ejemplo.com"))
    assert payload["email"] == "OTRO@ejemplo.com"


async def test_usuario_fuera_de_la_lista_recibe_403(monkeypatch):
    monkeypatch.setattr(settings, "usuarios_permitidos", "admin@ejemplo.com")
    with pytest.raises(HTTPException) as e:
        await verificar(token_es256(email="intruso@ejemplo.com"))
    assert e.value.status_code == 403


async def test_token_sin_email_con_lista_recibe_403(monkeypatch):
    monkeypatch.setattr(settings, "usuarios_permitidos", "admin@ejemplo.com")
    with pytest.raises(HTTPException) as e:
        await verificar(token_es256())
    assert e.value.status_code == 403
