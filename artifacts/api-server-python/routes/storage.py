import os
import uuid
import json
import httpx
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Request
from fastapi.responses import StreamingResponse
from typing import Optional
from auth_utils import get_current_user

router = APIRouter()

REPLIT_SIDECAR = "http://127.0.0.1:1106"
PRIVATE_OBJECT_DIR = os.environ.get("PRIVATE_OBJECT_DIR", "")
PUBLIC_OBJECT_SEARCH_PATHS = [p.strip() for p in os.environ.get("PUBLIC_OBJECT_SEARCH_PATHS", "").split(",") if p.strip()]

ALLOWED_MIME = {
    "image/jpeg", "image/png", "image/webp", "image/gif",
    "video/mp4", "video/webm",
}
JPEG_MAGIC = b"\xff\xd8\xff"
PNG_MAGIC = b"\x89PNG"
WEBP_MAGIC_RIFF = b"RIFF"


def detect_mime(data: bytes) -> Optional[str]:
    if data[:3] == JPEG_MAGIC:
        return "image/jpeg"
    if data[:4] == PNG_MAGIC:
        return "image/png"
    if data[:4] == WEBP_MAGIC_RIFF and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:4] == b"GIF8":
        return "image/gif"
    return None


def parse_object_path(path: str):
    if not path.startswith("/"):
        path = "/" + path
    parts = path.split("/")
    if len(parts) < 3:
        raise ValueError("Invalid path")
    bucket = parts[1]
    obj = "/".join(parts[2:])
    return bucket, obj


async def sign_object_url(bucket: str, obj: str, method: str, ttl_sec: int) -> str:
    payload = {
        "bucket_name": bucket,
        "object_name": obj,
        "method": method,
        "expires_at": __import__("datetime").datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
    }
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{REPLIT_SIDECAR}/object-storage/signed-object-url",
            json=payload
        )
        if not resp.is_success:
            raise HTTPException(status_code=500, detail="Failed to sign object URL")
        return resp.json()["signed_url"]


@router.post("/api/storage/upload")
async def upload_file(
    file: UploadFile = File(...),
    context: Optional[str] = "general",
    user=Depends(get_current_user),
):
    if not PRIVATE_OBJECT_DIR:
        raise HTTPException(status_code=500, detail="Object storage not configured")

    data = await file.read()
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large (max 10MB)")

    detected = detect_mime(data[:16])
    content_type = detected or file.content_type or "application/octet-stream"

    if content_type not in ALLOWED_MIME:
        raise HTTPException(status_code=400, detail="File type not allowed. Use JPG, PNG, or WebP.")

    object_id = str(uuid.uuid4())
    dir_ = PRIVATE_OBJECT_DIR.rstrip("/")
    full_path = f"{dir_}/uploads/{object_id}"
    bucket, obj_name = parse_object_path(full_path)

    signed_url = await sign_object_url(bucket, obj_name, "PUT", 900)
    async with httpx.AsyncClient(timeout=60) as client:
        put_resp = await client.put(signed_url, content=data, headers={"Content-Type": content_type})
        if not put_resp.is_success:
            raise HTTPException(status_code=500, detail="Failed to upload file")

    normalized = f"/objects/uploads/{object_id}"
    return {"url": normalized, "contentType": content_type}


@router.get("/api/storage/upload-url")
async def get_upload_url(user=Depends(get_current_user)):
    if not PRIVATE_OBJECT_DIR:
        raise HTTPException(status_code=500, detail="Object storage not configured")
    object_id = str(uuid.uuid4())
    dir_ = PRIVATE_OBJECT_DIR.rstrip("/")
    full_path = f"{dir_}/uploads/{object_id}"
    bucket, obj_name = parse_object_path(full_path)
    signed_url = await sign_object_url(bucket, obj_name, "PUT", 900)
    return {"uploadUrl": signed_url, "objectPath": f"/objects/uploads/{object_id}"}


@router.get("/api/objects/{path:path}")
async def get_object(path: str, user=Depends(get_current_user)):
    if not PRIVATE_OBJECT_DIR:
        raise HTTPException(status_code=500, detail="Object storage not configured")

    dir_ = PRIVATE_OBJECT_DIR.rstrip("/")
    full_path = f"{dir_}/{path}"
    bucket, obj_name = parse_object_path(full_path)

    signed_url = await sign_object_url(bucket, obj_name, "GET", 3600)
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(signed_url)
        if resp.status_code == 404:
            raise HTTPException(status_code=404, detail="Object not found")
        if not resp.is_success:
            raise HTTPException(status_code=500, detail="Failed to fetch object")
        content_type = resp.headers.get("content-type", "application/octet-stream")
        return StreamingResponse(
            iter([resp.content]),
            media_type=content_type,
            headers={"Cache-Control": "private, max-age=3600"},
        )
