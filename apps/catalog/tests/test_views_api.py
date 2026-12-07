"""Catalogue pages and JSON API: roles, isolation, error shapes, the brief's numbers end to end."""
import json

import pytest

FOUR = ["VL-14", "CV-24", "DK-C1", "EL-T2"]


def post_json(client, url, body):
    return client.post(url, data=json.dumps(body), content_type="application/json")


# ---------------------------------------------------------------- pages
def test_signed_out_redirects_to_login(client, demo):
    response = client.get("/catalogue/")
    assert response.status_code == 302 and response["Location"].startswith("/login/")


def test_non_buyer_gets_403(client, demo):
    client.force_login(demo.finance)
    assert client.get("/catalogue/").status_code == 403
    assert client.get("/api/catalog/cart/").status_code == 403


def test_item_list_search_and_page_size(buyer_client):
    response = buyer_client.get("/catalogue/")
    assert response.status_code == 200
    assert len(response.context["rows"]) == 20 and response.context["page"].paginator.count == 132
    response = buyer_client.get("/catalogue/", {"q": "vertex business"})
    assert [r["item"].sku for r in response.context["rows"]] == ["VL-14"]
    assert b"54,900" in response.content and b"50,500 from 50" in response.content


def test_item_detail_shows_own_tiers(buyer_client):
    page = buyer_client.get("/catalogue/item/VL-14/")
    assert page.status_code == 200 and b"52,700" in page.content and b"53,900" not in page.content


def test_item_detail_other_company_item_is_404(zenith_client, demo):
    from apps.catalog.pricing import search_contract_items
    meridian_only = sorted(set(search_contract_items(demo.meridian).values_list("sku", flat=True)) -
                           set(search_contract_items(demo.zenith).values_list("sku", flat=True)))[0]
    assert zenith_client.get(f"/catalogue/item/{meridian_only}/").status_code == 404
    assert zenith_client.get("/catalogue/item/NOPE/").status_code == 404


def test_cart_add_form_and_cart_page(buyer_client):
    response = buyer_client.post("/catalogue/cart/add/", {"sku": "EL-T2", "quantity": 20})
    assert response.status_code == 302 and response["Location"] == "/catalogue/cart/"
    page = buyer_client.get("/catalogue/cart/")
    assert b"1,24,000" in page.content and b"12 now, 8 on 5 Dec" in page.content
    # The button links to M3's create page once procurement:create exists; until then it is disabled.
    from apps.core.templatetags.nav import nav_url
    url = nav_url("procurement:create")
    assert (url.encode() in page.content) if url != "#" else (b"available soon" in page.content)


def test_cart_add_rejects_bad_quantity(buyer_client):
    response = buyer_client.post("/catalogue/cart/add/", {"sku": "EL-T2", "quantity": 0}, follow=True)
    assert b"Enter a whole number from 1 to 10000." in response.content


def test_cart_add_requires_post_and_csrf(demo):
    from django.test import Client

    strict = Client(enforce_csrf_checks=True)
    strict.force_login(demo.rohan)
    assert strict.post("/catalogue/cart/add/", {"sku": "VL-14", "quantity": 1}).status_code == 403
    assert strict.get("/catalogue/cart/add/").status_code == 405


# ---------------------------------------------------------------- JSON API
def test_api_requires_login(client, demo):
    response = client.get("/api/catalog/items/")
    assert response.status_code == 401 and response.json()["error"]["code"] == "NOT_AUTHENTICATED"


def test_api_items_shape(buyer_client):
    data = buyer_client.get("/api/catalog/items/", {"q": "laptop", "category": "LAPTOP"}).json()
    first = data["results"][0]
    assert data["page"] == 1 and data["pageSize"] == 20
    assert first == {
        "sku": "VL-14", "name": "Vertex Business Laptop 14", "category": "LAPTOP",
        "keySpecs": "16 GB RAM, 512 GB SSD, 3-year on-site warranty",
        "tiers": [{"minQty": 1, "maxQty": 9, "unitPrice": 54900}, {"minQty": 10, "maxQty": 49, "unitPrice": 52700},
                  {"minQty": 50, "maxQty": None, "unitPrice": 50500}],
        "listPrice": 62000, "stockQty": 120, "availability": "IN_STOCK", "leadTimeDays": 3}


def test_api_price(buyer_client):
    data = buyer_client.get("/api/catalog/items/VL-14/price/", {"qty": 20}).json()
    assert data == {"sku": "VL-14", "qty": 20, "unitPrice": 52700, "tier": {"minQty": 10, "maxQty": 49},
                    "lineTotal": 1054000, "listUnitPrice": 62000, "savings": 186000, "availability": "IN_STOCK"}


def test_api_price_zenith(zenith_client):
    assert zenith_client.get("/api/catalog/items/VL-14/price/", {"qty": 20}).json()["unitPrice"] == 53900


@pytest.mark.parametrize("qty", ["0", "abc", "", "10001", "-3"])
def test_price_api_422(buyer_client, qty):
    response = buyer_client.get("/api/catalog/items/VL-14/price/", {"qty": qty})
    assert response.status_code == 422
    assert response.json() == {"error": {"code": "VALIDATION_ERROR", "message": "Check the quantity.",
                                         "fields": {"qty": "Enter a whole number from 1 to 10000."}}}


def test_price_api_404_for_unknown_sku(buyer_client):
    assert buyer_client.get("/api/catalog/items/NOPE/price/", {"qty": 1}).status_code == 404


def test_api_cart_set_four_items(buyer_client):
    for sku in FOUR:
        response = post_json(buyer_client, "/api/catalog/cart/items/", {"sku": sku, "quantity": 20})
        assert response.status_code == 200
    data = buyer_client.get("/api/catalog/cart/").json()
    assert (data["subtotal"], data["gst"], data["total"], data["savings"]) == (1506000, 271080, 1777080, 278000)
    assert post_json(buyer_client, "/api/catalog/cart/items/", {"sku": "VL-14", "quantity": 0}).json()["itemCount"] == 60


def test_api_cart_set_errors(buyer_client):
    bad_json = buyer_client.post("/api/catalog/cart/items/", data="{nope", content_type="application/json")
    assert bad_json.status_code == 400 and bad_json.json()["error"]["code"] == "BAD_REQUEST"
    assert post_json(buyer_client, "/api/catalog/cart/items/", {"sku": "VL-14"}).status_code == 400
    assert post_json(buyer_client, "/api/catalog/cart/items/", {"sku": "VL-14", "quantity": -1}).status_code == 422
    assert post_json(buyer_client, "/api/catalog/cart/items/", {"sku": "NOPE", "quantity": 1}).status_code == 404


def test_pending_company_cannot_see_prices(buyer_client, demo):
    """PH-A5: until the GSTIN is verified, contract prices stay hidden (page 403, API COMPANY_PENDING)."""
    demo.meridian.status = "PENDING"
    demo.meridian.save(update_fields=["status"])
    assert buyer_client.get("/catalogue/").status_code == 403
    response = buyer_client.get("/api/catalog/items/VL-14/price/", {"qty": 1})
    assert response.status_code == 403 and response.json()["error"]["code"] == "COMPANY_PENDING"
    assert post_json(buyer_client, "/api/ai/assistant/", {"message": "laptops"}).status_code == 403
