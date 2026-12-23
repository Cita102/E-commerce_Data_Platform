from src.ingestion.crawl_products import (
    MAX_FALLBACK_DOMAINS,
    build_domain_plan,
    extract_react_data,
    get_attempt_domains,
    is_invalid_page,
    parse_product,
)


def page(js_object):
    return f"<html><script>var react_data = {js_object}; var other = {{}};</script></html>"


def test_extract_react_data_reads_nested_object():
    assert extract_react_data(page('{"a": {"b": [{"c": 1}]}, "d": 2}')) == {"a": {"b": [{"c": 1}]}, "d": 2}


def test_extract_react_data_ignores_braces_and_escaped_quotes_inside_strings():
    assert extract_react_data(page(r'{"name": "ring } \" {", "x": 1}')) == {"name": 'ring } " {', "x": 1}


def test_extract_react_data_returns_none_when_missing_or_broken():
    assert extract_react_data("<html></html>") is None
    assert extract_react_data('var react_data = {"a": {"b": 1}') is None  # thiếu ngoặc đóng
    assert extract_react_data("var react_data = {a: 1};") is None  # không phải JSON


def test_parse_product_uses_gender_from_attributes_when_top_level_is_empty():
    html = page('{"product_id": 7, "name": "Ring", "gender": null, "attributes": {"gender": {"value": "women"}}}')
    product = parse_product(html, "7", "https://a.example/catalog/product/view/id/7", "a.example")
    assert (product["product_id"], product["name"], product["gender"]) == ("7", "Ring", "women")
    assert product["domain_used"] == "a.example"


def test_is_invalid_page():
    assert is_invalid_page("") == (True, "empty_or_too_short")
    assert is_invalid_page("Access Denied" + " " * 1000) == (True, "access_denied")
    assert is_invalid_page("<h1>404 Not Found</h1>" + " " * 1000) == (True, "404_not_found")
    assert is_invalid_page("<h1>Ring</h1>" + " " * 1000) == (False, None)


def test_domain_plan_orders_fallback_domains_by_frequency():
    rows = [("1", "https://a.example/x"), ("2", "https://b.example/y?z=1"), ("3", "https://b.example/z")]
    product_domain, fallback = build_domain_plan(rows)
    assert product_domain == {"1": "a.example", "2": "b.example", "3": "b.example"}
    assert fallback == ["b.example", "a.example"]


def test_attempt_domains_start_with_original_and_do_not_repeat_it():
    fallback = [f"d{i}.example" for i in range(10)]
    attempts = get_attempt_domains("d2.example", fallback)
    assert attempts[0] == "d2.example"
    assert len(attempts) == len(set(attempts)) == MAX_FALLBACK_DOMAINS + 1
