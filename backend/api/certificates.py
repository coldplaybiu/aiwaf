# 文件路径: backend/api/certificates.py
import json
from datetime import datetime

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.permission import require_roles
from models.certificate import Certificate
from models.site import Site
from models.user import User

router = APIRouter(prefix="/api/certificates", tags=["certificates"])


class CertificateUploadRequest(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    cert_pem: str
    key_pem: str


def success_response(data: dict | list | None = None, message: str = "success", code: int = 0) -> dict:
    return {
        "code": code,
        "message": message,
        "data": data if data is not None else {},
        "timestamp": datetime.now().isoformat(),
    }


def parse_certificate(cert_pem: str, key_pem: str) -> dict:
    try:
        cert = x509.load_pem_x509_certificate(cert_pem.encode("utf-8"))
        serialization.load_pem_private_key(key_pem.encode("utf-8"), password=None)
    except Exception as exc:
        raise HTTPException(status_code=400, detail={"code": 40240, "message": f"证书或私钥格式无效: {exc}"}) from exc

    sans: list[str] = []
    try:
        ext = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName)
        sans = ext.value.get_values_for_type(x509.DNSName)
    except x509.ExtensionNotFound:
        pass

    subject_cn = cert.subject.get_attributes_for_oid(x509.NameOID.COMMON_NAME)
    domain = subject_cn[0].value if subject_cn else (sans[0] if sans else "unknown")

    issuer = cert.issuer.rfc4514_string()
    fingerprint = cert.fingerprint(hashes.SHA256()).hex()

    return {
        "domain": domain,
        "issuer": issuer,
        "valid_from": cert.not_valid_before_utc,
        "valid_to": cert.not_valid_after_utc,
        "fingerprint_sha256": fingerprint,
        "san_domains_json": json.dumps(sans, ensure_ascii=False),
    }


@router.get("")
async def list_certificates(
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(Certificate).order_by(Certificate.id.desc()))
    items = result.scalars().all()
    return success_response(
        {
            "items": [
                {
                    "id": item.id,
                    "name": item.name,
                    "domain": item.domain,
                    "issuer": item.issuer,
                    "valid_from": item.valid_from,
                    "valid_to": item.valid_to,
                    "status": item.status,
                    "fingerprint_sha256": item.fingerprint_sha256,
                    "san_domains": json.loads(item.san_domains_json or "[]"),
                    "created_at": item.created_at,
                }
                for item in items
            ],
            "total": len(items),
        }
    )


@router.post("")
async def upload_certificate(
    payload: CertificateUploadRequest,
    _: User = Depends(require_roles("admin", "operator")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    parsed = parse_certificate(payload.cert_pem, payload.key_pem)
    cert = Certificate(
        name=payload.name,
        domain=parsed["domain"],
        cert_pem=payload.cert_pem,
        key_pem=payload.key_pem,
        issuer=parsed["issuer"],
        valid_from=parsed["valid_from"],
        valid_to=parsed["valid_to"],
        fingerprint_sha256=parsed["fingerprint_sha256"],
        san_domains_json=parsed["san_domains_json"],
        status="active",
    )
    db.add(cert)
    await db.commit()
    await db.refresh(cert)
    return success_response({"id": cert.id}, "证书上传成功")


@router.get("/{cert_id}")
async def get_certificate(
    cert_id: int,
    _: User = Depends(require_roles("admin", "operator", "auditor")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(Certificate).where(Certificate.id == cert_id))
    cert = result.scalar_one_or_none()
    if cert is None:
        raise HTTPException(status_code=404, detail={"code": 40241, "message": "证书不存在"})

    return success_response(
        {
            "id": cert.id,
            "name": cert.name,
            "domain": cert.domain,
            "issuer": cert.issuer,
            "valid_from": cert.valid_from,
            "valid_to": cert.valid_to,
            "status": cert.status,
            "fingerprint_sha256": cert.fingerprint_sha256,
            "san_domains": json.loads(cert.san_domains_json or "[]"),
            "created_at": cert.created_at,
            "updated_at": cert.updated_at,
        }
    )


@router.delete("/{cert_id}")
async def delete_certificate(
    cert_id: int,
    _: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(select(Certificate).where(Certificate.id == cert_id))
    cert = result.scalar_one_or_none()
    if cert is None:
        raise HTTPException(status_code=404, detail={"code": 40241, "message": "证书不存在"})

    ref_count_result = await db.execute(select(func.count()).select_from(Site).where(Site.certificate_id == cert_id))
    ref_count = int(ref_count_result.scalar_one())
    if ref_count > 0:
        raise HTTPException(status_code=400, detail={"code": 40242, "message": "证书正在被站点引用，无法删除"})

    await db.delete(cert)
    await db.commit()
    return success_response(message="证书删除成功")
