"""Verify the real browser/API flow and optionally record a captioned demo.

Run against an already running app. Playwright is an optional developer tool:
  uv run --with playwright python -m playwright install chromium
  uv run --with playwright python scripts/record_demo.py
"""

from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--output", type=Path, default=Path("docs/demo.webm"))
    parser.add_argument(
        "--screenshot", type=Path, help="Optional screenshot of the first comparison"
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Run assertions without recording or pauses",
    )
    parser.add_argument(
        "--offline", action="store_true", help="Block all non-local browser requests"
    )
    args = parser.parse_args()
    base_url = args.url.rstrip("/")
    with (
        tempfile.TemporaryDirectory(prefix="jaunt-demo-") as temporary,
        sync_playwright() as playwright,
    ):
        browser = playwright.chromium.launch()
        recording = (
            {}
            if args.validate_only
            else {
                "record_video_dir": temporary,
                "record_video_size": {"width": 1440, "height": 1000},
            }
        )
        context = browser.new_context(
            viewport={"width": 1440, "height": 1000}, **recording
        )
        if args.offline:
            context.route(
                "**/*",
                lambda route: (
                    route.continue_()
                    if route.request.url.startswith(base_url + "/")
                    else route.abort()
                ),
            )
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        def caption(message: str, seconds: float = 7) -> None:
            page.evaluate(
                """message => {
                let panel = document.getElementById('demo-caption');
                if (!panel) {
                    panel = document.createElement('div');
                    panel.id = 'demo-caption';
                    panel.style.cssText = 'position:fixed;left:20px;top:158px;max-width:650px;z-index:10000;background:#0f172af2;color:#fff;padding:15px 20px;border:1px solid #818cf8;border-radius:12px;font:18px/1.45 system-ui;box-shadow:0 8px 25px #0006;pointer-events:none';
                    document.body.append(panel);
                }
                panel.textContent = message;
            }""",
                message,
            )
            if not args.validate_only:
                page.wait_for_timeout(seconds * 1000)

        page.goto(base_url, wait_until="domcontentloaded")
        page.wait_for_function("currentComparison !== null", timeout=30_000)
        assert not page.locator("#map-pick-prompt").is_visible()
        if args.validate_only:
            searches = []
            page.on(
                "request",
                lambda request: (
                    searches.append(request.url)
                    if "/api/geocode?" in request.url
                    else None
                ),
            )
            label = page.locator("#input-from").input_value()
            page.route(
                "**/api/geocode?*",
                lambda route: route.fulfill(
                    json=[
                        {
                            "display_name": '<img src=x onerror="window.jauntInjectionRan=true">, New York',
                            "lat": 40.7398,
                            "lon": -74.0083,
                            "type": "test",
                        }
                    ]
                ),
            )
            page.locator("#input-from").fill("Test explicit address search")
            page.wait_for_timeout(350)
            assert searches == [], "Typing must not call the public geocoder"
            page.locator("#input-from").press("Enter")
            page.locator('#from-autocomplete [role="option"]').wait_for()
            assert len(searches) == 1
            assert page.locator("#from-autocomplete img").count() == 0
            page.locator("#input-from").fill(label)
            page.unroute("**/api/geocode?*")
        scenarios_response = page.request.get(base_url + "/api/scenarios")
        assert scenarios_response.ok, scenarios_response.text()
        scenarios = scenarios_response.json()
        first = scenarios[0]
        payload = {
            key: first[key]
            for key in (
                "origin",
                "destination",
                "origin_surface",
                "destination_surface",
                "baseline_options",
            )
        }
        response = page.request.post(base_url + "/api/compare", data=payload)
        assert response.status == 200, response.text()
        result = response.json()
        assert result["standard_2d"]["metadata"]["traversed_layers"] == [0]
        assert (
            "high_line" not in result["standard_2d"]["metadata"]["traversed_surfaces"]
        )
        assert (
            result["standard_2d"]["geometry"] != result["elevation_aware"]["geometry"]
        )
        assert result["elevation_aware"]["metadata"]["elevation_is_approximate"]
        display = {
            "HTTP": response.status,
            "POST": "/api/compare",
            "request": payload,
            "response_summary": result["comparison_metrics"],
            "returns": [
                "GeoJSON geometry",
                "elevation_profile",
                "segments",
                "navigation_cues",
                "source/uncertainty metadata",
            ],
        }
        page.evaluate(
            """text => {
            const panel = document.createElement('pre');
            panel.id = 'demo-api';
            panel.style.cssText = 'position:fixed;inset:115px 25px 25px;z-index:11000;margin:0;overflow:auto;background:#0f172afc;color:#e0e7ff;padding:25px;font:18px/1.5 monospace;border:1px solid #818cf8;border-radius:12px';
            panel.textContent = text; document.body.append(panel);
        }""",
            json.dumps(display, indent=2),
        )
        if not args.validate_only:
            page.wait_for_timeout(9000)
        page.locator("#demo-api").evaluate("element => element.remove()")
        page.wait_for_timeout(600)
        assert page.locator("#elevationChart").is_visible()
        chart = page.evaluate(
            "elevationChart.data.datasets.map(dataset => dataset.data)"
        )
        assert all(
            isinstance(point, dict) and "x" in point and "y" in point
            for points in chart
            for point in points
        )
        if args.screenshot:
            args.screenshot.parent.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(args.screenshot))
        caption(
            "Same coordinates, different walking surfaces: indigo follows the High Line; dashed red follows mapped streets. The profile compares approximate surface heights.",
            9,
        )

        descriptions = [
            "Entering the High Line mid-route: street to deck requires mapped stairs, a ramp, or an elevator. Level-change cues describe the access movement.",
            "Brooklyn Bridge, Manhattan to Brooklyn: the deck profile climbs and descends. The ground-height baseline illustrates why terrain alone cannot describe a bridge.",
            "A street journey beneath the High Line stays on the street network. An overhead crossing does not create a transfer.",
            "Stair avoidance also rejects explicit wheelchair=no restrictions. Missing width, slope, closures, and lift status remain unknown.",
        ]
        for index, description in enumerate(descriptions, start=1):
            page.locator("#pane-plan").evaluate("element => element.scrollTop = 0")
            with page.expect_response(
                lambda item: (
                    item.url.endswith("/api/compare") and item.request.method == "POST"
                )
            ) as pending:
                page.locator("#scenario-buttons button").nth(index).click()
            route_response = pending.value
            assert route_response.status == 200, route_response.text()
            comparison = route_response.json()
            page.wait_for_function(
                "!document.getElementById('btn-compare-action').disabled"
            )
            page.wait_for_timeout(500)
            route = comparison["elevation_aware"]
            if index == 1:
                assert any(
                    segment["type"] in {"stairs", "ramp", "elevator"}
                    for segment in route["segments"]
                )
                assert any(
                    "level_change" in cue["cue_type"]
                    for cue in route["navigation_cues"]
                )
                cue_index = next(
                    index
                    for index, cue in enumerate(route["navigation_cues"])
                    if "level_change" in cue["cue_type"]
                )
                page.locator("#cues-list > div").nth(
                    cue_index
                ).scroll_into_view_if_needed()
            elif index == 2:
                assert (
                    max(point["elevation"] for point in route["elevation_profile"])
                    >= 35
                )
            elif index == 3:
                assert all(point["layer"] == 0 for point in route["elevation_profile"])
            else:
                assert all(segment["type"] != "stairs" for segment in route["segments"])
            caption(description, 8)

        # Verify remote OSM/geocoding text cannot become executable HTML.
        injection_check = page.evaluate("""() => {
            window.jauntInjectionRan = false;
            const attack = '<img src=x onerror="window.jauntInjectionRan=true">';
            renderSegmentsTable([{type:'street',name:attack,distance:1,ascent:0}]);
            renderNavigationCues([{instruction:attack,cue_type:'depart',distance_to_next:0}]);
            const result = {images:document.querySelectorAll('#segments-table-body img, #cues-list img').length,executed:window.jauntInjectionRan};
            renderComparison(currentComparison);
            return result;
        }""")
        assert injection_check == {"images": 0, "executed": False}
        assert not errors, errors
        caption(
            "Routes use frozen genuine OSM extracts. Heights are illustrative, endpoint snaps are unverified, and ambiguous or missing access cannot be treated as a safe connection.",
            7,
        )
        video = page.video
        context.close()
        if video:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(video.path(), args.output)
        browser.close()
        print(
            json.dumps(
                {
                    "browser_errors": errors,
                    "scenarios_checked": len(scenarios),
                    "offline": args.offline,
                    "recording": None if args.validate_only else str(args.output),
                }
            )
        )


if __name__ == "__main__":
    main()
