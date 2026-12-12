"""Chromium setup shared by the long-running backfills."""

import asyncio
import os

import nodriver as uc


async def new_browser():
    browser = await asyncio.wait_for(uc.start(
        browser_executable_path=os.environ.get("UFC_CHROME_PATH", "/usr/bin/chromium"),
        headless=False,
        browser_args=["--no-sandbox", "--disable-dev-shm-usage"],
    ), timeout=30)
    try:
        tab = await asyncio.wait_for(browser.get("about:blank"), timeout=30)
        return browser, tab
    except BaseException:
        browser.stop()
        raise
