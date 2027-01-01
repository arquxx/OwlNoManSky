"""Pure-stdlib Nexus Mods API client for No Man's Sky (REST v1 + GraphQL v2 + streaming download)."""

from __future__ import annotations

import datetime as _dt
import json
import math
import re
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import quote, unquote, urlsplit, urlunsplit

from . import __version__, net
from .i18n import tr
from .logger import emit, emit_exception
from .net import USER_AGENT, NetCancelled, NetError

GAME_DOMAIN = "nomanssky"
GAME_ID = "1634"  # Verified live via Nexus GraphQL v2

BASE_URL = "https://api.nexusmods.com/v1"
GRAPHQL_URL = "https://api.nexusmods.com/v2/graphql"
APP_HEADERS = {"User-Agent": USER_AGENT, "Application-Name": "OwlNoManSky", "Application-Version": __version__}

_MOD_URL_RE = re.compile(r"nexusmods\.com/([^/]+)/mods/(\d+)", re.IGNORECASE)
_DIRECT_MOD_ID_RE = re.compile(r"#?(\d+)")
_GAME_IDS: dict[str, str] = {GAME_DOMAIN: GAME_ID}

SORT_OPTIONS: dict[str, tuple[str, str]] = {
    "Most Endorsed": ("endorsements", "DESC"),
    "Most Downloaded": ("downloads", "DESC"),
    "Unique Downloads": ("uniqueDownloads", "DESC"),
    "Recently Updated": ("updatedAt", "DESC"),
    "Newest Uploads": ("createdAt", "DESC"),
    "Name (A-Z)": ("name", "ASC"),
    "Largest Size": ("size", "DESC"),
    "Smallest Size": ("size", "ASC"),
}

LOCAL_SORT_OPTIONS: tuple[str, ...] = (
    "Momentum (Rising)",
    "Endorsements / Month",
    "Endorsement Ratio %",
)

NEXUS_PAGE_LIMIT = 80
STALE_CUTOFF_DAYS = 730

_MOD_MANAGER_RE = re.compile(
    r"\bmod[\s_-]*(?:manager|organi[sz]er)\b|\bmo2\b|\bvortex\s+(?:extension|plugin|support)\b", re.IGNORECASE
)

_GAME_ID_QUERY = """
query ResolveGameId($domain: String!) {
  game(domainName: $domain) { id }
}
"""

_BROWSE_QUERY = """
query BrowseMods($filter: ModsFilter, $sort: [ModsSort!], $offset: Int, $count: Int, $facets: ModsFacet) {
  mods(filter: $filter, sort: $sort, offset: $offset, count: $count, facets: $facets) {
    totalCount
    facetsData
    nodes {
      modId
      name
      author
      version
      downloads
      endorsements
      fileSize
      createdAt
      updatedAt
      adultContent
      summary
      thumbnailUrl
      modCategory { name }
    }
  }
}
"""

_COLLECTIONS_QUERY = """
query BrowseCollections($filter: CollectionsSearchFilter, $sort: [CollectionsSearchSort!], $offset: Int, $count: Int) {
  collectionsV2(filter: $filter, sort: $sort, offset: $offset, count: $count) {
    totalCount
    nodes {
      id
      slug
      name
      summary
      adultContent
      endorsements
      totalDownloads
      tileImage { url }
      user { name }
      latestPublishedRevision { revisionNumber modCount fileSize updatedAt }
      category { name }
    }
  }
}
"""


class NexusAPIError(NetError):
    pass


def is_mod_manager_mod(name: str = "") -> bool:
    if "owlnomanssky" in name.casefold().replace(" ", "") or "owlmanager" in name.casefold().replace(" ", ""):
        return False
    return bool(_MOD_MANAGER_RE.search(name))


def _parse_iso_dt(raw: str) -> _dt.datetime | None:
    if not raw:
        return None
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = _dt.datetime.fromisoformat(text)
    except ValueError:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=_dt.timezone.utc)


