"""Fetching: plain HTTP first, a real browser only when the page needs one."""
import asyncio, functools, hashlib, ipaddress, json, os, re, socket, time
from dataclasses import dataclass, field
from http.cookiejar import CookieJar, DefaultCookiePolicy
from urllib.parse import urljoin, urlsplit

import httpcore
import httpx
from selectolax.lexbor import LexborHTMLParser as HTML

from extract import SHEET_END

UA = "agent-search-engine/1.0"
MAX_BYTES = 80_000_000
ALLOW_PRIVATE = os.environ.get("ALLOW_PRIVATE") == "1"  # local tests only


KEPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache", "pages")
BUSY = (429, 502, 503, 504)
KEEP, ROOM, LARGEST = 43200, 1_000_000_000, 20_000_000  # seconds, bytes in all, bytes a file


def kept(url):
    """A public document we downloaded in the last half day. None if there is none."""
    path = os.path.join(KEPT, hashlib.sha256(url.encode()).hexdigest())
    try:
        if time.time() - os.path.getmtime(path) < KEEP:
            with open(path, "rb") as f:
                head = json.loads(f.readline())
                return Page(head["url"], 200, head["ctype"], f.read(), css_partial=True)  # its stylesheets are not kept
    except (OSError, ValueError, KeyError):  # not there, or only half written
        pass
    return None


def may_keep(url, page):
    """Only what anyone can get: an address with a query or a name in it may carry somebody's key."""
    plain = all(not (p := urlsplit(u)).query and "@" not in p.netloc for u in (url, page.url))
    control = page.headers.get("cache-control", "").lower()
    return plain and page.status == 200 and len(page.body) <= LARGEST and not re.search(r"private|no-store|no-cache", control) and "authorization" not in page.headers.get("vary", "").lower()


def keep(url, page):
    """Best effort: a full disk must not cost us the page."""
    name = os.path.join(KEPT, f"{hashlib.sha256(url.encode()).hexdigest()}")
    temp = f"{name}.{os.getpid()}.{time.time_ns()}"
    try:
        os.makedirs(KEPT, mode=0o700, exist_ok=True)
        with open(temp, "wb") as f:
            f.write(json.dumps({"url": page.url, "ctype": page.ctype}).encode() + b"\n" + page.body)
        os.replace(temp, name)
        held = 0
        for when, size, path in sorted(((x.stat().st_mtime, x.stat().st_size, x.path) for x in os.scandir(KEPT)), reverse=True):  # newest first
            held += size
            if held > ROOM or time.time() - when > KEEP:
                os.remove(path)
    except OSError:
        try:
            os.remove(temp)
        except OSError:
            pass


class Blocked(Exception):
    pass


@dataclass
class Page:
    url: str
    status: int
    ctype: str
    body: bytes
    headers: dict = field(default_factory=dict)
    rendered: bool = False
    css: str = ""
    css_partial: bool = False  # a stylesheet is missing, so we cannot be sure what is visible
    doc: object = field(default=None, repr=False)  # a future with the parsed page: /find reads it, /inspect uses it again

    @property
    def is_pdf(self):
        return "pdf" in self.ctype or self.body[:5] == b"%PDF-"

    @property
    def is_html(self):
        return "html" in self.ctype or not self.is_pdf and self.body.lstrip()[:1] == b"<"

    @functools.cached_property
    def view(self):
        """The text a visitor sees, and whether the page asks for a password."""
        return visible_text(self.text), HTML(self.text).css_first("input[type=password]") is not None

    @functools.cached_property
    def text(self):
        m = re.search(r"charset=([\w-]+)", self.ctype)
        try:
            return self.body.decode(m[1] if m else "utf-8", "replace")
        except LookupError:
            return self.body.decode("utf-8", "replace")


