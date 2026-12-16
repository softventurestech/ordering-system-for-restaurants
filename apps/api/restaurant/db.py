import base64
import hashlib
import hmac
import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from cryptography.fernet import Fernet
from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import create_engine, text

secret = os.environ["SESSION_SECRET"]
if len(secret) < 32:
    raise RuntimeError("Set SESSION_SECRET to at least 32 random characters")
cipher = Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))
engine = create_engine(
    os.environ["DATABASE_URL"],
    hide_parameters=True,
    pool_pre_ping=True,
    connect_args={
        "options": "-c search_path=restaurant,public",
        "prepare_threshold": None,
    },
)


def enc(value):
    return json.dumps(jsonable_encoder(value), sort_keys=True, separators=(",", ":"))


def digest(value):
    return hmac.new(secret.encode(), str(value).encode(), hashlib.sha256).hexdigest()


def rows(c, sql, **params):
    return [dict(row) for row in c.execute(text(sql), params).mappings()]


def one(c, sql, **params):
    result = rows(c, sql, **params)
    return result[0] if result else None


def execute(c, sql, **params):
    return c.execute(text(sql), params)


def fail(status, code, message, **details):
    raise HTTPException(status, {"code": code, "message": message, **details})


def settings(c):
    return one(
        c,
        "select name,currency,scale,timezone,hours,accepting,charge_tax,policy_version from restaurant_settings",
    )


def is_open(s):
    now = datetime.now(ZoneInfo(s["timezone"]))
    slot = s["hours"].get(str(now.weekday()))
    return bool(s["accepting"] and slot and slot[0] <= now.strftime("%H:%M") < slot[1])
