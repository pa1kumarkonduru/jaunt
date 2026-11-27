"""Browser regressions for local origin/destination suggestions.

Run against a running app: uv run --with playwright python scripts/check_search_ui.py
"""

from __future__ import annotations

import argparse
import json

from playwright.sync_api import sync_playwright


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--screenshot")
    args = parser.parse_args()
    base_url = args.url.rstrip("/")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        context = browser.new_context(viewport={"width": 1440, "height": 1000})
        context.route(
            "**/*",
            lambda route: (
                route.continue_()
                if route.request.url.startswith(base_url + "/")
                else route.abort()
            ),
        )
        page = context.new_page()
        errors = []
        searches = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "request",
            lambda request: (
                searches.append(request.url) if "/api/geocode?" in request.url else None
            ),
        )
        page.goto(base_url, wait_until="domcontentloaded")
        page.wait_for_function("currentComparison !== null", timeout=30_000)
        origin = page.locator("#input-from")
        destination = page.locator("#input-to")
        origin.fill("High Li")
        origin_options = page.locator('#from-autocomplete [role="option"]')
        origin_options.first.wait_for()
        assert "High Line" in origin_options.first.inner_text()
        assert page.evaluate("originCoord === null")
        assert searches == [], "Typeahead must stay local"
        assert origin.get_attribute("aria-expanded") == "true"
        origin.press("ArrowDown")
        assert origin.get_attribute("aria-activedescendant")
        origin.press("Enter")
        page.wait_for_function(
            "originCoord !== null && !document.getElementById('select-origin-surface').disabled"
        )
        assert page.locator("#select-origin-surface").input_value() == "high_line"
        destination.fill("Gansevoort")
        destination_options = page.locator('#to-autocomplete [role="option"]')
        destination_options.first.wait_for()
        assert "Gansevoort" in destination_options.first.inner_text()
        destination_options.first.click()
        page.wait_for_function(
            "destCoord !== null && !document.getElementById('select-destination-surface').disabled"
        )
        with page.expect_response(
            lambda response: (
                response.url.endswith("/api/route")
                and response.request.method == "POST"
            )
        ) as pending:
            page.locator("#btn-calculate").click()
        assert pending.value.status == 200, pending.value.text()

        # A superseded response must not restore old suggestions or coordinates.
        page.evaluate("""() => {
            window.originalPlaceFetch = window.fetch;
            window.fetch = (url, options) => {
                if (String(url).includes('/api/places?q=Slowquery')) {
                    return new Promise(resolve => setTimeout(() => resolve(new Response(JSON.stringify([
                        {display_name:'Old stale suggestion',lat:40.74,lon:-74.008}
                    ]), {headers:{'Content-Type':'application/json'}})), 800));
                }
                return window.originalPlaceFetch(url, options);
            };
        }""")
        origin.fill("Slowquery")
        page.wait_for_timeout(300)
        origin.fill("High Li")
        origin_options.first.wait_for()
        page.wait_for_timeout(900)
        assert "Old stale" not in page.locator("#from-autocomplete").inner_text()
        assert page.evaluate("originCoord === null")
        origin.fill("Slowquery")
        page.wait_for_timeout(300)
        page.locator("#btn-clear-from").click()
        page.wait_for_timeout(900)
        assert origin.input_value() == ""
        assert not page.locator("#from-autocomplete").is_visible()
        page.evaluate("window.fetch = window.originalPlaceFetch")

        # Explicit submissions use the remote-capable API; labels remain text.
        page.route(
            "**/api/geocode?*",
            lambda route: route.fulfill(
                json=[
                    {
                        "display_name": '<img src=x onerror="window.searchInjection=true">, New York',
                        "lat": 40.7398,
                        "lon": -74.0083,
                    }
                ]
            ),
        )
        origin.fill("Unmatched search zzz")
        page.wait_for_function(
            "document.getElementById('from-autocomplete').textContent.includes('No nearby matches')"
        )
        assert searches == []
        page.locator("#btn-search-from").click()
        origin_options.first.wait_for()
        assert len(searches) == 1
        assert page.locator("#from-autocomplete img").count() == 0
        assert not page.evaluate("Boolean(window.searchInjection)")
        page.unroute("**/api/geocode?*")
        page.route(
            "**/api/geocode?*",
            lambda route: route.fulfill(
                status=503, json={"detail": "Provider unavailable"}
            ),
        )
        origin.fill("Unmatched search zzz")
        origin.press("Enter")
        page.wait_for_function(
            "document.getElementById('from-autocomplete').textContent.includes('unavailable')"
        )
        assert not page.locator("#btn-search-from").is_disabled()
        assert origin.get_attribute("aria-busy") == "false"
        page.unroute("**/api/geocode?*")

        origin.fill("High Li")
        origin_options.first.wait_for()
        origin_options.first.click()
        page.wait_for_function("originCoord !== null")
        destination.fill("Brooklyn Bri")
        destination_options.first.wait_for()
        assert "Brooklyn Bridge" in destination_options.first.inner_text()
        assert not page.locator("#from-autocomplete").is_visible()
        if args.screenshot:
            page.screenshot(path=args.screenshot)
        assert not errors, errors
        print(
            json.dumps(
                {
                    "browser_errors": errors,
                    "local_typeahead": "both endpoints passed",
                    "selection_and_routing": "passed",
                    "stale_and_clear": "passed",
                    "explicit_search_and_errors": "passed",
                    "html_safety": "passed",
                }
            )
        )
        context.close()
        browser.close()


if __name__ == "__main__":
    main()
