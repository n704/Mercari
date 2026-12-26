"""Refresh tests/fixtures from the live site. Run: .venv/bin/python scripts/capture_fixtures.py

Only fields listed below are kept, and names, text, and IDs are replaced, so no
real seller, shop, or listing can be identified from the fixtures.
"""

import json
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from mercari_shopper.interfaces import PageLoader  # noqa: E402
from mercari_shopper.models import ListingKind  # noqa: E402
from mercari_shopper.scraper import default_loader  # noqa: E402
from mercari_shopper.urls import BASE_URL, listing_url  # noqa: E402

FIXTURES = ROOT / "tests" / "fixtures"

SEARCH_FIELDS = [
    "status",
    "price",
    "itemType",
    "itemConditionId",
    "shippingPayerId",
    "itemBrand",
    "auction",
    "isNoPrice",
]
INDIVIDUAL_FIELDS = [
    "status",
    "price",
    "item_condition",
    "item_brand",
    "shipping_payer",
    "shipping_duration",
    "shipping_from_area",
    "num_likes",
    "auction_info",
]
SHOPS_DETAIL_FIELDS = [
    "brand",
    "condition",
    "shippingPayer",
    "shippingDuration",
    "shippingFromArea",
    "auction",
]


def pick(data: dict[str, Any], fields: list[str]) -> dict[str, Any]:
    return {field: data[field] for field in fields if field in data}


def without_id(auction: dict[str, Any] | None) -> dict[str, Any] | None:
    return None if auction is None else {**auction, "id": "1"}


def fake_id(kind: str, number: int) -> str:
    return f"m{number:011d}" if kind == "ITEM_TYPE_MERCARI" else f"FakeShopsProduct{number:06d}"


def clean_search(items: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "items": [
            {
                "id": fake_id(item["itemType"], number),
                "name": f"テスト商品 {number}",
                **pick(item, SEARCH_FIELDS),
                "auction": without_id(item.get("auction")),
            }
            for number, item in enumerate(items, start=1)
        ]
    }


def clean_individual(data: dict[str, Any]) -> dict[str, Any]:
    item = data["data"]
    seller = pick(item["seller"], ["star_rating_score", "num_ratings", "ratings"])
    return {
        "data": {
            "id": "m00000000001",
            "name": "テスト商品",
            "description": "テスト用の説明文です。",
            **pick(item, INDIVIDUAL_FIELDS),
            "auction_info": without_id(item.get("auction_info")),
            "seller": seller,
        }
    }


def clean_shops(data: dict[str, Any]) -> dict[str, Any]:
    detail = data["productDetail"]
    stats = pick(detail["shop"]["shopStats"], ["score", "reviewCount"])
    return {
        "name": "FakeShopsProduct000001",
        "displayName": "テスト商品",
        **pick(data, ["price", "productTags"]),
        "productDetail": {
            "description": "テスト用の説明文です。",
            **pick(detail, SHOPS_DETAIL_FIELDS),
            "productStats": pick(detail["productStats"], ["likesCount"]),
            "variants": [pick(variant, ["quantity", "soldOut"]) for variant in detail["variants"]],
            "shop": {"shopStats": stats},
        },
    }


def search(loader: PageLoader, keyword: str, status: str) -> list[dict[str, Any]]:
    url = f"{BASE_URL}/search?{urlencode({'keyword': keyword, 'status': status})}"
    data = loader.load_json(url, lambda u: "/v2/entities:search" in u)
    items: list[dict[str, Any]] = data["items"]
    return items


# The pages also request related listings, so the address must contain the ID too.
def open_individual(loader: PageLoader, item: dict[str, Any]) -> dict[str, Any]:
    url = listing_url(item["id"], ListingKind.INDIVIDUAL)
    return clean_individual(loader.load_json(url, lambda u: "/items/get?" in u and item["id"] in u))


def open_shops(loader: PageLoader, item: dict[str, Any]) -> dict[str, Any]:
    url = listing_url(item["id"], ListingKind.SHOPS)
    return clean_shops(loader.load_json(url, lambda u: "/shops/products/" in u and item["id"] in u))


def save(name: str, data: dict[str, Any]) -> None:
    text = json.dumps(data, ensure_ascii=False, indent=2)
    (FIXTURES / f"{name}.json").write_text(text + "\n", encoding="utf-8")
    print(f"saved {name}")


def main() -> None:
    def first(items: list[dict[str, Any]], kind: str) -> dict[str, Any]:
        return next(item for item in items if item["itemType"] == kind)

    individual, shops = "ITEM_TYPE_MERCARI", "ITEM_TYPE_BEYOND"
    loader = default_loader()
    try:
        # Coffee beans reliably return both listing kinds.
        on_sale = search(loader, "コーヒー豆", "on_sale")
        sold = search(loader, "コーヒー豆", "sold_out|trading")
        auctions = [i for i in search(loader, "オークション", "on_sale") if i.get("auction")]
        picks = [first(on_sale, individual), first(on_sale, shops), auctions[0]]
        save("search_mixed", clean_search(picks))
        save("individual_on_sale", open_individual(loader, picks[0]))
        save("shops_on_sale", open_shops(loader, picks[1]))
        save("individual_auction", open_individual(loader, picks[2]))
        save("individual_sold", open_individual(loader, first(sold, individual)))
        save("shops_sold", open_shops(loader, first(sold, shops)))
    finally:
        loader.close()


if __name__ == "__main__":
    main()
