from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from typing_extensions import Annotated

Reason = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CartLine(Model):
    item_id: UUID
    quantity: int = Field(ge=1, le=99)
    options: list[UUID] = Field(default_factory=list, max_length=20)
    notes: str = Field(default="", max_length=300)


class Quote(Model):
    mode: Literal["pickup", "dine_in"]
    order_id: UUID | None = None
    lines: list[CartLine] = Field(min_length=1, max_length=60)


class Confirm(Model):
    quote: str = Field(max_length=100000)


class Checkout(Confirm):
    name: Reason
    contact: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=5, max_length=40)
    ]


class Review(Model):
    version: int = Field(ge=0)


class Seat(Model):
    order_id: UUID | None = None
    arrival_code: str = ""
    version: int | None = None


class Join(Model):
    locator: str = Field(max_length=128)
    code: str = Field(max_length=12)


class Adjustment(Review):
    kind: Literal["void", "charge", "discount", "comp", "offset"]
    reason: Reason
    line_id: UUID | None = None
    quantity: int = Field(default=0, ge=0, le=999)
    amount: int = Field(default=0, ge=0, le=100000000000)


class Revision(Review):
    line_ids: list[UUID] = Field(min_length=1, max_length=60)
    reason: Reason
    quote: str | None = None
    guest_agreed: Literal[True]


class Transition(Model):
    state: Literal["preparing", "ready", "fulfilled"]


class Notice(Model):
    notice_ids: list[UUID] = Field(min_length=1, max_length=100)


class Cancel(Review):
    reason: Reason


class Settle(Review):
    total: int = Field(ge=0)
    tender: Literal["cash", "terminal"]
    received: int = Field(ge=0, le=1000000000000)


class Login(Model):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=256)
