"""
YouTube comment scraper — no official API key required.

Drives a real headless browser to the video page and reads the same
"innertube" JSON responses (/youtubei/v1/next) that YouTube's own frontend
receives when a user scrolls to load more comments.
"""

from playwright.sync_api import sync_playwright

COMMENT_ENDPOINT_HINT = "/youtubei/v1/next"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def _find_comment_payloads(obj, out):
    if isinstance(obj, dict):
        payload = obj.get("commentEntityPayload")
        if payload:
            out.append(payload)
        for v in obj.values():
            _find_comment_payloads(v, out)
    elif isinstance(obj, list):
        for item in obj:
            _find_comment_payloads(item, out)


def _parse_comment(payload):
    props = payload.get("properties", {}) or {}
    author = payload.get("author", {}) or {}
    toolbar = payload.get("toolbar", {}) or {}
    content = props.get("content", {}) or {}
    return {
        "comment_id": props.get("commentId", ""),
        "author": author.get("displayName", ""),
        "text": content.get("content", ""),
        "published": props.get("publishedTime", ""),
        "likes": toolbar.get("likeCountA11y", "") or toolbar.get("likeCountLiked", ""),
        "reply_count": str(toolbar.get("replyCount", "")),
        "is_reply": bool(props.get("replyLevel", 0)),
    }


def scrape_youtube(video_url, max_comments=300, headless=True, max_idle_scrolls=8):
    comments = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(user_agent=USER_AGENT)
        page = context.new_page()

        def on_response(response):
            if COMMENT_ENDPOINT_HINT not in response.url:
                return
            try:
                data = response.json()
            except Exception:
                return
            found = []
            _find_comment_payloads(data, found)
            for payload in found:
                parsed = _parse_comment(payload)
                cid = parsed["comment_id"]
                if cid and cid not in comments:
                    comments[cid] = parsed

        page.on("response", on_response)

        page.goto(video_url, wait_until="domcontentloaded", timeout=45000)

        try:
            page.locator("button:has-text('Reject all')").first.click(timeout=3000)
        except Exception:
            pass

        page.mouse.wheel(0, 800)
        page.wait_for_timeout(1500)
        try:
            page.locator("ytd-comments").scroll_into_view_if_needed(timeout=5000)
        except Exception:
            pass
        page.wait_for_timeout(1500)

        idle_scrolls = 0
        last_count = -1
        while len(comments) < max_comments and idle_scrolls < max_idle_scrolls:
            page.mouse.wheel(0, 2500)
            page.wait_for_timeout(1200)

            if len(comments) == last_count:
                idle_scrolls += 1
            else:
                idle_scrolls = 0
            last_count = len(comments)

        browser.close()

    return list(comments.values())[:max_comments]
