"""Code of the pre-sales-consultation skill (mock / demo data).

SKILL.md says WHEN and HOW to answer a pre-purchase question; this file holds the data and the tool the skill calls.
The catalog lives only here, so the skill text cannot drift from the data. Items match ORDERS in the shop's tools.py and
the return windows match its POLICY. skills/__init__.py collects TOOLS from every skill directory.
"""

from strands import tool

CATALOG = {
    "Bluetooth headphones": {
        "category": "electronics", "price_usd": 59.0,
        "specs": "Bluetooth 5.3, 30 h battery, USB-C charging, foldable",
        "stock": "in stock (120 units)", "shipping": "ships in 1 business day, arrives in 3-5 business days",
        "warranty": "12 months", "return_window": "30 days after delivery if undamaged",
    },
    "Wool sweater": {
        "category": "apparel", "price_usd": 80.0,
        "specs": "100% merino wool, sizes S / M / L / XL, colours navy and grey, hand wash",
        "stock": "M and L in stock, S and XL out of stock",
        "shipping": "ships in 2 business days, arrives in 4-6 business days",
        "warranty": "none", "return_window": "30 days after delivery if unwashed and unworn",
    },
    "Coffee grinder": {
        "category": "home", "price_usd": 35.0,
        "specs": "burr grinder, 15 grind settings, 200 g hopper, 120 W",
        "stock": "in stock (40 units)", "shipping": "ships in 1 business day, arrives in 3-5 business days",
        "warranty": "24 months", "return_window": "14 days after delivery",
    },
}


@tool
def lookup_product(query: str) -> dict:
    """Look up products in this shop's catalog for a pre-purchase question.

    Args:
        query: a product name (for example "Bluetooth headphones") or a category (electronics, apparel, home).

    Returns the matching products with price, specs, stock, shipping, warranty and return window. When nothing
    matches, returns an empty list and the names of the products the shop does sell.
    """
    q = (query or "").strip().lower()
    matches = [{"name": name, **item} for name, item in CATALOG.items()
               if q and (q in name.lower() or name.lower() in q or q == item["category"])]
    return {"matches": matches} if matches else {"matches": [], "catalog": list(CATALOG)}


TOOLS = [lookup_product]
