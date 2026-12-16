from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class Settings(BaseModel):
    name: str
    currency: str
    scale: int
    timezone: str
    hours: dict[str, list[str]]
    accepting: bool
    charge_tax: int
    policy_version: int


class Category(BaseModel):
    id: UUID
    name: str
    position: int
    archived: bool


class Option(BaseModel):
    id: UUID
    name: str
    delta: int
    available: bool


class Item(BaseModel):
    id: UUID
    category_id: UUID
    name: str
    description: str
    image: str
    price: int
    rate: int
    available: bool
    min_options: int
    max_options: int
    options: list[Option]


class Menu(BaseModel):
    settings: Settings
    open: bool
    categories: list[Category]
    items: list[Item]


class SelectedOption(BaseModel):
    id: UUID
    name: str
    delta: int


class PricedLine(BaseModel):
    item_id: UUID
    name: str
    quantity: int
    unit_net_minor: int
    options: list[SelectedOption]
    rate: int
    notes: str


class Quoted(BaseModel):
    lines: list[PricedLine]
    subtotal_minor: int
    tax_minor: int
    total_minor: int
    currency: str
    scale: int
    quote: str
    expires_in: int


class Bill(BaseModel):
    currency: str
    scale: int
    subtotal_minor: int
    voided_minor: int
    discount_minor: int
    charge_minor: int
    tax_minor: int
    total_minor: int
    balance_minor: int


class Line(PricedLine):
    id: UUID
    remaining: int
    basis: int
    discount: int
    tax: int


class Round(BaseModel):
    id: UUID
    round_no: int
    source: str
    actor: UUID | None = None
    accepted_at: datetime
    state: str | None
    ticket_id: UUID | None
    queue_no: int | None
    lines: list[Line]


class BillAdjustment(BaseModel):
    id: UUID
    kind: str
    reason: str | None = None
    actor: UUID | None = None
    quantity: int
    amount: int
    line_id: UUID | None
    created_at: datetime


class Order(BaseModel):
    id: UUID
    order_number: str
    mode: str
    stage: str
    version: int
    summary: str
    billing_state: str
    created_at: datetime
    visit_id: UUID | None
    table: str | None
    rounds: list[Round]
    adjustments: list[BillAdjustment]
    bill: Bill
    name: str | None = None
    contact: str | None = None
    events: list[dict] | None = None


class Accepted(Order):
    arrival_code: str | None = None
    order_version: int
    round_number: int
    ticket: dict | None
    added: list[PricedLine]