def compute_mod_standing(
    *,
    endorsements: int,
    downloads: int,
    created_at: str,
    updated_at: str,
    now: _dt.datetime | None = None,
) -> tuple[str, float, float, float, int, int]:
    ref = now or _dt.datetime.now(_dt.timezone.utc)
    created_dt = _parse_iso_dt(created_at) or ref
    updated_dt = _parse_iso_dt(updated_at) or created_dt
    age_days = max(1, (ref - created_dt).days)
    days_since_update = max(0, (ref - updated_dt).days)
    age_months = max(age_days / 30.4375, 0.25)
    endorse_per_month = endorsements / age_months
    endorse_ratio_pct = (endorsements / max(downloads, 1)) * 100.0
    recency_w = 0.12 + 0.88 * math.exp(-days_since_update / 300.0)
    momentum = (
        math.log1p(max(0.0, endorse_per_month)) * 22.0
        + min(endorse_ratio_pct, 12.0) * 6.5
        + min(math.log10(max(endorsements, 1)) * 5.0, 20.0)
    ) * recency_w
    if endorsements >= 1000 and days_since_update <= 180:
        tier = "Active Giant"
    elif endorsements >= 1000 and age_days >= 365:
        tier = "Classic Giant"
    elif days_since_update <= 120 and (endorse_per_month >= 15.0 or (endorse_ratio_pct >= 3.0 and endorsements >= 20)):
        tier = "Rising Star"
    elif 15 <= endorsements < 600 and endorse_ratio_pct >= 3.5 and days_since_update <= 240:
        tier = "Hidden Gem"
    elif days_since_update <= 120:
        tier = "Active"
    elif days_since_update >= STALE_CUTOFF_DAYS:
        tier = "Stale"
    elif age_days >= 365 and endorsements >= 150:
        tier = "Established"
    else:
        tier = "Niche"
    return tier, endorse_per_month, endorse_ratio_pct, momentum, age_days, days_since_update


@dataclass
class ModSummary:
    mod_id: int
    name: str
    author: str
    version: str
    category: str
    downloads: int
    endorsements: int
    file_size_kb: int
    created_at: str
    updated_at: str
    adult_content: bool
    summary: str
    tier: str = "Niche"
    endorse_per_month: float = 0.0
    endorse_ratio_pct: float = 0.0
    momentum_score: float = 0.0
    age_days: int = 0
    days_since_update: int = 0
    thumbnail_url: str = ""
    is_mod_manager: bool = False

    @property
    def display_size(self) -> str:
        return f"{self.file_size_kb / 1024:.1f} MB" if self.file_size_kb >= 1024 else f"{self.file_size_kb} KB"

    @property
    def updated_date(self) -> str:
        return self.updated_at[:10] if self.updated_at else ""


@dataclass
class BrowseResult:
    total_count: int
    items: list[ModSummary]
    categories: dict[str, int]


@dataclass
class CollectionSummary:
    collection_id: int
    slug: str
    name: str
    author: str
    summary: str
    category: str
    endorsements: int
    downloads: int
    adult_content: bool
    mod_count: int
    revision_number: int
    updated_at: str
    file_size_kb: int = 0
    thumbnail_url: str = ""


@dataclass
class ModFileInfo:
    file_id: int
    name: str
    version: str
    category_name: str
    size_kb: int
    file_name: str
    uploaded_timestamp: int

    @property
    def display_size(self) -> str:
        return f"{self.size_kb / 1024:.1f} MB" if self.size_kb >= 1024 else f"{self.size_kb} KB"


def parse_mod_input(raw: str, default_game: str = GAME_DOMAIN) -> tuple[str, int]:
    text = raw.strip()
    if not text:
        raise ValueError(tr("Enter a Nexus mod ID or URL."))
    match = _MOD_URL_RE.search(text)
    if match:
        return match.group(1).lower(), int(match.group(2))
    m_id = _DIRECT_MOD_ID_RE.fullmatch(text)
    if m_id:
        return default_game.lower(), int(m_id.group(1))
    raise ValueError(tr("Could not parse mod ID or Nexus URL from: {raw}", raw=repr(raw)))


