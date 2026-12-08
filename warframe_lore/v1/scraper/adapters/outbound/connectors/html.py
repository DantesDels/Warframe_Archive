"""Generic HTML crawl connector with Markdown sections and noise filtering."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from ....collect.crawl_filter import (
    allow_child_crawl,
    crawl_url_priority,
    infer_path_prefix,
    matches_topic_tags,
)
from ....collect.dom_clean import html_language
from ....collect.html_extract import extract_links, html_title, markdown_to_text
from ....collect.http import browser_headers
from ....collect.language import detect_language
from ....collect.wikitext import split_sections
from ....observability.progress import current_reporter, stop_requested
from ....ports.outbound.sources import CollectedPage, ConnectorContext


class HtmlConnector:
    name = "html"
    kinds = ("website", "api", "wiki")

    def can_handle(self, _source: dict[str, Any], _ctx: ConnectorContext) -> bool:
        return True

    def collect(
        self, source: dict[str, Any], ctx: ConnectorContext
    ) -> list[CollectedPage]:
        url = str(source.get("location", "")).strip()
        prefix = infer_path_prefix(url, str(source.get("path_prefix") or ""))
        excludes = tuple(str(x) for x in (source.get("exclude_paths") or ()))
        prios = tuple(str(x) for x in (source.get("priority_paths") or ()))
        cfg = source.get("config")
        raw_sel = cfg.get("contentSelector") if isinstance(cfg, dict) else ""
        return collect_html(
            url, ctx, path_prefix=prefix, extra_excludes=excludes,
            priority_paths=prios, content_selector=str(raw_sel or "").strip(),
        )


def collect_html(
    url: str, ctx: ConnectorContext, *, path_prefix: str = "",
    extra_excludes: tuple[str, ...] = (), priority_paths: tuple[str, ...] = (),
    content_selector: str = "",
) -> list[CollectedPage]:
    lim = ctx.limits
    max_p = max(1, int(lim.get("max_pages_per_source", 1)))
    max_d = max(0, int(lim.get("max_depth", 0)))
    same_host = bool(lim.get("same_host_only", True))
    use_cache = bool(lim.get("use_cache", True))
    prefix = path_prefix or infer_path_prefix(url)
    tags = [str(t).strip() for t in (lim.get("topic_tags") or []) if str(t).strip()]
    lim_p = [str(p) for p in (lim.get("priority_paths") or ())]
    prios = [*tags, *priority_paths, *lim_p]
    queue, seen, pages, reporter = [(url, 0)], set(), [], current_reporter(lim)
    ok_kw: dict[str, Any] = {"prefix": prefix, "extra_excludes": extra_excludes}
    while queue and len(pages) < max_p:
        if stop_requested(lim):
            reporter.skip("Crawl interrompu", url)
            break
        current, depth = queue.pop(0)
        if (norm := current.rstrip("/")) in seen:
            continue
        seen.add(norm)
        resp, err = _fetch_html(ctx, current, use_cache)
        if resp is None:
            if depth == 0 and not pages and err is not None:
                raise err
            if err is not None:
                reporter.skip(f"Erreur HTTP ({type(err).__name__})", current)
            continue
        final_url = str(getattr(resp, "url", "") or current)
        if depth > 0 and not allow_child_crawl(final_url, url, lim, **ok_kw):
            continue
        page, html_body = _build_page(resp, content_selector=content_selector)
        p_url, p_t = page.url, page.title
        if depth > 0 and not allow_child_crawl(p_url, url, lim, title=p_t, **ok_kw):
            continue
        if depth == 0 or matches_topic_tags(tags, p_url, p_t, page.content[:2000]):
            pages.append(page)
            reporter.page(len(pages), max_p, str(resp.url))
        if depth < max_d and html_body:
            found = extract_links(html_body, str(resp.url), same_host=same_host)
            links = [
                u for u in found
                if u.rstrip("/") not in seen and allow_child_crawl(u, url, lim, **ok_kw)
            ]
            if links:
                queue.extend((lnk, depth + 1) for lnk in links)
                queue.sort(key=lambda it: (-crawl_url_priority(it[0], prios), it[1]))
    return pages


def _fetch_html(
    ctx: ConnectorContext, url: str, use_cache: bool
) -> tuple[Any | None, Exception | None]:
    try:
        return ctx.client.get(url, headers=browser_headers(), use_cache=use_cache), None
    except InterruptedError:
        raise
    except Exception as exc:  # noqa: BLE001
        return None, exc


def _build_page(resp: Any, *, content_selector: str = "") -> tuple[CollectedPage, str]:
    ctype = str(getattr(resp, "content_type", "") or "").lower()
    raw, r_url = bytes(getattr(resp, "content", b"")), str(getattr(resp, "url", ""))
    body = raw.decode(getattr(resp, "encoding", None) or "utf-8", errors="replace")
    cached = bool(getattr(resp, "from_cache", False))
    if "html" not in ctype and "<html" not in body.lower():
        name = Path(urlparse(r_url).path).name or urlparse(r_url).netloc
        return CollectedPage(name, r_url, body, cached, raw, ctype), ""
    title = html_title(body) or urlparse(r_url).netloc
    md = _extract_markdown(body, content_selector)
    meta = {
        "language": detect_language(r_url, md, html_language(body)),
        "content_markdown": md, "sections": split_sections(title, md),
        "page_title": title, "page_url": r_url,
    }
    return CollectedPage(title, r_url, md, cached, raw, ctype, meta), body


def _extract_markdown(html_body: str, selector: str) -> str:
    if not selector:
        return markdown_to_text(html_body)
    from ....self_heal.sandbox import extract_with_selector

    return extract_with_selector(html_body, selector) or markdown_to_text(html_body)
