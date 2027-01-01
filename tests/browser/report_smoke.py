"""Verify offline filters and produce a genuine screenshot of the demo report."""

from pathlib import Path

from playwright.sync_api import expect, sync_playwright


with sync_playwright() as runtime:
    browser = runtime.chromium.launch()
    page = browser.new_page(
        viewport={"width": 1440, "height": 1100}, device_scale_factor=1, color_scheme="light"
    )
    requests, errors = [], []
    page.on("request", lambda request: requests.append(request.url))
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto((Path.cwd() / "docs/demo.html").as_uri())
    expect(page.get_by_role("heading", name="Django Deploy Doctor")).to_be_visible()
    expect(page.locator("#visible-count")).to_contain_text(" of ")
    expect(page.get_by_text("DJD101", exact=True)).to_be_visible()
    Path("artifacts").mkdir(exist_ok=True)
    # First two columns must not split short rule IDs at the desktop viewport.
    assert page.locator("#findings tr td:nth-child(2)").first.evaluate(
        "(cell) => getComputedStyle(cell).whiteSpace"
    ) == "nowrap"
    page.screenshot(path="artifacts/doctor-report.png", full_page=False, animations="disabled")
    page.get_by_label("Severity").select_option("error")
    expect(page.get_by_text("DJD101", exact=True)).to_be_visible()
    expect(page.get_by_text("DJD107", exact=True)).not_to_be_visible()
    page.get_by_label("Search findings").fill("no matching finding")
    expect(page.get_by_text("No findings match the selected filters.")).to_be_visible()
    assert not errors, errors
    assert not any(url.startswith(("http://", "https://")) for url in requests), requests
    page.goto((Path.cwd() / "docs/index.html").as_uri())
    expect(page.get_by_role("heading", name="Find deployment mistakes before they ship.")).to_be_visible()
    page.get_by_text("DJD102 · Wildcard hosts", exact=True).click()
    expect(page.get_by_text("specify the actual deployed hostnames; check proxy behavior.")).to_be_visible()
    page.screenshot(path="artifacts/doctor-landing.png", full_page=True, animations="disabled")
    page.get_by_role("link", name="Open interactive report").click()
    expect(page.get_by_role("heading", name="Django Deploy Doctor")).to_be_visible()
    assert not errors, errors
    assert not any(url.startswith(("http://", "https://")) for url in requests), requests
    browser.close()
