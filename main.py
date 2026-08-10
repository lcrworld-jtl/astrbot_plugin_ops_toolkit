"""
运维工具包 - AstrBot Ops Toolkit
提供网站信息查询、网页抓取、API测试、端口扫描、DNS查询、SSL证书检查等运维功能
"""

import asyncio
import json
import platform
import socket
import subprocess
import ssl as ssl_lib
import time
from datetime import datetime
from urllib.parse import urlparse

import httpx
from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, filter
from astrbot.api.star import Context, Star, register
from astrbot.core.star.filter.command import GreedyStr
from bs4 import BeautifulSoup


@register(
    "astrbot_plugin_ops_toolkit",
    "AstrBot Ops",
    "综合运维工具集：网站信息查询、网页内容抓取、网站/API测试、端口扫描、DNS查询、SSL证书检查、Ping/Tcping、服务器状态监控",
    "1.0.0",
    "https://github.com/astrbot/astrbot_plugin_ops_toolkit",
)
class OpsToolkitPlugin(Star):

    def __init__(self, context: Context, config: dict = None):
        super().__init__(context)
        self.config = config or {}
        self.http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(self.config.get("timeout", 30)),
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        )
        self._register_llm_tools()

    async def terminate(self):
        await self.http_client.aclose()

    def _register_llm_tools(self):
        """注册LLM可调用的工具"""
        try:
            from astrbot.api import FunctionTool

            tools = []

            # 网站信息查询工具
            async def _tool_site_info(url: str) -> str:
                """查询网站信息，包括DNS解析、HTTP响应头、SSL证书等"""
                try:
                    if not url.startswith(("http://", "https://")):
                        url = "https://" + url
                    parsed = urlparse(url)
                    host = parsed.hostname or url
                    parts = []
                    try:
                        addrs = socket.getaddrinfo(host, 80)
                        ips = list(set(a[4][0] for a in addrs))
                        parts.append(f"DNS解析: {', '.join(ips[:5])}")
                    except Exception as e:
                        parts.append(f"DNS解析失败: {e}")
                    try:
                        async with httpx.AsyncClient(timeout=10, follow_redirects=True) as c:
                            resp = await c.get(url, headers={"User-Agent": "Mozilla/5.0"})
                            parts.append(f"HTTP状态: {resp.status_code}")
                            server = resp.headers.get("server", resp.headers.get("Server", "未知"))
                            parts.append(f"服务器: {server}")
                    except Exception as e:
                        parts.append(f"HTTP请求失败: {e}")
                    return " | ".join(parts)
                except Exception as e:
                    return f"查询失败: {str(e)}"

            tools.append(FunctionTool(
                name="site_info",
                description="查询网站信息，包括DNS解析、HTTP响应头、服务器信息等",
                parameters={
                    "type": "object",
                    "properties": {
                        "url": {"type": "string", "description": "要查询的网站URL"},
                    },
                    "required": ["url"],
                },
                handler=_tool_site_info,
            ))

            # 网页抓取工具
            async def _tool_fetch(url: str) -> str:
                """抓取网页内容并提取文本"""
                try:
                    if not url.startswith(("http://", "https://")):
                        url = "https://" + url
                    async with httpx.AsyncClient(timeout=15, follow_redirects=True) as c:
                        resp = await c.get(url, headers={"User-Agent": "Mozilla/5.0"})
                        soup = BeautifulSoup(resp.text, "html.parser")
                        for tag in soup(["script", "style", "nav", "footer", "header"]):
                            tag.decompose()
                        text = soup.get_text(separator="\n", strip=True)
                        text = "\n".join(line for line in text.split("\n") if line.strip())
                        max_len = self.config.get("fetch_max_length", 3000)
                        if len(text) > max_len:
                            text = text[:max_len] + "\n...(内容已截断)"
                        return text
                except Exception as e:
                    return f"抓取失败: {str(e)}"

            tools.append(FunctionTool(
                name="fetch_webpage",
                description="抓取网页的文本内容",
                parameters={
                    "type": "object",
                    "properties": {
                        "url": {"type": "string", "description": "要抓取的网页URL"},
                    },
                    "required": ["url"],
                },
                handler=_tool_fetch,
            ))

            # HTTP请求工具
            async def _tool_curl(url: str, method: str = "GET", body: str = "") -> str:
                """发送HTTP请求测试API接口"""
                try:
                    if not url.startswith(("http://", "https://")):
                        url = "https://" + url
                    method = method.upper()
                    async with httpx.AsyncClient(timeout=15, follow_redirects=True) as c:
                        if method == "GET":
                            resp = await c.get(url, headers={"User-Agent": "Mozilla/5.0"})
                        elif method == "POST":
                            headers = {"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"}
                            resp = await c.post(url, content=body, headers=headers)
                        else:
                            headers = {"User-Agent": "Mozilla/5.0"}
                            resp = await c.request(method, url, content=body, headers=headers)
                        result = f"状态码: {resp.status_code}\n"
                        if resp.text:
                            try:
                                result += f"响应: {json.dumps(resp.json(), ensure_ascii=False, indent=2)[:2000]}"
                            except (json.JSONDecodeError, ValueError):
                                result += f"响应: {resp.text[:2000]}"
                        return result
                except Exception as e:
                    return f"请求失败: {str(e)}"

            tools.append(FunctionTool(
                name="http_request",
                description="发送HTTP请求调用API接口，支持GET/POST等方法",
                parameters={
                    "type": "object",
                    "properties": {
                        "url": {"type": "string", "description": "请求URL"},
                        "method": {"type": "string", "description": "HTTP方法(GET/POST/PUT/DELETE)", "enum": ["GET", "POST", "PUT", "DELETE"]},
                        "body": {"type": "string", "description": "请求体（POST/PUT时需要）"},
                    },
                    "required": ["url"],
                },
                handler=_tool_curl,
            ))

            # DNS查询工具
            async def _tool_dns(domain: str) -> str:
                """查询域名的DNS解析记录"""
                try:
                    parts = []
                    for t in (socket.AF_INET, socket.AF_INET6):
                        try:
                            addrs = socket.getaddrinfo(domain, 80, t)
                            ips = list(set(a[4][0] for a in addrs))
                            label = "A记录" if t == socket.AF_INET else "AAAA记录"
                            parts.append(f"{label}: {', '.join(ips[:5])}")
                        except Exception:
                            pass
                    return " | ".join(parts) if parts else "未找到DNS记录"
                except Exception as e:
                    return f"DNS查询失败: {str(e)}"

            tools.append(FunctionTool(
                name="dns_lookup",
                description="查询域名的DNS解析记录",
                parameters={
                    "type": "object",
                    "properties": {
                        "domain": {"type": "string", "description": "要查询的域名"},
                    },
                    "required": ["domain"],
                },
                handler=_tool_dns,
            ))

            self.context.add_llm_tools(*tools)
            logger.info("运维工具包已注册LLM工具: site_info, fetch_webpage, http_request, dns_lookup")

        except Exception as e:
            logger.warning(f"注册LLM工具失败（不影响命令功能）: {e}")

    # ==================== 网站信息查询 ====================

    @filter.command("site", alias={"网站信息", "siteinfo"}, desc="查询网站信息：whois/DNS/SSL/响应头\n用法：/site <url>")
    async def site_info(self, event: AstrMessageEvent, url: GreedyStr):
        url = url.strip()
        if not url:
            yield event.plain_result("请提供网址，如：/site https://example.com")
            return

        if not url.startswith(("http://", "https://")):
            url = "https://" + url

        yield event.plain_result(f"🔍 正在查询网站信息：{url} ...")

        parsed = urlparse(url)
        host = parsed.hostname or url
        parts = []

        try:
            # DNS查询
            try:
                addrs = socket.getaddrinfo(host, 80)
                ips = list(set(a[4][0] for a in addrs))
                parts.append(f"🌐 **DNS解析**: {', '.join(ips[:5])}")
            except Exception as e:
                parts.append(f"🌐 **DNS解析**: 失败 ({e})")

            # HTTP响应头
            try:
                async with httpx.AsyncClient(timeout=10, follow_redirects=True) as c:
                    resp = await c.get(url, headers={"User-Agent": self.http_client.headers["User-Agent"]})
                    status = resp.status_code
                    headers = dict(resp.headers)
                    server = headers.get("server", headers.get("Server", "未知"))
                    ctype = headers.get("content-type", headers.get("Content-Type", "未知"))
                    parts.append(f"📡 **HTTP状态**: {status}")
                    parts.append(f"🖥 **服务器**: {server}")
                    parts.append(f"📋 **内容类型**: {ctype[:60]}")
                    if "x-powered-by" in headers or "X-Powered-By" in headers:
                        parts.append(f"⚡ **X-Powered-By**: {headers.get('x-powered-by', headers.get('X-Powered-By', ''))}")
            except Exception as e:
                parts.append(f"📡 **HTTP请求**: 失败 ({e})")

            # SSL证书信息
            if url.startswith("https"):
                try:
                    ctx = ssl_lib.create_default_context()
                    with socket.create_connection((host, 443), timeout=10) as sock:
                        with ctx.wrap_socket(sock, server_hostname=host) as ssock:
                            cert = ssock.getpeercert()
                            if cert:
                                issuer = dict(cert.get("issuer", [])).get("organizationName", "未知")
                                subject = dict(cert.get("subject", [])).get("commonName", host)
                                expire = cert.get("notAfter", "未知")
                                parts.append(f"🔒 **SSL颁发者**: {issuer}")
                                parts.append(f"🔒 **SSL域名**: {subject}")
                                parts.append(f"🔒 **SSL到期**: {expire}")
                except Exception as e:
                    parts.append(f"🔒 **SSL证书**: 查询失败 ({e})")

            yield event.plain_result("\n".join(parts))

        except Exception as e:
            yield event.plain_result(f"❌ 查询失败: {e}")

    # ==================== 扒网页内容 ====================

    @filter.command("fetch", alias={"扒页面", "抓取", "scrape"}, desc="抓取网页文本内容\n用法：/fetch <url>")
    async def fetch_page(self, event: AstrMessageEvent, url: GreedyStr):
        url = url.strip()
        if not url:
            yield event.plain_result("请提供网址，如：/fetch https://example.com")
            return

        if not url.startswith(("http://", "https://")):
            url = "https://" + url

        yield event.plain_result(f"📥 正在抓取：{url} ...")

        try:
            resp = await self.http_client.get(url)
            resp.encoding = "utf-8"
            soup = BeautifulSoup(resp.text, "lxml")

            # 提取标题
            title = soup.title.string.strip() if soup.title and soup.title.string else "无标题"

            # 移除无用标签
            for tag in soup(["script", "style", "nav", "footer", "header", "aside", "noscript", "iframe", "svg"]):
                tag.decompose()

            # 提取正文
            text = soup.get_text(separator="\n", strip=True)
            text = "\n".join(line for line in text.split("\n") if len(line.strip()) > 2)

            # 截断
            max_len = self.config.get("fetch_max_length", 3000)
            content = text[:max_len]
            if len(text) > max_len:
                content += "\n\n... (内容已截断)"

            result = f"📄 **{title}**\n\n{content}"
            yield event.plain_result(result)

        except httpx.TimeoutException:
            yield event.plain_result("⏱ 抓取超时，网站可能太慢或无法访问")
        except Exception as e:
            yield event.plain_result(f"❌ 抓取失败: {e}")

    # ==================== HTTP请求/调用API ====================

    @filter.command("curl", desc="发送HTTP请求（调用API）\n用法：/curl <url> [method] [body]\n示例：/curl https://api.example.com/data POST {\"key\":\"value\"}")
    async def http_request(self, event: AstrMessageEvent, url: GreedyStr):
        url = url.strip()
        if not url:
            yield event.plain_result("请提供URL，如：/curl https://api.example.com")
            return

        parts = url.split(maxsplit=2)
        target_url = parts[0]
        method = parts[1].upper() if len(parts) > 1 else "GET"
        body = parts[2] if len(parts) > 2 else None

        if not target_url.startswith(("http://", "https://")):
            target_url = "https://" + target_url

        yield event.plain_result(f"📤 正在发送 {method} {target_url} ...")

        try:
            start = time.time()
            headers = {"User-Agent": self.http_client.headers["User-Agent"]}
            content_type = None

            if body:
                try:
                    json.loads(body)
                    content_type = "application/json"
                except (json.JSONDecodeError, ValueError):
                    content_type = "application/x-www-form-urlencoded"
                headers["Content-Type"] = content_type

            async with httpx.AsyncClient(timeout=30, follow_redirects=True) as c:
                if method == "GET":
                    resp = await c.get(target_url, headers=headers)
                elif method == "POST":
                    resp = await c.post(target_url, headers=headers, content=body)
                elif method == "PUT":
                    resp = await c.put(target_url, headers=headers, content=body)
                elif method == "DELETE":
                    resp = await c.delete(target_url, headers=headers)
                elif method == "HEAD":
                    resp = await c.head(target_url, headers=headers)
                else:
                    yield event.plain_result(f"❌ 不支持的请求方法: {method}（支持: GET/POST/PUT/DELETE/HEAD）")
                    return

                elapsed = round((time.time() - start) * 1000)

                # 尝试解析响应
                content_type = resp.headers.get("content-type", "")
                resp_text = resp.text

                result_parts = [
                    f"📡 **{method} {target_url}**",
                    f"📊 **状态码**: {resp.status_code}",
                    f"⏱ **耗时**: {elapsed}ms",
                ]

                if "application/json" in content_type:
                    try:
                        data = resp.json()
                        result_parts.append(f"📦 **响应** (JSON):\n```json\n{json.dumps(data, indent=2, ensure_ascii=False)[:2000]}\n```")
                    except:
                        result_parts.append(f"📦 **响应**: {resp_text[:500]}")
                else:
                    result_parts.append(f"📦 **响应** (前500字):\n{resp_text[:500]}")

                yield event.plain_result("\n".join(result_parts))

        except httpx.TimeoutException:
            yield event.plain_result(f"⏱ 请求超时（{target_url}）")
        except Exception as e:
            yield event.plain_result(f"❌ 请求失败: {e}")

    # ==================== Ping测试 ====================

    @filter.command("ping", desc="Ping测试网络连通性\n用法：/ping <host>")
    async def ping_test(self, event: AstrMessageEvent, host: GreedyStr):
        host = host.strip()
        if not host:
            yield event.plain_result("请提供主机名或IP，如：/ping baidu.com")
            return

        yield event.plain_result(f"🏓 正在 Ping {host} ...")

        try:
            # 使用系统 ping
            param = "-n" if platform.system().lower() == "windows" else "-c"
            count = "-n 4" if platform.system().lower() == "windows" else "-c 4"
            timeout = "-W 3" if platform.system().lower() != "windows" else "-w 3000"

            proc = await asyncio.create_subprocess_exec(
                "ping", param, "4", host, timeout,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await proc.communicate()
            output = stdout.decode("utf-8", errors="replace")

            if proc.returncode == 0:
                # 提取关键信息
                lines = output.strip().split("\n")
                # 找到统计行
                stats = [l for l in lines if "statistics" in l.lower() or "round-trip" in l.lower() or "rtt" in l.lower() or "min/avg/max" in l.lower()]
                transmitted = [l for l in lines if "transmitted" in l.lower() or "received" in l.lower() or "packets" in l.lower()]
                result = f"🏓 **Ping {host}**\n"
                if transmitted:
                    result += "📊 " + transmitted[-1] + "\n"
                if stats:
                    result += "📈 " + stats[-1]
                else:
                    result += "```\n" + output[-300:] + "\n```"
                yield event.plain_result(result)
            else:
                yield event.plain_result(f"❌ Ping 失败：\n```\n{output[-200:]}\n```")

        except FileNotFoundError:
            # ping 命令不可用，用 socket 方式
            try:
                start = time.time()
                addrs = socket.getaddrinfo(host, 80)
                ip = addrs[0][4][0]
                elapsed = round((time.time() - start) * 1000)
                yield event.plain_result(f"🏓 **{host}** → {ip} ({elapsed}ms)")
            except Exception as e:
                yield event.plain_result(f"❌ 无法解析 {host}: {e}")

    # ==================== TCPing测试 ====================

    @filter.command("tcping", desc="TCP端口连通性测试\n用法：/tcping <host> <port>")
    async def tcping_test(self, event: AstrMessageEvent, host: GreedyStr):
        args = host.strip().split()
        if len(args) < 1:
            yield event.plain_result("请提供主机和端口，如：/tcping baidu.com 443")
            return

        target = args[0]
        port = int(args[1]) if len(args) > 1 else 80

        yield event.plain_result(f"🔌 正在测试 {target}:{port} ...")

        try:
            start = time.time()
            _, _, ips = socket.gethostbyname_ex(target)
            ip = ips[0] if ips else target
            sock = socket.create_connection((target, port), timeout=5)
            sock.close()
            elapsed = round((time.time() - start) * 1000)
            yield event.plain_result(f"✅ **{target}** ({ip}:{port}) 可达 — {elapsed}ms")
        except socket.timeout:
            yield event.plain_result(f"⏱ **{target}:{port}** 超时（5秒）")
        except ConnectionRefusedError:
            yield event.plain_result(f"❌ **{target}:{port}** 连接被拒绝")
        except Exception as e:
            yield event.plain_result(f"❌ **{target}:{port}** 失败: {e}")

    # ==================== 端口扫描 ====================

    @filter.command("portscan", alias={"扫端口", "scanport"}, desc="扫描常见端口\n用法：/portscan <host>")
    async def port_scan(self, event: AstrMessageEvent, host: GreedyStr):
        host = host.strip()
        if not host:
            yield event.plain_result("请提供主机名或IP，如：/portscan example.com")
            return

        common_ports = [21, 22, 23, 25, 53, 80, 110, 143, 443, 445, 993, 995, 1433, 1521, 2049, 3306, 3389, 5432, 5900, 6379, 8080, 8443, 9090, 27017]

        yield event.plain_result(f"🔍 正在扫描 {host} 的常见端口（共{len(common_ports)}个）...")

        open_ports = []
        try:
            _, _, ips = socket.gethostbyname_ex(host)
            ip = ips[0] if ips else host
        except:
            ip = host

        async def check_port(port):
            try:
                _, _, sock = await asyncio.wait_for(
                    asyncio.get_event_loop().sock_connect(
                        asyncio.get_event_loop().create_connection,
                        (host, port)
                    ),
                    timeout=2
                )
                return port
            except:
                return None

        # 检查端口
        tasks = [check_port(p) for p in common_ports]
        done = await asyncio.gather(*tasks)

        for port in done:
            if port:
                service = {
                    21: "FTP", 22: "SSH", 23: "Telnet", 25: "SMTP", 53: "DNS",
                    80: "HTTP", 110: "POP3", 143: "IMAP", 443: "HTTPS", 445: "SMB",
                    993: "IMAPS", 995: "POP3S", 1433: "MSSQL", 1521: "Oracle",
                    2049: "NFS", 3306: "MySQL", 3389: "RDP", 5432: "PostgreSQL",
                    5900: "VNC", 6379: "Redis", 8080: "HTTP-Proxy", 8443: "HTTPS-Alt",
                    9090: "HTTP-Alt", 27017: "MongoDB",
                }.get(port, "未知")
                open_ports.append(f"  ✅ {port:5d}  ({service})")

        if open_ports:
            result = f"🔓 **{ip}** 开放端口:\n" + "\n".join(open_ports)
        else:
            result = f"🔒 **{ip}** 未发现开放端口（仅扫描了常见端口）"

        yield event.plain_result(result)

    # ==================== DNS查询 ====================

    @filter.command("dns", alias={"域名查询", "nslookup"}, desc="DNS解析查询\n用法：/dns <domain>")
    async def dns_lookup(self, event: AstrMessageEvent, domain: GreedyStr):
        domain = domain.strip()
        if not domain:
            yield event.plain_result("请提供域名，如：/dns baidu.com")
            return

        yield event.plain_result(f"🔍 正在查询DNS：{domain} ...")

        try:
            result_parts = [f"🌐 **DNS查询**: {domain}"]

            # A记录 (IPv4)
            try:
                _, _, ips_v4 = socket.gethostbyname_ex(domain)
                if ips_v4:
                    result_parts.append(f"📌 **A记录** (IPv4): {', '.join(ips_v4)}")
            except:
                pass

            # AAAA记录 (IPv6)
            try:
                addrs_v6 = socket.getaddrinfo(domain, None, socket.AF_INET6)
                ips_v6 = list(set(a[4][0] for a in addrs_v6))
                if ips_v6:
                    result_parts.append(f"📌 **AAAA记录** (IPv6): {', '.join(ips_v6[:3])}")
            except:
                pass

            # CNAME
            try:
                cname = socket.gethostbyname_ex(domain)
                if cname[0] and cname[0] != domain:
                    result_parts.append(f"🔗 **CNAME**: {cname[0]}")
            except:
                pass

            yield event.plain_result("\n".join(result_parts))

        except socket.gaierror:
            yield event.plain_result(f"❌ 无法解析域名: {domain}")
        except Exception as e:
            yield event.plain_result(f"❌ 查询失败: {e}")

    # ==================== SSL证书检查 ====================

    @filter.command("ssl", alias={"sslinfo", "cert"}, desc="检查SSL证书信息\n用法：/ssl <domain>")
    async def ssl_check(self, event: AstrMessageEvent, domain: GreedyStr):
        domain = domain.strip()
        if not domain:
            yield event.plain_result("请提供域名，如：/ssl baidu.com")
            return

        yield event.plain_result(f"🔒 正在检查SSL证书：{domain} ...")

        try:
            ctx = ssl_lib.create_default_context()
            with socket.create_connection((domain, 443), timeout=10) as sock:
                with ctx.wrap_socket(sock, server_hostname=domain) as ssock:
                    cert = ssock.getpeercert()

            if not cert:
                yield event.plain_result(f"❌ {domain} 没有SSL证书")
                return

            parts = [f"🔒 **SSL证书**: {domain}"]

            subject = dict(x[0] for x in cert.get("subject", []))
            issuer = dict(x[0] for x in cert.get("issuer", []))

            parts.append(f"📛 **通用名(CN)**: {subject.get('commonName', '未知')}")
            parts.append(f"🏢 **组织(O)**: {subject.get('organizationName', '未知')}")
            parts.append(f"🏛 **颁发者**: {issuer.get('organizationName', '未知')}")
            parts.append(f"📅 **生效**: {cert.get('notBefore', '未知')}")
            parts.append(f"📅 **到期**: {cert.get('notAfter', '未知')}")

            # 计算剩余天数
            try:
                from datetime import datetime
                expire = datetime.strptime(cert.get("notAfter", ""), "%b %d %H:%M:%S %Y %Z")
                remaining = (expire - datetime.utcnow()).days
                if remaining < 0:
                    parts.append(f"⚠️ **已过期** {abs(remaining)} 天")
                elif remaining < 30:
                    parts.append(f"⚠️ **即将到期**: 剩余 {remaining} 天")
                else:
                    parts.append(f"✅ **剩余**: {remaining} 天")
            except:
                pass

            # SAN域名
            san = []
            for ext in cert.get("subjectAltName", []):
                if ext[0] == "DNS":
                    san.append(ext[1])
            if san:
                parts.append(f"📋 **SAN域名**: {', '.join(san[:10])}")

            yield event.plain_result("\n".join(parts))

        except ssl_lib.SSLError as e:
            yield event.plain_result(f"❌ SSL错误: {e}")
        except socket.timeout:
            yield event.plain_result(f"⏱ 连接超时: {domain}:443")
        except ConnectionRefusedError:
            yield event.plain_result(f"❌ 连接被拒绝: {domain}:443")
        except Exception as e:
            yield event.plain_result(f"❌ 检查失败: {e}")

    # ==================== IP信息查询 ====================

    @filter.command("ip", desc="查询IP信息或本机公网IP\n用法：/ip [ip_address]")
    async def ip_info(self, event: AstrMessageEvent, ip: str = ""):
        ip = ip.strip()
        try:
            if not ip:
                # 查本机公网IP
                resp = await self.http_client.get("https://httpbin.org/ip")
                data = resp.json()
                my_ip = data.get("origin", "未知")
                yield event.plain_result(f"🌐 **本机公网IP**: {my_ip}")
            else:
                # 查询指定IP信息（使用ip-api.com）
                resp = await self.http_client.get(f"http://ip-api.com/json/{ip}?lang=zh-CN")
                data = resp.json()
                if data.get("status") == "success":
                    parts = [
                        f"🌐 **IP信息**: {ip}",
                        f"📍 **位置**: {data.get('country', '')} {data.get('regionName', '')} {data.get('city', '')}",
                        f"🏢 **ISP**: {data.get('isp', '未知')}",
                        f"🏢 **组织**: {data.get('org', '未知')}",
                        f"📮 **邮编**: {data.get('zip', '未知')}",
                        f"⏰ **时区**: {data.get('timezone', '未知')}",
                    ]
                    yield event.plain_result("\n".join(parts))
                else:
                    yield event.plain_result(f"❌ 无法查询IP信息: {data.get('message', '未知错误')}")
        except Exception as e:
            yield event.plain_result(f"❌ 查询失败: {e}")

    # ==================== 服务器状态 ====================

    @filter.command("server", alias={"服务器", "状态", "sysinfo"}, desc="查看服务器状态（CPU/内存/磁盘/运行时间）")
    async def server_status(self, event: AstrMessageEvent):
        try:
            parts = [f"🖥 **服务器状态**\n"]

            # 系统信息
            uname = platform.uname()
            parts.append(f"💻 **系统**: {uname.system} {uname.release}")
            parts.append(f"🏗 **架构**: {uname.machine}")

            # CPU
            try:
                load = open("/proc/loadavg").read().strip().split()[:3]
                parts.append(f"⚙️ **CPU负载**: {load[0]} {load[1]} {load[2]}")
            except:
                pass

            # 内存
            try:
                with open("/proc/meminfo") as f:
                    mem = {}
                    for line in f:
                        k, v = line.split(":")[:2]
                        mem[k.strip()] = int(v.strip().split()[0])
                total_mb = mem["MemTotal"] / 1024
                free_mb = mem["MemAvailable"] / 1024
                used_mb = total_mb - free_mb
                pct = (used_mb / total_mb) * 100
                bar = "█" * int(pct / 5) + "░" * (20 - int(pct / 5))
                parts.append(f"💾 **内存**: [{bar}] {used_mb:.0f}/{total_mb:.0f}MB ({pct:.1f}%)")
            except:
                pass

            # 磁盘
            try:
                import shutil
                du = shutil.disk_usage("/")
                total_gb = du.total / (1024**3)
                used_gb = du.used / (1024**3)
                free_gb = du.free / (1024**3)
                pct = (du.used / du.total) * 100
                bar = "█" * int(pct / 5) + "░" * (20 - int(pct / 5))
                parts.append(f"📀 **磁盘**: [{bar}] {used_gb:.1f}/{total_gb:.1f}GB ({pct:.1f}%)")
            except:
                pass

            # 运行时间
            try:
                uptime_sec = float(open("/proc/uptime").read().split()[0])
                days = int(uptime_sec // 86400)
                hours = int((uptime_sec % 86400) // 3600)
                mins = int((uptime_sec % 3600) // 60)
                parts.append(f"⏱ **运行时间**: {days}天 {hours}小时 {mins}分钟")
            except:
                pass

            yield event.plain_result("\n".join(parts))

        except Exception as e:
            yield event.plain_result(f"❌ 获取服务器状态失败: {e}")

    # ==================== whois查询（简化版） ====================

    @filter.command("whois", desc="域名Whois查询（简化版）\n用法：/whois <domain>")
    async def whois_query(self, event: AstrMessageEvent, domain: GreedyStr):
        domain = domain.strip()
        if not domain:
            yield event.plain_result("请提供域名，如：/whois baidu.com")
            return

        yield event.plain_result(f"🔍 正在查询 Whois：{domain} ...")

        try:
            # 使用 whois 命令（如果安装）
            proc = await asyncio.create_subprocess_exec(
                "whois", domain,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await proc.communicate()
            output = stdout.decode("utf-8", errors="replace")

            if proc.returncode == 0 and output.strip():
                # 提取关键字段
                lines = output.split("\n")
                key_fields = [
                    "Domain Name", "Registry Domain ID", "Registrar", "Creation Date",
                    "Registry Expiry Date", "Expiration Date", "Updated Date",
                    "Name Server", "Registrant", "Admin", "Tech", "Status",
                    "DNSSEC", "whois"
                ]
                result = [f"📋 **Whois: {domain}**"]
                for line in lines:
                    for field in key_fields:
                        if line.lower().startswith(field.lower()):
                            result.append(f"  {line.strip()}")
                            break

                if len(result) == 1:
                    result.append("  (未找到关键字段，返回原始数据)")
                    result.append(f"```\n{output[:1000]}\n```")

                yield event.plain_result("\n".join(result))
            else:
                yield event.plain_result(f"❌ Whois查询失败，可能未安装whois命令")

        except FileNotFoundError:
            yield event.plain_result("❌ 系统未安装 `whois` 命令，请先安装：apt install whois")
        except Exception as e:
            yield event.plain_result(f"❌ 查询失败: {e}")

    # ==================== 帮助 ====================

    @filter.command("ophelp", alias={"运维帮助", "opsh"}, desc="显示运维工具包帮助")
    async def ops_help(self, event: AstrMessageEvent):
        help_text = """**🛠 运维工具包 - 命令列表**

**网站信息**
  `/site <url>` — 查网站信息（DNS/响应头/SSL）
  `/whois <域名>` — 域名Whois查询

**网页抓取**
  `/fetch <url>` — 扒网页文本内容

**网络测试**
  `/ping <host>` — Ping测试
  `/tcping <host> <port>` — TCP端口测试

**端口扫描**
  `/portscan <host>` — 扫描常见端口

**DNS查询**
  `/dns <域名>` — DNS解析查询
  `/ssl <域名>` — SSL证书检查

**HTTP调用**
  `/curl <url> [method] [body]` — 调用API接口

**IP查询**
  `/ip` — 查本机公网IP
  `/ip <地址>` — 查指定IP信息

**服务器状态**
  `/server` — 查看服务器CPU/内存/磁盘/运行时间
"""
        yield event.plain_result(help_text)