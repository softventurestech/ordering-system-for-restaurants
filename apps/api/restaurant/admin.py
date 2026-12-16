import re
import secrets
from urllib.parse import urlencode
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field

from .auth import origin
from .db import cipher, digest, enc, execute, fail, one
from .models import Model


class ConfigEdit(Model):
    name: str | None = Field(None, min_length=1, max_length=100)
    label: str | None = Field(None, min_length=1, max_length=80)
    position: int | None = None
    archived: bool | None = None
    category_id: UUID | None = None
    item_id: UUID | None = None
    description: str | None = Field(None, max_length=600)
    image: str | None = Field(None, pattern=r"^/food/[a-zA-Z0-9_.-]+$")
    price: int | None = Field(None, ge=0, le=100000000)
    rate: int | None = Field(None, ge=0, le=10000)
    min_options: int | None = Field(None, ge=0, le=20)
    max_options: int | None = Field(None, ge=0, le=20)
    available: bool | None = None
    delta: int | None = Field(None, ge=0, le=10000000)
    active: bool | None = None
    currency: str | None = Field(None, pattern=r"^[A-Z]{3}$")
    scale: int | None = Field(None, ge=0, le=3)
    timezone: str | None = None
    hours: dict[str, list[str]] | None = None
    accepting: bool | None = None
    charge_tax: int | None = Field(None, ge=0, le=10000)


resources = {
    "categories": ("menu_categories", "name position archived"),
    "menu-items": (
        "menu_items",
        "category_id name description image price rate min_options max_options available archived position",
    ),
    "menu-options": ("menu_options", "item_id name delta available archived"),
    "tables": ("dining_tables", "label active"),
    "settings": (
        "restaurant_settings",
        "name currency scale timezone hours accepting charge_tax",
    ),
}


def locator():
    key = secrets.token_urlsafe(30)
    return {
        "locator_digest": digest(key),
        "locator_cipher": cipher.encrypt(key.encode()).decode(),
    }


def resource(key):
    if key not in resources:
        fail(404, "resource_missing", "Unknown configuration resource.")
    return resources[key]


def safe(row):
    if "locator_cipher" in row:
        row["locator"] = cipher.decrypt(row.pop("locator_cipher").encode()).decode()
        row["menu_url"] = f"{origin}/?{urlencode({'table': row['locator']})}"
        row.pop("locator_digest")
    return row


def edit(c, a, key, ident, data):
    a.require()
    table, fields = resource(key)
    values = data.model_dump(exclude_none=True)
    if not values or set(values) - set(fields.split()):
        fail(422, "invalid_fields", "Check the fields for this resource.")
    if "timezone" in values:
        try:
            ZoneInfo(values["timezone"])
        except (ValueError, ZoneInfoNotFoundError):
            fail(422, "timezone", "Use an IANA time zone.")
    if "hours" in values:
        for day, slot in values["hours"].items():
            if (
                day not in list("0123456")
                or len(slot) != 2
                or not all(
                    re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d|24:00", x) for x in slot
                )
                or slot[0] >= slot[1]
            ):
                fail(422, "hours", "Use start/end times for each open weekday.")
        values["hours"] = enc(values["hours"])
    if key == "tables" and not ident:
        values.update(locator())
    if key == "tables" and values.get("active") is False:
        execute(c, "select id from dining_tables where id=:id for update", id=ident)
        if one(
            c,
            "select id from table_visits where table_id=:id and ended_at is null",
            id=ident,
        ):
            fail(409, "occupied", "Release the table before deactivating it.")
    bind = {k: ("cast(:hours as jsonb)" if k == "hours" else ":" + k) for k in values}
    if key == "settings" or ident:
        changes = [f"{k}={v}" for k, v in bind.items()]
        if key == "settings":
            changes += ["policy_version=policy_version+1"]
        if key == "menu-items":
            changes += ["revision=revision+1"]
        clause = "where id=true" if key == "settings" else "where id=:ident"
        row = one(
            c,
            f"update {table} set " + ",".join(changes) + " " + clause + " returning *",
            **values,
            ident=ident,
        )
    else:
        row = one(
            c,
            f"insert into {table} ("
            + ",".join(values)
            + ") values ("
            + ",".join(bind.values())
            + ") returning *",
            **values,
        )
    if not row:
        fail(404, "resource_missing", "Resource unavailable.")
    return safe(row)
