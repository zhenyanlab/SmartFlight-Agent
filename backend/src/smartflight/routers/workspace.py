"""Local, opt-in conversation files. The browser holds a separate capability per folder."""
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, SecretStr, field_validator

router = APIRouter(prefix="/workspace")
ROOT = Path(__file__).resolve().parents[4] / "workspace"
NAME = r"[0-9]{8}T[0-9]{12}Z-[a-f0-9]{8}-(conditions|note|itinerary)\.md"
LIMIT = 65536


class Access(BaseModel):
    workspace_key: SecretStr

    @field_validator("workspace_key")
    @classmethod
    def valid(cls, value):
        if UUID(value.get_secret_value()).version != 4:
            raise ValueError("Invalid workspace")
        return value


class Read(Access):
    name: str = Field(pattern="^" + NAME + "$")


class Write(Access):
    kind: Literal["note", "itinerary"]
    content: str = Field(min_length=1, max_length=16000)


@contextmanager
def folder(key):
    name = sha256(key.get_secret_value().encode()).hexdigest()
    flags = os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY
    try:
        ROOT.mkdir(mode=0o700, exist_ok=True)
        root = os.open(ROOT, flags)
        try:
            try:
                os.mkdir(name, 0o700, dir_fd=root)
            except FileExistsError:
                pass
            fd = os.open(name, flags, dir_fd=root)
            try:
                yield fd, ROOT / name
            finally:
                os.close(fd)
        finally:
            os.close(root)
    except OSError as exc:
        raise HTTPException(409, "目录或文件不可用，请检查本地权限和文件是否存在") from exc


def append(key, kind, content):
    data = content.strip().encode()
    if not data or len(data) > LIMIT:
        raise HTTPException(422, "文件为空或过大")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    name = f"{stamp}-{uuid4().hex[:8]}-{kind}.md"
    with folder(key) as (fd, _):
        temp = "." + uuid4().hex
        file = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=fd)
        try:
            with os.fdopen(file, "wb") as stream:
                stream.write(data)
            os.link(temp, name, src_dir_fd=fd, dst_dir_fd=fd)
        finally:
            os.unlink(temp, dir_fd=fd)
    return name


def snapshot(key, trip):
    fields = set(trip.confirmed_fields)
    if trip.pending_arrival:
        fields -= {"arrival", "departure", "visit_start"}
    facts = trip.model_dump(mode="json", include=fields, exclude_none=True)
    body = json.dumps(facts, ensure_ascii=False, indent=2)
    return append(key, "conditions", "# 已确认的旅行条件\n\n" + body)


@router.post("/list")
def listing(request: Access):
    with folder(request.workspace_key) as (fd, path):
        files = sorted((n for n in os.listdir(fd) if re.fullmatch(NAME, n)), reverse=True)
        return {"path": str(path), "files": files}


@router.post("/save")
def save(request: Write):
    return {"name": append(request.workspace_key, request.kind, request.content)}


@router.post("/read")
def read(request: Read):
    with folder(request.workspace_key) as (fd, _):
        file = os.open(request.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        with os.fdopen(file, "rb") as stream:
            info = os.fstat(file)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise HTTPException(409, "只能预览独立的普通文件")
            data = stream.read(LIMIT + 1)
            if len(data) > LIMIT:
                raise HTTPException(413, "文件过大")
            try:
                return {"content": data.decode()}
            except UnicodeError as exc:
                raise HTTPException(422, "文件需要使用 UTF-8 编码") from exc