async def public_ip(host):
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError):
        raise Blocked("Host does not resolve.")
    ips = [i[4][0] for i in infos]
    if not ALLOW_PRIVATE and any(not ipaddress.ip_address(ip.split("%")[0]).is_global for ip in ips):
        raise Blocked("Private network addresses are not allowed.")
    return next((ip for ip in ips if ":" not in ip), ips[0])


class PublicOnly(httpcore.AnyIOBackend):
    """Connect to the address that was checked, so DNS cannot change between the check and the connection."""

    async def connect_tcp(self, host, *args, **kw):
        return await super().connect_tcp(await public_ip(host), *args, **kw)


def origin(url):
    p = urlsplit(url)
    return p.scheme, (p.hostname or "").lower(), p.port or {"http": 80, "https": 443}.get(p.scheme)


def account_key(account):
    if not account:
        return ""
    return hashlib.sha256("\0".join(str(account.get(k) or "") for k in ("username", "password", "login_url", "cookie")).encode()).hexdigest()


def account_applies(url, account):
    """An account may only ever be sent to the origin it was supplied for."""
    return bool(account and account.get("login_url")) and origin(url) == origin(account["login_url"])


LOGIN_TEXT = re.compile(r"\b(sign|log) ?in (to|required|with|or)\b|\b(please|must|need to) (sign|log) ?in\b|\blogin required\b|\bmembers[- ]only\b", re.I)


def visible_text(html):
    tree = HTML(html)
    for n in tree.css("script,style,noscript,template"):
        n.decompose()
    return re.sub(r"\s+", " ", tree.body.text(separator=" ") if tree.body else "").strip()


def is_login_wall(page):
    if page.status == 401:
        return True
    if page.is_pdf or "html" not in page.ctype:
        return False
    text, has_password = page.view
    return len(text) < 1500 and (has_password or bool(LOGIN_TEXT.search(text)))


def own_frame(request, account):
    """The login goes with the first page load and with requests that the account's own site makes, not with a frame from elsewhere."""
    try:
        frame = request.frame
    except Exception:  # a request with no frame yet
        return False
    if request.is_navigation_request() and frame.parent_frame is None:
        return request.method == "GET"
    while frame:
        if not account_applies(frame.url, account):
            return False
        frame = frame.parent_frame
    return True


