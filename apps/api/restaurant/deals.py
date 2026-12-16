from uuid import UUID

from pydantic import Field

from .admin import ConfigEdit, edit
from .db import execute, fail, one
from .models import Model

# A stable identity keeps merchandising separate from the editable category label.
DEAL_CATEGORY = UUID("7995e742-2e52-48df-878d-24d8f4905c77")


class DealEdit(Model):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1, max_length=600)
    price: int = Field(ge=0, le=100000000)
    image: str | None = Field(None, pattern=r"^/food/[a-zA-Z0-9_.-]+$")
    available: bool = True
    archived: bool = False
    rate: int = Field(0, ge=0, le=10000)
    position: int = 0


def ensure_category(c):
    execute(
        c,
        """insert into menu_categories(id,name,position)
        values(:id,'Best deals',-10) on conflict (id) do nothing""",
        id=DEAL_CATEGORY,
    )


def save_deal(c, actor, ident, body):
    actor.require()
    ensure_category(c)
    if ident and not one(
        c,
        "select id from menu_items where id=:id and category_id=:cat for update",
        id=ident,
        cat=DEAL_CATEGORY,
    ):
        fail(404, "deal_missing", "Select an existing deal.")
    item = edit(
        c,
        actor,
        "menu-items",
        ident,
        ConfigEdit(
            **body.model_dump(), category_id=DEAL_CATEGORY, min_options=1, max_options=1
        ),
    )
    # A required zero-price option snapshots the included food on every ticket
    # and receipt using the same pricing and preorder checks as other items.
    included = one(
        c,
        "select id from menu_options where item_id=:id and not archived order by id limit 1",
        id=item["id"],
    )
    if included:
        execute(
            c,
            "update menu_options set name=:contents where id=:id",
            id=included["id"],
            contents=body.description,
        )
    else:
        execute(
            c,
            "insert into menu_options(item_id,name,delta) values(:id,:contents,0)",
            id=item["id"],
            contents=body.description,
        )
    return item
