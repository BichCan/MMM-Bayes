from __future__ import annotations

from email import policy
from email.parser import BytesParser

from fastapi import Request

from src.api.errors import ApiError

MAX_BODY_BYTES = 6 * 1024 * 1024


def file_field(body: bytes, content_type: str, field: str = "file") -> bytes:
    if len(body) > MAX_BODY_BYTES:
        raise ApiError("Tệp quá lớn.", 413)
    if not content_type.lower().startswith("multipart/form-data"):
        return body
    header = b"Content-Type: " + content_type.encode("latin-1") + b"\r\n\r\n"
    message = BytesParser(policy=policy.HTTP).parsebytes(header + body)
    for part in message.iter_parts():
        if part.get_param("name", header="content-disposition") == field:
            return part.get_payload(decode=True) or b""
    raise ApiError("Hãy chọn tệp CSV (trường file).", 422)


async def read_file_field(request: Request, field: str = "file") -> bytes:
    return file_field(await request.body(), request.headers.get("content-type", ""), field)
