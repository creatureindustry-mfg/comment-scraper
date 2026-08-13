"""
Instagram comment scraper — public posts only, no login.

Instagram gates most comment data behind a login wall, especially for
automated browsers. This scraper does two things opportunistically:
  1. Intercepts any public GraphQL/API JSON responses that carry comment
     edges (still served for some public posts before the wall kicks in).
  2. Falls back to reading whatever comment text is already rendered in the
     DOM before/instead of the login prompt.

Coverage will be inconsistent — many posts will return few or zero comments
without an authenticated session. That's an Instagram platform limitation,
not a bug in this script.
"""

from playwright.sync_api import sync_playwright

COMMENT_ENDPOINT_HINTS = ("/graphql/query", "/api/v1/media")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def _find_comment_nodes(obj, out):
    if isinstance(obj, dict):
        for key in ("edge_media_to_parent_comment", "edge_media_to_comment"):
            block = obj.get(key)
            if isinstance(block, dict):
                for edge in block.get("edges", []) or []:
                    node = edge.get("node")
                    if node:
                        out.append(node)
        # Newer private API shape: {"comments": [...]}
        comments_list = obj.get("comments")
        if isinstance(comments_list, list):
            for node in comments_list:
                if isinstance(node, dict) and "text" in node:
                    out.append(node)
        for v in obj.values():
            _find_comment_nodes(v, out)
    elif isinstance(obj, list):
        for item in obj:
            _find_comment_nodes(item, out)


def _parse_node(node):
    owner = node.get("owner", {}) or node.get("user", {}) or {}
    comment_id = str(node.get("id") or node.get("pk") or "")
    text = node.get("text", "")
    liked = node.get("edge_liked_by") or {}
    likes = liked.get("count") if isinstance(liked, dict) else node.get("comment_like_count")
    return {
        "comment_id": comment_id,
        "author": owner.get("username", ""),
        "text": text,
        "published": str(node.get("created_at", "")),
        "likes": str(likes) if likes is not None else "",
        "reply_count": str(node.get("child_comment_count", "")),
        "is_reply": False,
    }


def scrape_instagram(post_url, max_comments=300, headless=True, max_idle_scrolls=6):
    comments = {}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=headless)
        context = browser.new_context(user_agent=USER_AGENT)
        page = context.new_page()

        def on_response(response):
            if not any(h in response.url for h in COMMENT_ENDPOINT_HINTS):
                return
            try:
                data = response.json()
            except Exception:
                return
            found = []
            _find_comment_nodes(data, found)
            for node in found:
                parsed = _parse_node(node)
                cid = parsed["comment_id"] or (parsed["author"] + parsed["text"][:40])
                if cid and cid not in comments:
                    comments[cid] = parsed

        page.on("response", on_response)

        page.goto(post_url, wait_until="domcontentloaded", timeout=45000)

        for label in ("Decline optional cookies", "Allow all cookies", "Only allow essential cookies"):
            try:
                page.locator(f"button:has-text('{label}')").first.click(timeout=2500)
                break
            except Exception:
                continue

        page.wait_for_timeout(2500)

        idle_scrolls = 0
        last_count = -1
        while len(comments) < max_comments and idle_scrolls < max_idle_scrolls:
            page.mouse.wheel(0, 1800)
            page.wait_for_timeout(1200)

            if len(comments) == last_count:
                idle_scrolls += 1
            else:
                idle_scrolls = 0
            last_count = len(comments)

        # DOM fallback for whatever is server-rendered without login.
        if not comments:
            try:
                nodes = page.locator("ul ul li").all()
                for n in nodes[:max_comments]:
                    text = n.inner_text(timeout=500).strip()
                    if not text or "\n" not in text:
                        continue
                    lines = [ln for ln in text.split("\n") if ln.strip()]
                    if len(lines) < 2:
                        continue
                    author, body = lines[0], " ".join(lines[1:2])
                    cid = author + body[:40]
                    comments[cid] = {
                        "comment_id": "",
                        "author": author,
                        "text": body,
                        "published": "",
                        "likes": "",
                        "reply_count": "",
                        "is_reply": False,
                    }
            except Exception:
                pass

        browser.close()

    return list(comments.values())[:max_comments]