class Fetcher:
    def __init__(self):
        no_cookies = CookieJar(DefaultCookiePolicy(allowed_domains=[]))  # a shared jar would leak one account into the next
        self.client = httpx.AsyncClient(http2=True, cookies=no_cookies, trust_env=False, timeout=15, headers={"User-Agent": UA, "Accept-Language": "en"},
                                        limits=httpx.Limits(max_connections=40))
        self.client._transport._pool._network_backend = PublicOnly()
        self.cache, self.locks, self.sessions, self.sheets = {}, {}, {}, {}
        self.pw = self.browser = None
        self.browser_lock = asyncio.Lock()

    async def close(self):
        await self.client.aclose()
        if self.browser:
            await self.browser.close()
            await self.pw.stop()

    async def request(self, method, url, account=None, **kw):
        """Follow redirects by hand so every hop is checked and credentials never leave their host."""
        for _ in range(8):
            if origin(url)[0] not in ("http", "https") or not origin(url)[1]:
                raise Blocked("Only HTTP(S) URLs are supported.")
            headers = dict(kw.get("headers") or {})
            if account_applies(url, account):
                cookie = self.sessions.get(account_key(account)) or account.get("cookie")
                if cookie:
                    headers["Cookie"] = cookie
            async with self.client.stream(method, url, headers=headers, data=kw.get("data"), content=kw.get("content"), follow_redirects=False) as r:
                if account_applies(url, account) and r.headers.get_list("set-cookie"):
                    jar = dict(p.split("=", 1) for p in re.split(r";\s*", headers.get("Cookie", "")) if "=" in p)
                    jar.update({c.name: c.value for c in r.cookies.jar})
                    self.sessions[account_key(account)] = "; ".join(f"{k}={v}" for k, v in jar.items())
                if r.is_redirect:
                    target = urljoin(url, r.headers["location"])
                    # a form or request body never follows a redirect to another origin
                    if r.status_code in (301, 302, 303) or origin(target) != origin(url):
                        method, kw = "GET", {k: v for k, v in kw.items() if k not in ("data", "content")}
                    if origin(target) != origin(url):  # nor do headers a page's script may have set
                        kw["headers"] = {k: v for k, v in (kw.get("headers") or {}).items() if k.lower() in ("accept", "accept-language", "user-agent")}
                    url = target
                    continue
                body = bytearray()
                async for chunk in r.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        break
                return Page(url, r.status_code, r.headers.get("content-type", "").lower(), bytes(body), dict(r.headers))
        raise Blocked("Too many redirects.")

    async def get(self, url, account=None, render=True, listing=False):
        """`listing`: an index page that seldom changes. Like a PDF it is kept on disk for half a day, because some archives take 15 seconds to answer."""
        url = url.split("#")[0]
        if not account_applies(url, account):
            account = None
        key = (url, account_key(account), render)
        lock = self.locks.setdefault(key, asyncio.Lock())
        async with lock:
            if key not in self.cache:
                plain = self.cache.get((url, account_key(account), False)) if render else None
                plain = plain or (await asyncio.to_thread(kept, url) if account is None else None)
                page = plain if plain and not self.needs_browser(plain) else await self._get(url, account, render)
                if page.status >= 500 or page.status == 429:
                    return page
                if page is not plain and account is None and (listing or page.is_pdf) and may_keep(url, page):
                    await asyncio.to_thread(keep, url, page)
                if len(self.cache) > 150:
                    self.cache.pop(next(iter(self.cache)))
                self.cache[key] = page
            return self.cache[key]

    async def _get(self, url, account, render):
        accept = {"Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.8"}
        try:
            page = await self.request("GET", url, account, headers=accept)
        except httpx.TransportError as e:
            if isinstance(e, (httpx.TimeoutException, httpx.ConnectError)):  # asking again would only take as long, or find no host again
                raise
            page = None
        if not page or page.status in BUSY:  # a dropped connection, or many questions at once: ask again after a moment
            wait = page.headers.get("retry-after", "") if page else ""
            if not wait or re.fullmatch(r"[0-3]", wait):
                await asyncio.sleep(float(wait or 0.7))
                page = await self.request("GET", url, account, headers=accept)
        if account and is_login_wall(page) and account.get("username") and account.get("password"):
            if await self.login(account):
                page = await self.request("GET", url, account)
        if render and self.needs_browser(page):
            try:
                page = await self.render(page, account)
            except Exception as e:  # a failed render still leaves the plain page
                page.headers["x-render-error"] = type(e).__name__
        if page.is_html:
            page.css, page.css_partial = await self.styles(page, account)
        return page

    async def login(self, account):
        page = await self.request("GET", account["login_url"], account)
        form = next((f for f in HTML(page.text).css("form") if f.css_first("input[type=password]")), None)
        if not form:
            return False
        data = {}
        for i in form.css("input[name]"):
            kind = (i.attributes.get("type") or "text").lower()
            name = i.attributes["name"]
            if kind == "password":
                data[name] = account["password"]
            elif kind in ("text", "email"):
                data[name] = account["username"]
            elif kind == "hidden":
                data[name] = i.attributes.get("value") or ""
        target = urljoin(page.url, form.attributes.get("action") or "")
        if not account_applies(target, account):
            return False
        done = await self.request("POST", target, account, data=data)
        return done.status < 400

    @staticmethod
    def needs_browser(page):
        if page.status != 200 or page.is_pdf or "html" not in page.ctype:
            return False
        html = page.text
        if "<script" not in html.lower() or is_login_wall(page):
            return False
        text = page.view[0]
        shell = re.search(r'<(div|main|section)[^>]+id=["\']?(root|app|__next|__nuxt)["\']?[^>]*>\s*</', html, re.I)
        asks = re.search(r"<noscript>.{0,400}(enable|requires?|turn on|need) (javascript|js)", html, re.I | re.S)
        loading = re.search(r"\bloading\b", text, re.I) and len(text) < 1500
        return len(text) < 250 or bool(shell or loading) or (bool(asks) and len(text) < 1500)

    async def render(self, page, account):
        async with self.browser_lock:
            if self.browser is None:
                from playwright.async_api import async_playwright
                self.pw = await async_playwright().start()
                self.browser = await self.pw.chromium.launch()
        ctx = await self.browser.new_context(user_agent=UA, service_workers="block")
        try:
            if account_applies(page.url, account):
                cookie = self.sessions.get(account_key(account)) or account.get("cookie") or ""
                pairs = [p.split("=", 1) for p in re.split(r";\s*", cookie) if "=" in p]
                if pairs:
                    await ctx.add_cookies([{"name": k, "value": v, "url": page.url} for k, v in pairs])

            async def gate(route):
                """Serve the browser through our own client, so every hop gets the same checks."""
                q = route.request
                if q.resource_type in ("image", "media", "font") or not q.url.startswith("http"):
                    return await route.abort()
                try:
                    keep = {k: v for k, v in q.headers.items() if k not in ("host", "cookie", "accept-encoding", "content-length", "connection")}
                    r = await self.request(q.method, q.url, account if own_frame(q, account) else None, headers=keep, content=q.post_data_buffer)
                    if origin(r.url) != origin(q.url):  # the browser would credit this body to the wrong site
                        return await route.abort()
                    drop = ("content-encoding", "content-length", "transfer-encoding", "set-cookie", "connection")
                    await route.fulfill(status=r.status, body=r.body, headers={k: v for k, v in r.headers.items() if k.lower() not in drop})
                except (Blocked, httpx.HTTPError):
                    await route.abort()

            await ctx.route("**/*", gate)
            await ctx.route_web_socket("**/*", lambda ws: ws.close())
            tab = await ctx.new_page()
            r = await tab.goto(page.url, wait_until="domcontentloaded", timeout=9000)
            try:
                await tab.wait_for_load_state("networkidle", timeout=5000)
            except Exception:
                pass
            html = await tab.content()
            return Page(tab.url, r.status if r else 200, "text/html; charset=utf-8", html.encode(), page.headers, True)
        finally:
            await ctx.close()

    async def styles(self, page, account):
        """Stylesheets, needed to see which text a person could not see. The login goes only to its own site."""
        urls = [urljoin(page.url, n.attributes.get("href") or "") for n in HTML(page.text).css("link[rel~=stylesheet][href]")]
        urls = list(dict.fromkeys(urls))
        account = account if account_applies(page.url, account) else None  # another site's page must not send the login anywhere

        async def one(u):
            """Pages of one site share their stylesheets. One fetched with a login is never shared."""
            if account_applies(u, account):
                return await load(u, account)
            if u not in self.sheets or self.sheets[u].done() and self.sheets[u].result()[1]:  # a failed one gets another try
                if len(self.sheets) > 300:
                    self.sheets.clear()
                self.sheets[u] = asyncio.ensure_future(load(u, None))  # no login, not even after a redirect
            return await asyncio.shield(self.sheets[u])

        async def load(u, account):
            try:
                r = await asyncio.wait_for(self.request("GET", u, account), 4)
                return (r.text[:2_000_000], len(r.text) > 2_000_000) if r.status == 200 else ("", r.status not in (404, 410))
            except Exception:
                return "", True
        got = await asyncio.gather(*map(one, urls[:8]))
        return SHEET_END.join(text for text, _ in got), len(urls) > 8 or any(cut for _, cut in got)
