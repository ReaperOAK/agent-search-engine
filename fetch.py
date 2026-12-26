"""Fetching: plain HTTP first, a real browser only when the page needs one."""
import asyncio, hashlib, ipaddress, os, re, socket
from dataclasses import dataclass, field
from http.cookiejar import CookieJar, DefaultCookiePolicy
from urllib.parse import urljoin, urlsplit

import httpx
from selectolax.lexbor import LexborHTMLParser as HTML

UA = "agent-search-engine/1.0"
MAX_BYTES = 40_000_000
ALLOW_PRIVATE = os.environ.get("ALLOW_PRIVATE") == "1"  # local tests only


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

    @property
    def is_pdf(self):
        return "pdf" in self.ctype or self.body[:5] == b"%PDF-"

    @property
    def text(self):
        m = re.search(r"charset=([\w-]+)", self.ctype)
        try:
            return self.body.decode(m[1] if m else "utf-8", "replace")
        except LookupError:
            return self.body.decode("utf-8", "replace")


async def check_host(url):
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise Blocked("Only HTTP(S) URLs are supported.")
    if ALLOW_PRIVATE:
        return
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(parts.hostname, None, type=socket.SOCK_STREAM)
    except socket.gaierror:
        raise Blocked("Host does not resolve.")
    if any(not ipaddress.ip_address(i[4][0].split("%")[0]).is_global for i in infos):
        raise Blocked("Private network addresses are not allowed.")


def account_key(account):
    if not account:
        return ""
    return hashlib.sha256("\0".join(str(account.get(k) or "") for k in ("username", "password", "login_url", "cookie")).encode()).hexdigest()


def account_applies(url, account):
    """An account may only ever be sent to the host it was supplied for."""
    return bool(account and account.get("login_url")) and urlsplit(url).netloc == urlsplit(account["login_url"]).netloc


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
    text = visible_text(page.text)
    has_password = HTML(page.text).css_first("input[type=password]") is not None
    return len(text) < 1500 and (has_password or bool(LOGIN_TEXT.search(text)))


class Fetcher:
    def __init__(self):
        no_cookies = CookieJar(DefaultCookiePolicy(allowed_domains=[]))  # a shared jar would leak one account into the next
        self.client = httpx.AsyncClient(http2=True, cookies=no_cookies, timeout=15, headers={"User-Agent": UA, "Accept-Language": "en"},
                                        limits=httpx.Limits(max_connections=40))
        self.cache, self.locks, self.sessions = {}, {}, {}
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
            await check_host(url)
            headers = dict(kw.get("headers") or {})
            if account_applies(url, account):
                cookie = self.sessions.get(account_key(account)) or account.get("cookie")
                if cookie:
                    headers["Cookie"] = cookie
            async with self.client.stream(method, url, headers=headers, data=kw.get("data"), follow_redirects=False) as r:
                if account_applies(url, account) and r.headers.get_list("set-cookie"):
                    jar = dict(p.split("=", 1) for p in re.split(r";\s*", headers.get("Cookie", "")) if "=" in p)
                    jar.update({c.name: c.value for c in r.cookies.jar})
                    self.sessions[account_key(account)] = "; ".join(f"{k}={v}" for k, v in jar.items())
                if r.is_redirect:
                    url = urljoin(url, r.headers["location"])
                    if r.status_code in (301, 302, 303):
                        method, kw = "GET", {k: v for k, v in kw.items() if k != "data"}
                    continue
                body = bytearray()
                async for chunk in r.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        break
                return Page(url, r.status_code, r.headers.get("content-type", "").lower(), bytes(body), dict(r.headers))
        raise Blocked("Too many redirects.")

    async def get(self, url, account=None, render=True):
        url = url.split("#")[0]
        if not account_applies(url, account):
            account = None
        key = (url, account_key(account), render)
        lock = self.locks.setdefault(key, asyncio.Lock())
        async with lock:
            if key not in self.cache:
                page = await self._get(url, account, render)
                if page.status >= 500:
                    return page
                if len(self.cache) > 400:
                    self.cache.pop(next(iter(self.cache)))
                self.cache[key] = page
            return self.cache[key]

    async def _get(self, url, account, render):
        page = await self.request("GET", url, account, headers={"Accept": "text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.8"})
        if account and is_login_wall(page) and account.get("username") and account.get("password"):
            if await self.login(account):
                page = await self.request("GET", url, account)
        if render and self.needs_browser(page):
            try:
                page = await self.render(page, account)
            except Exception as e:  # a failed render still leaves the plain page
                page.headers["x-render-error"] = type(e).__name__
        if "html" in page.ctype and len(page.body) < 2_000_000:
            page.css = await self.styles(page, account)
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
        text = visible_text(html)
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
        ctx = await self.browser.new_context(user_agent=UA)
        try:
            if account_applies(page.url, account):
                cookie = self.sessions.get(account_key(account)) or account.get("cookie") or ""
                pairs = [p.split("=", 1) for p in re.split(r";\s*", cookie) if "=" in p]
                if pairs:
                    await ctx.add_cookies([{"name": k, "value": v, "url": page.url} for k, v in pairs])

            async def gate(route):
                try:
                    if route.request.resource_type in ("image", "media", "font"):
                        raise Blocked
                    await check_host(route.request.url)
                    await route.continue_()
                except Blocked:
                    await route.abort()

            await ctx.route("**/*", gate)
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
        """Same-host stylesheets, needed to see which text a person could not see."""
        host = urlsplit(page.url).netloc
        urls = [urljoin(page.url, n.attributes.get("href") or "") for n in HTML(page.text).css("link[rel~=stylesheet][href]")]
        urls = [u for u in urls if urlsplit(u).netloc == host][:3]

        async def one(u):
            try:
                r = await asyncio.wait_for(self.request("GET", u, account), 4)
                return r.text if r.status == 200 and len(r.body) < 300_000 else ""
            except Exception:
                return ""
        return "\n".join(await asyncio.gather(*map(one, urls)))