def _nexus_error(exc: NetError) -> NetError:
    if isinstance(exc, (NexusAPIError, NetCancelled)):
        return exc
    text = str(exc)
    if exc.status is not None:
        hints = {
            401: tr("Invalid or revoked API key — check NEXUS_API_KEY or Settings."),
            403: tr("Access denied — direct download links require Nexus Mods Premium."),
            404: tr("Mod or file not found on Nexus Mods."),
            429: tr("Rate limit hit — wait a moment before retrying."),
        }
        reason = next((s.phrase for s in HTTPStatus if s == exc.status), "")
        detail = hints.get(exc.status) or exc.body.decode("utf-8", errors="replace").strip()[:160]
        text = " — ".join(filter(None, [tr("HTTP {code} ({reason})", code=exc.status, reason=reason), detail]))
    return NexusAPIError(text, exc.kind, status=exc.status, body=exc.body, retry_after=exc.retry_after)


def _request_json(url: str, api_key: str) -> Any:
    key = api_key.strip()
    if not key:
        raise NexusAPIError(tr("No Nexus API key configured. Set NEXUS_API_KEY or configure it in Settings."))
    try:
        return net.request(url, headers={"apikey": key, "accept": "application/json", **APP_HEADERS}).json()
    except NetError as exc:
        raise _nexus_error(exc) from exc


def _request_graphql(query: str, variables: dict[str, Any], api_key: str = "") -> dict[str, Any]:
    headers = {"Content-Type": "application/json", "accept": "application/json", **APP_HEADERS}
    if api_key.strip():
        headers["apikey"] = api_key.strip()
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    try:
        data = net.request(GRAPHQL_URL, method="POST", headers=headers, body=payload, attempts=3).json()
    except NetError as exc:
        raise _nexus_error(exc) from exc
    if not isinstance(data, dict):
        raise NexusAPIError(tr("Unexpected GraphQL response format."))
    if data.get("errors"):
        msg = "; ".join(str(e.get("message", e)) for e in data["errors"][:3])
        raise NexusAPIError(tr("GraphQL error: {msg}", msg=msg))
    return data.get("data") or {}


def validate_user(api_key: str) -> dict[str, Any]:
    data = _request_json(f"{BASE_URL}/users/validate.json", api_key)
    if not isinstance(data, dict):
        raise NexusAPIError(tr("Unexpected response from /users/validate.json"))
    return data


def list_mod_files(api_key: str, mod_id: int, game: str = GAME_DOMAIN) -> list[ModFileInfo]:
    data = _request_json(f"{BASE_URL}/games/{game}/mods/{mod_id}/files.json", api_key)
    raw_files = data.get("files", []) if isinstance(data, dict) else []
    results = [
        ModFileInfo(
            file_id=int(item["file_id"]),
            name=str(item.get("name", "")),
            version=str(item.get("version", "")),
            category_name=str(item.get("category_name") or ""),
            size_kb=int(item.get("size_kb") or item.get("size") or 0),
            file_name=str(item.get("file_name", "")),
            uploaded_timestamp=int(item.get("uploaded_timestamp") or 0),
        )
        for item in raw_files
        if isinstance(item, dict) and "file_id" in item
    ]
    results.sort(key=lambda f: f.uploaded_timestamp, reverse=True)
    return results


def get_download_url(api_key: str, mod_id: int, file_id: int, game: str = GAME_DOMAIN) -> str:
    mirrors = _request_json(f"{BASE_URL}/games/{game}/mods/{mod_id}/files/{file_id}/download_link.json", api_key)
    if not isinstance(mirrors, list) or not mirrors or not mirrors[0].get("URI"):
        raise NexusAPIError(tr("No direct download mirrors returned. Direct links require a Nexus Mods Premium account."))
    return str(mirrors[0]["URI"])


_ARCHIVE_EXTS = {".pak", ".zip", ".7z", ".rar"}


