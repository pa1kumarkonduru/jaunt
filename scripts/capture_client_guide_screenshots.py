#!/usr/bin/env python3
"""Capture JAUNT client-guide screenshots from the live dashboard."""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "docs" / "client-guide"
GPX_AMK = ROOT / "data" / "real" / "2026-11-24-ang-mo-kio-walk.gpx"
GPX_AMK_PARTIAL = ROOT / "data" / "real" / "2026-11-25-amk-counterclockwise-partial.gpx"
URL = "http://localhost:5173/"


def wait_idle(page, ms: int = 600) -> None:
    page.wait_for_timeout(ms)


def wait_network_ready(page) -> None:
    page.wait_for_function(
        "() => !document.querySelector('.network-loading')",
        timeout=60000,
    )


def wait_match_result(page) -> None:
    page.get_by_role("region", name="Match result").wait_for(timeout=90000)
    wait_idle(page, 900)


def reset_workspace(page) -> None:
    btn = page.locator("button.quiet", has_text="Reset workspace")
    if btn.count():
        btn.click()
        wait_idle(page, 400)


def select_by_label(page, label: str, value: str) -> None:
    page.locator(f'label:has-text("{label}") select').select_option(value)
    wait_idle(page, 250)


def load_scenario(page, scenario_id: str) -> None:
    reset_workspace(page)
    select_by_label(page, "Scenario", scenario_id)
    page.get_by_role("button", name="Load scenario").click()
    page.wait_for_selector(".notice.synthetic, .source-status strong:has-text('Synthetic')", timeout=30000)
    wait_network_ready(page)
    wait_idle(page, 700)


def run_matching(page, algorithm: str | None = None) -> None:
    if algorithm:
        select_by_label(page, "Algorithm", algorithm)
    page.get_by_role("button", name="Run matching").click()
    wait_match_result(page)


def set_tiles(page, enabled: bool) -> None:
    checkbox = page.locator('label.tiles input[type="checkbox"]')
    checked = checkbox.is_checked()
    if checked != enabled:
        checkbox.click()
        wait_idle(page, 800)


def upload_gpx(page, path: Path) -> None:
    reset_workspace(page)
    page.locator('input[type="file"][accept*=".gpx"]').set_input_files(str(path))
    page.wait_for_selector(".notice:has-text('REAL UPLOAD')", timeout=60000)
    wait_network_ready(page)
    wait_idle(page, 900)


def shot(page, out: Path, name: str) -> Path:
    target = out / name
    page.screenshot(path=str(target), full_page=True)
    print(f"wrote {target}")
    return target


def capture(out: Path) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    written: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            viewport={"width": 1440, "height": 960},
            device_scale_factor=1.5,
        )
        page = context.new_page()
        page.goto(URL, wait_until="networkidle")
        wait_network_ready(page)
        wait_idle(page, 800)

        # 00 overview / empty workspace with algorithm labels visible
        written.append(shot(page, out, "case-00-overview.png").name)

        # 01 zig-zag with HMM (guide case) + note default is nearest elsewhere
        load_scenario(page, "zigzag-noise")
        set_tiles(page, True)
        run_matching(page, "hmm")
        written.append(shot(page, out, "case-01-zigzag-hmm.png").name)

        # 01b same scenario with product default nearest
        run_matching(page, "nearest")
        written.append(shot(page, out, "case-01b-zigzag-nearest-default.png").name)

        # 02 real GPX upload (AMK walk)
        upload_gpx(page, GPX_AMK)
        written.append(shot(page, out, "case-02-real-gpx-upload.png").name)
        run_matching(page, "nearest")
        written.append(shot(page, out, "case-02b-real-gpx-matched-nearest.png").name)

        # 03 low confidence / incorrect-looking — annotated AMK partial + HMM
        upload_gpx(page, GPX_AMK_PARTIAL)
        run_matching(page, "hmm")
        written.append(shot(page, out, "case-03-low-confidence-amk-hmm.png").name)

        # 04 matching modes — zigzag nearest / hmm / hmm_uncertain side-by-side series
        load_scenario(page, "parallel-jump")
        run_matching(page, "nearest")
        written.append(shot(page, out, "case-04a-mode-nearest.png").name)
        run_matching(page, "hmm")
        written.append(shot(page, out, "case-04b-mode-hmm.png").name)
        run_matching(page, "hmm_uncertain")
        written.append(shot(page, out, "case-04c-mode-hmm-uncertain.png").name)

        # 05 online vs offline tiles
        load_scenario(page, "zigzag-noise")
        run_matching(page, "hmm")
        set_tiles(page, True)
        wait_idle(page, 1000)
        written.append(shot(page, out, "case-05a-online-tiles.png").name)
        set_tiles(page, False)
        wait_idle(page, 1000)
        written.append(shot(page, out, "case-05b-offline-tiles.png").name)

        # 06 coverage warning — AMK file on manhattan region
        upload_gpx(page, GPX_AMK)
        select_by_label(page, "OSM region", "manhattan")
        page.wait_for_selector(".coverage-warning", timeout=60000)
        wait_idle(page, 800)
        written.append(shot(page, out, "case-06-coverage-warning.png").name)

        # Edge demos — noisy-walk first (catalog baseline), then harder synthetics
        load_scenario(page, "noisy-walk")
        set_tiles(page, True)
        run_matching(page, "nearest")
        written.append(shot(page, out, "case-12-edge-noisy-walk-nearest.png").name)
        run_matching(page, "hmm")
        written.append(shot(page, out, "case-12b-edge-noisy-walk-hmm.png").name)

        for scenario_id, filename in [
            ("missing-gps", "case-07-edge-missing-gps.png"),
            ("u-turn", "case-08-edge-u-turn.png"),
            ("inaccurate", "case-09-edge-inaccurate.png"),
            ("off-network", "case-10-edge-off-network.png"),
            ("manhattan-parallel-jump", "case-11-edge-manhattan-parallel-jump.png"),
        ]:
            load_scenario(page, scenario_id)
            set_tiles(page, True)
            # Prefer nearest default for edge honesty; hmm for continuous view on u-turn
            algo = "hmm" if scenario_id in ("u-turn", "missing-gps") else "nearest"
            try:
                run_matching(page, algo)
            except PlaywrightTimeout:
                # still capture whatever is on screen
                wait_idle(page, 500)
            written.append(shot(page, out, filename).name)

        browser.close()

    manifest = out / "SCREENSHOTS.txt"
    manifest.write_text(
        "\n".join(
            [
                f"Captured {time.strftime('%Y-%m-%d %H:%M:%S %Z')}",
                f"URL={URL}",
                *written,
                "",
            ]
        ),
        encoding="utf-8",
    )
    print(f"manifest {manifest}")
    return written


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    names = capture(args.out)
    print(f"captured {len(names)} screenshots -> {args.out}")


if __name__ == "__main__":
    main()
