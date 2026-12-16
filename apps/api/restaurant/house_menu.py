"""Add the house menu once, preserving staff edits on subsequent development starts."""

from uuid import NAMESPACE_URL, uuid5

from .db import execute, one
from .deals import DEAL_CATEGORY, ensure_category

SPECIALS = [
    (
        "Best deals",
        "Smash Lunch Tray",
        "A cheddar smash burger, seasoned fries and a cold cola.",
        990,
        "smash-meal",
    ),
    (
        "Best deals",
        "Slider Picnic",
        "Two crispy chicken sliders, skin-on fries and strawberry lemonade.",
        1150,
        "slider-box",
    ),
    (
        "Best deals",
        "The House Feast",
        "Three cheeseburgers, two baskets of fries and three house soft drinks.",
        2690,
        "house-feast",
    ),
    (
        "Main course",
        "Peri-peri Chicken",
        "Flame-grilled chicken with lemon, peri-peri butter and spiced rice.",
        1190,
        "peri-chicken",
    ),
    (
        "Main course",
        "Roasted Tomato Penne",
        "Penne tossed in a slow-roasted tomato cream with parmesan and basil.",
        890,
        "tomato-penne",
    ),
    (
        "Main course",
        "Peppercorn Steak",
        "Sliced beef steak, roast potatoes and cracked black pepper sauce.",
        1790,
        "pepper-steak",
    ),
    (
        "Sliders",
        "Sticky Beef Sliders",
        "Two mini beef burgers brushed with a sticky glaze, finished with house pickles.",
        690,
        "beef-sliders",
    ),
    (
        "Sliders",
        "Crispy Chicken Sliders",
        "Two buttermilk chicken sliders with slaw and smoked paprika mayo.",
        640,
        "slider-box",
    ),
    (
        "Sides",
        "Buttermilk Tenders",
        "A basket of crunchy chicken tenders with smoky dipping sauce.",
        490,
        "chicken-tenders",
    ),
    (
        "Sides",
        "Golden Onion Rings",
        "Thick rings of sweet onion in a crisp crumb.",
        290,
        "onion-rings",
    ),
    (
        "Sides",
        "Loaded Jalapeño Fries",
        "Skin-on fries with melted cheddar, pickled jalapeños and paprika.",
        390,
        "loaded-fries",
    ),
    (
        "Drinks",
        "Mint Lime Fizz",
        "Fresh mint, squeezed lime and sparkling soda over ice.",
        310,
        "mint-lime",
    ),
    (
        "Drinks",
        "Peach Iced Tea",
        "Brewed black tea chilled with sliced peach and lemon.",
        290,
        "peach-tea",
    ),
    (
        "Drinks",
        "Strawberry Lemonade",
        "Crushed strawberries, fresh lemon and a splash of soda.",
        340,
        "berry-lemonade",
    ),
    ("Drinks", "Classic Cola", "A tall glass of chilled cola over ice.", 160, "cola"),
    (
        "Drinks",
        "Iced Latte",
        "Espresso, cold milk and plenty of ice.",
        370,
        "iced-latte",
    ),
    (
        "Shakes",
        "Dark Chocolate Shake",
        "Chocolate ice cream blended thick, topped with whipped cream and chocolate curls.",
        480,
        "cocoa-shake",
    ),
]


def add_house_menu(c):
    keys = {
        name: uuid5(NAMESPACE_URL, "ember-bun/item/" + name) for _, name, *_ in SPECIALS
    }
    existing_count = one(
        c,
        "select count(*) as total from menu_items where id=any(:ids)",
        ids=list(keys.values()),
    )
    if existing_count["total"] == len(keys):
        return
    ensure_category(c)
    categories = {"Best deals": DEAL_CATEGORY}
    for name, position in (
        ("Main course", 0),
        ("Sliders", 0),
        ("Sides", 1),
        ("Shakes", 2),
        ("Drinks", 3),
    ):
        key = uuid5(NAMESPACE_URL, "ember-bun/category/" + name)
        existing = one(
            c,
            "select id from menu_categories where id=:id or name=:name order by (id=:id) desc limit 1",
            id=key,
            name=name,
        )
        if not existing:
            execute(
                c,
                "insert into menu_categories(id,name,position) values(:id,:name,:pos)",
                id=key,
                name=name,
                pos=position,
            )
        categories[name] = existing["id"] if existing else key
    for pos, (cat, name, description, price, image) in enumerate(SPECIALS):
        ident = keys[name]
        fixed = int(cat == "Best deals")
        added = one(
            c,
            """insert into menu_items(id,category_id,name,description,price,image,position,min_options,max_options)
            values(:id,:cat,:name,:description,:price,:image,:pos,:fixed,:fixed) on conflict (id) do nothing returning id""",
            id=ident,
            cat=categories[cat],
            name=name,
            description=description,
            price=price * 100,
            image=f"/food/{image}.webp",
            pos=pos + 10,
            fixed=fixed,
        )
        if added and fixed:
            execute(
                c,
                "insert into menu_options(item_id,name,delta) values(:id,:description,0)",
                id=ident,
                description=description,
            )