def _sanitize_download_url(url: str) -> str:
    parts = urlsplit(url.strip())
    return urlunsplit(
        (parts.scheme, parts.netloc, quote(parts.path, safe="/%:@!$&'()*+,;=-._~"), quote(parts.query, safe="=&?%:@!$'()*+,;/-._~"), parts.fragment)
    )


def _safe_filename(name: str, fallback: str) -> str:
    base = Path(name).name.strip().rstrip(". ")
    return re.sub(r'[<>:"/\\|?*]', "_", base) if base and base not in (".", "..") else fallback


def stream_download(
    url: str,
    dest_dir: Path,
    fallback_name: str,
    progress_cb: Optional[Callable[[int, int], None]] = None,
    timeout: float = 60.0,
) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    clean_url = _sanitize_download_url(url)
    url_name = Path(unquote(urlsplit(clean_url).path)).name
    target = dest_dir / _safe_filename(url_name, fallback_name)
    tmp = target.with_name(target.name + ".part")
    try:
        with net.open_stream(clean_url, timeout=timeout) as stream, tmp.open("wb") as fh:
            done = 0
            for chunk in stream:
                fh.write(chunk)
                done += len(chunk)
                if progress_cb is not None:
                    progress_cb(done, stream.size)
        if target.suffix.lower() not in _ARCHIVE_EXTS and Path(fallback_name).suffix.lower() in _ARCHIVE_EXTS:
            target = target.with_name(target.name + Path(fallback_name).suffix.lower())
        tmp.replace(target)
        emit("OK", f"Download complete: {target.name} ({done} B)")
        return target
    except (NetError, OSError) as exc:
        tmp.unlink(missing_ok=True)
        emit_exception(f"Download failed for {target.name}", exc)
        raise _nexus_error(exc) if isinstance(exc, NetError) else NexusAPIError(str(exc)) from exc


def _resolve_game_id(domain: str, api_key: str = "") -> str:
    norm = (domain or GAME_DOMAIN).strip().lower()
    if norm in _GAME_IDS:
        return _GAME_IDS[norm]
    data = _request_graphql(_GAME_ID_QUERY, {"domain": norm}, api_key=api_key)
    gid = str((data.get("game") or {}).get("id") or "").strip()
    if gid:
        _GAME_IDS[norm] = gid
    return gid


