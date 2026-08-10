# 运维工具包 - AstrBot Ops Toolkit

AstrBot 综合运维工具集，提供网站信息查询、网页抓取、API测试、网络诊断、端口扫描、DNS查询、SSL证书检查等运维功能。

## 功能

| 命令 | 功能 | 示例 |
|------|------|------|
| `/site <url>` | 查询网站信息（DNS/HTTP响应头/SSL证书） | `/site example.com` |
| `/fetch <url>` | 抓取网页文本内容 | `/fetch https://example.com` |
| `/curl <url> [method] [body]` | 发送HTTP请求调用API | `/curl https://api.example.com` |
| `/ping <host>` | Ping测试网络连通性 | `/ping 8.8.8.8` |
| `/tcping <host> <port>` | TCP端口连通性测试 | `/tcping example.com 80` |
| `/portscan <host>` | 扫描常见端口（24个常用端口） | `/portscan example.com` |
| `/dns <domain>` | DNS解析查询（A/AAAA/CNAME/MX/NS/TXT） | `/dns example.com` |
| `/ssl <domain>` | SSL证书详细信息检查 | `/ssl example.com` |
| `/ip [ip_address]` | 查询本机公网IP或指定IP信息 | `/ip 8.8.8.8` |
| `/server` | 查看服务器状态（CPU/内存/磁盘/运行时间） | `/server` |
| `/whois <domain>` | 域名Whois查询 | `/whois example.com` |
| `/ophelp` | 显示帮助信息 | `/ophelp` |

## 安装

### 通过AstrBot控制台
```
/plugin install https://github.com/yourusername/astrbot_plugin_ops_toolkit
```

### 手动安装
```bash
git clone https://github.com/yourusername/astrbot_plugin_ops_toolkit
cd astrbot_plugin_ops_toolkit
cp -r astrbot_plugin_ops_toolkit /path/to/astrbot/data/plugins/
systemctl restart astrbot
```

## 配置

在 AstrBot WebUI 的插件设置中可配置：

| 配置项 | 说明 | 默认值 |
|--------|------|--------|
| `timeout` | HTTP请求超时时间（秒） | 30 |
| `fetch_max_length` | 网页抓取返回最大字符数 | 3000 |

## 使用示例

```
# 查网站信息
/site example.com

# 扒网页
/fetch https://news.example.com

# 测试API
/curl https://api.github.com/users/octocat

# 端口扫描
/portscan example.com

# DNS查询
/dns example.com

# SSL证书检查
/ssl example.com

# 服务器状态
/server
```

## 需求
- AstrBot >= 4.16
- httpx >= 0.27.0
- beautifulsoup4 >= 4.12.0
- lxml >= 4.9.0

## 支持平台
- aiocqhttp (QQ)
- qq_official (QQ官方)
- telegram
- lark (飞书)
- weixin_oc (微信)

## 开源协议
MIT