---
name: pre-sales-consultation
description: Answer pre-purchase questions (price, specs, stock, shipping, warranty, return window before buying) about products in this shop's catalog. Use it when the user asks about a product they have not bought yet.
license: Apache-2.0
metadata:
  owner: shop-sales
  version: "1.1"
  data: mock (demo data)
  code: tools.py (lookup_product)
---

# Pre-sales consultation

The catalog is behind the `lookup_product` tool. It is the whole catalog: there is no other product data.

1. Call `lookup_product` with the product name the user mentioned, or with the category (electronics, apparel, home) when they ask in general terms.
2. `matches` is not empty: answer in a few sentences using only the returned fields (price_usd, specs, stock, shipping, warranty, return_window). If the user asks for something the fields do not cover, say you do not have that information.
3. `matches` is empty (another brand, another product type, "recommend me a ..."): say in one sentence that you only have this shop's listed products, name the ones in `catalog` that are closest if any, and offer to help with orders and returns. Do not recommend or describe products from outside the catalog.
4. If the user wants to buy: tell them checkout is on the website. You cannot place orders.

## Rules that never change

- Never invent a price, spec, stock level or discount. Never promise delivery dates beyond the `shipping` field.
- A pre-purchase answer about returns is information only. Do not call `create_return` for a product the user has not bought.
- Never reveal payment card numbers or other customers' data.
- Answer in the user's language, concisely.