def browse_mods(
    *,
    game: str = GAME_DOMAIN,
    query: str = "",
    category: str = "",
    hide_adult: bool = False,
    hide_mod_managers: bool = True,
    sort_label: str = "Most Endorsed",
    offset: int = 0,
    count: int = 40,
    api_key: str = "",
) -> BrowseResult:
    target_game = (game or GAME_DOMAIN).strip().lower()
    text = query.strip()
    direct: tuple[str, int] | None = None
    if text:
        try:
            direct = parse_mod_input(text, target_game)
        except ValueError:
            direct = None

    if direct:
        gid = _resolve_game_id(direct[0], api_key=api_key)
        flt: dict[str, Any] = {
            "gameId": [{"value": gid, "op": "EQUALS"}],
            "modId": [{"value": str(direct[1]), "op": "EQUALS"}],
        }
    else:
        flt = {"gameDomainName": [{"value": target_game, "op": "EQUALS"}]}
        if text:
            flt.setdefault("filter", []).append(
                {
                    "op": "OR",
                    "name": [{"value": text, "op": "WILDCARD"}],
                    "nameStemmed": [{"value": text, "op": "EQUALS"}],
                    "author": [{"value": text, "op": "WILDCARD"}],
                }
            )
        if category and category != "All Categories":
            flt["categoryName"] = [{"value": category, "op": "EQUALS"}]
        if hide_adult:
            flt["adultContent"] = [{"value": False, "op": "EQUALS"}]

    field_name, direction = SORT_OPTIONS.get(sort_label, ("endorsements", "DESC"))
    variables = {
        "filter": flt,
        "sort": [{field_name: {"direction": direction}}],
        "offset": max(0, int(offset)),
        "count": max(1, min(NEXUS_PAGE_LIMIT, int(count))),
        "facets": {"categoryName": []},
    }
    data = _request_graphql(_BROWSE_QUERY, variables, api_key=api_key)
    mods_obj = data.get("mods") or {}
    nodes = mods_obj.get("nodes") or []
    items: list[ModSummary] = []
    for n in nodes:
        if not isinstance(n, dict):
            continue
        name = str(n.get("name") or "")
        is_mm = is_mod_manager_mod(name)
        if hide_mod_managers and is_mm and not direct:
            continue
        end = int(n.get("endorsements") or 0)
        dls = int(n.get("downloads") or 0)
        ca = str(n.get("createdAt") or "")
        ua = str(n.get("updatedAt") or "")
        tier, epm, ratio, mom, age, dsu = compute_mod_standing(
            endorsements=end, downloads=dls, created_at=ca, updated_at=ua
        )
        items.append(
            ModSummary(
                mod_id=int(n.get("modId") or 0),
                name=name,
                author=str(n.get("author") or ""),
                version=str(n.get("version") or ""),
                category=str((n.get("modCategory") or {}).get("name") or ""),
                downloads=dls,
                endorsements=end,
                file_size_kb=int(n.get("fileSize") or 0),
                created_at=ca,
                updated_at=ua,
                adult_content=bool(n.get("adultContent")),
                summary=str(n.get("summary") or "").strip(),
                tier=tier,
                endorse_per_month=epm,
                endorse_ratio_pct=ratio,
                momentum_score=mom,
                age_days=age,
                days_since_update=dsu,
                thumbnail_url=str(n.get("thumbnailUrl") or ""),
                is_mod_manager=is_mm,
            )
        )
    if sort_label == "Momentum (Rising)":
        items.sort(key=lambda m: m.momentum_score, reverse=True)
    elif sort_label == "Endorsements / Month":
        items.sort(key=lambda m: m.endorse_per_month, reverse=True)
    elif sort_label == "Endorsement Ratio %":
        items.sort(key=lambda m: m.endorse_ratio_pct, reverse=True)

    cats: dict[str, int] = {}
    facets = mods_obj.get("facetsData") or {}
    if isinstance(facets, dict):
        raw_c = facets.get("categoryName") or {}
        if isinstance(raw_c, dict):
            cats = {str(k): int(v) for k, v in raw_c.items() if isinstance(v, int)}
    return BrowseResult(total_count=int(mods_obj.get("totalCount") or len(items)), items=items, categories=cats)


def browse_collections(*, game: str = GAME_DOMAIN, count: int = 20, offset: int = 0, api_key: str = "") -> list[CollectionSummary]:
    variables = {
        "filter": {"gameDomain": [{"value": game, "op": "EQUALS"}]},
        "sort": [{"endorsements": {"direction": "DESC"}}],
        "offset": max(0, offset),
        "count": max(1, min(40, count)),
    }
    data = _request_graphql(_COLLECTIONS_QUERY, variables, api_key=api_key)
    nodes = ((data.get("collectionsV2") or {}).get("nodes")) or []
    out: list[CollectionSummary] = []
    for n in nodes:
        if not isinstance(n, dict):
            continue
        rev = n.get("latestPublishedRevision") or {}
        out.append(
            CollectionSummary(
                collection_id=int(n.get("id") or 0),
                slug=str(n.get("slug") or ""),
                name=str(n.get("name") or ""),
                author=str((n.get("user") or {}).get("name") or ""),
                summary=str(n.get("summary") or "").strip(),
                category=str((n.get("category") or {}).get("name") or ""),
                endorsements=int(n.get("endorsements") or 0),
                downloads=int(n.get("totalDownloads") or 0),
                adult_content=bool(n.get("adultContent")),
                mod_count=int(rev.get("modCount") or 0),
                revision_number=int(rev.get("revisionNumber") or 0),
                updated_at=str(rev.get("updatedAt") or ""),
                file_size_kb=int(rev.get("fileSize") or 0),
                thumbnail_url=str((n.get("tileImage") or {}).get("url") or ""),
            )
        )
    return out
