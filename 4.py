# -*- coding: utf-8 -*-
"""
黄果短剧 TVBox/影视仓 爬虫 (v3.3: cover attributes fallback + safe proxy URL)
域名: https://q5a1.yhanwnftm.cc
"""
import html as _html
import re
import sys
import json
import time
from base64 import b64encode, b64decode
from urllib.parse import quote, unquote

try:
    from lxml import etree as _etree
except Exception:
    _etree = None

try:
    import urllib3
    urllib3.disable_warnings()
except Exception:
    pass

try:
    import requests as _requests
except Exception:
    _requests = None

try:
    from Crypto.Cipher import AES as _AES
except Exception:
    _AES = None

sys.path.append("..")
try:
    from base.spider import Spider as BaseSpider
except Exception:
    class BaseSpider(object):
        pass


class Spider(BaseSpider):
    def __init__(self):
        try:
            super().__init__()
        except Exception:
            pass
        self.s = _requests.Session() if _requests else None
        self.host = "https://q5a1.yhanwnftm.cc"
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Cookie": "hg_age=1; hg_lang=zh-hans",
            "Referer": self.host + "/",
        }
        self.pics_direct = False
        self.categories = [
            {"type_id": "ai-duanju", "type_name": "AI成人短剧"},
            {"type_id": "ai-manju", "type_name": "AI成人漫剧"},
            {"type_id": "ai-huanlian", "type_name": "AI换脸"},
            {"type_id": "ai-mogai", "type_name": "AI魔改"},
            {"type_id": "ranks/hot", "type_name": "排行榜"},
            {"type_id": "newest", "type_name": "最近上新"},
        ]

    def getName(self):
        return "黄果短剧"

    def init(self, extend=""):
        # 直链域名，失效时改这里
        self.host = "https://q5a1.yhanwnftm.cc"
        self.headers["Referer"] = self.host + "/"
        ext_dict = {}
        if isinstance(extend, dict):
            ext_dict = extend
        elif isinstance(extend, str) and extend.strip():
            try:
                parsed = json.loads(extend)
                if isinstance(parsed, dict):
                    ext_dict = parsed
            except Exception:
                pass
        ext_str = str(extend or "")
        self.pics_direct = bool(ext_dict.get("direct")) or ("direct=1" in ext_str)

    # ---------- 基础请求（不依赖 self.fetch，使用 requests + urllib fallback） ----------
    def _http_get(self, url, referer=None, binary=False):
        headers = dict(self.headers)
        if referer:
            headers["Referer"] = referer

        if _requests is not None:
            client = self.s if self.s is not None else _requests
            for i in range(2):
                try:
                    r = client.get(
                        url,
                        headers=headers,
                        timeout=12,
                        allow_redirects=True,
                        verify=False,
                    )
                    if getattr(r, "status_code", 200) < 400:
                        if binary:
                            return r.content
                        if not getattr(r, "encoding", None) or r.encoding.lower() in (
                            "iso-8859-1",
                            "ascii",
                        ):
                            r.encoding = "utf-8"
                        return r.text
                except Exception:
                    if i == 1:
                        break
                    time.sleep(0.6)

        try:
            import ssl
            import urllib.request

            ctx = ssl._create_unverified_context()
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=12, context=ctx) as resp:
                data = resp.read()
                return data if binary else data.decode("utf-8", "ignore")
        except Exception:
            return b"" if binary else ""

    def _get(self, url, referer=None, asjson=False):
        raw = self._http_get(url, referer=referer, binary=False)
        if not raw:
            return {} if asjson else ""
        if not asjson:
            return raw
        try:
            return json.loads(raw)
        except Exception:
            return {}

    def _get_bin(self, url):
        data = self._http_get(url, referer=self.host + "/", binary=True)
        return data or None

    def _fix(self, u):
        if not u:
            return ""
        u = u.strip()
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("/"):
            return self.host + u
        return u

    def _img_src(self, u):
        # 保留 auth_key 等 query 参数，避免签名失效导致图片为空
        return self._fix(u or "")

    def _proxy_pic(self, u):
        u = self._img_src(u)
        if not u:
            return ""
        if self.pics_direct:
            return u
        try:
            get_proxy = getattr(self, "getProxyUrl", None)
            if callable(get_proxy):
                proxy_base = get_proxy()
                if proxy_base:
                    enc = quote(b64encode(u.encode("utf-8")).decode("utf-8"), safe="")
                    sep = "&" if "?" in proxy_base else "?"
                    return f"{proxy_base}{sep}url={enc}&type=img"
        except Exception:
            pass
        return u

    _IMG_KEY = bytes([102, 53, 100, 57, 54, 53, 100, 102, 55, 53, 51, 51, 54, 50, 55, 48])
    _IMG_IV = bytes([57, 55, 98, 54, 48, 51, 57, 52, 97, 98, 99, 50, 102, 98, 101, 49])

    def _decrypt_img(self, raw):
        if not raw or len(raw) % 16 != 0 or _AES is None:
            return raw
        try:
            pt = _AES.new(self._IMG_KEY, _AES.MODE_CBC, self._IMG_IV).decrypt(raw)
        except Exception:
            return raw
        if not (
            pt[:2] == b"\xff\xd8"
            or pt[:8] == b"\x89PNG\r\n\x1a\n"
            or pt[:4] == b"RIFF"
            or pt[:6] in (b"GIF87a", b"GIF89a")
        ):
            return raw
        pad = pt[-1]
        if 0 < pad <= 16 and pt[-pad:] == bytes([pad]) * pad:
            pt = pt[:-pad]
        if pt[:2] == b"\xff\xd8":
            i = pt.rfind(b"\xff\xd9")
            if i >= 0:
                pt = pt[: i + 2]
        elif pt[:8] == b"\x89PNG\r\n\x1a\n":
            i = pt.rfind(b"IEND")
            if i >= 0:
                pt = pt[: i + 8]
        return pt

    def _img_ct(self, data):
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            return "image/png"
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            return "image/webp"
        if data[:6] in (b"GIF87a", b"GIF89a"):
            return "image/gif"
        return "image/jpeg"

    # ---------- 列表解析（优先 lxml，失败自动回退 regex） ----------
    def _card_lxml(self, card):
        a = card.xpath('.//a[contains(@href,"/detail/") or contains(@href,"/video/")]')
        if not a:
            return None
        a = a[0]
        href = a.get("href", "")
        m = re.search(r"/(?:en/)?(?:detail|video)/(\d+)", href)
        if not m:
            return None
        img = (
            card.xpath(".//img/@data-src")
            or card.xpath(".//img/@data-original")
            or card.xpath(".//img/@data-lazy-src")
            or card.xpath(".//img/@src")
            or [""]
        )[0]
        title = "".join(
            card.xpath('.//*[contains(@class,"hg-drama-card__title")]//text()')
        ).strip()
        if not title:
            title = (a.get("title") or "").strip()
        if not title:
            title = "".join(a.xpath(".//text()")).strip()
        if not title:
            return None
        rem = "".join(
            card.xpath('.//*[contains(@class,"hg-drama-card__episode")]//text()')
        ).strip()
        score = "".join(
            card.xpath('.//*[contains(@class,"hg-drama-card__score")]//text()')
        ).strip()
        if rem and score:
            rem = f"{rem} · {score}"
        elif not rem:
            rem = score
        if not img:
            bg = card.xpath('.//@style[contains(.,"background-image")]')
            if bg:
                bm = re.search(r'url\(["\']?([^"\')]+)["\']?\)', bg[0])
                if bm:
                    img = bm.group(1)
        return {
            "vod_id": m.group(1),
            "vod_name": _html.unescape(title),
            "vod_pic": self._proxy_pic(img),
            "vod_remarks": _html.unescape(rem),
        }

    def _cards_regex(self, html_str):
        out, seen = [], set()
        for m in re.finditer(
            r'<a[^>]+href=["\']([^"\']*/(?:en/)?(?:detail|video)/(\d+)[^"\']*)["\'][^>]*>([\s\S]*?)</a>',
            html_str,
        ):
            _, vid, block = m.group(1), m.group(2), m.group(3)
            if vid in seen:
                continue
            tm = re.search(
                r'class=["\'][^"\']*hg-drama-card__title[^"\']*["\'][^>]*>([\s\S]*?)</',
                block,
            )
            if tm:
                title = re.sub(r"<[^>]+>", "", tm.group(1)).strip()
            else:
                am = re.search(r'title=["\']([^"\']+)["\']', m.group(0))
                title = am.group(1).strip() if am else ""
            if not title:
                continue
            im = re.search(r'<img[^>]+(?:data-src|data-original|data-lazy-src|src)=["\']([^"\']+)["\']', block)
            img = im.group(1) if im else ""
            em = re.search(
                r'class=["\'][^"\']*hg-drama-card__episode[^"\']*["\'][^>]*>([\s\S]*?)</',
                block,
            )
            rem = re.sub(r"<[^>]+>", "", em.group(1)).strip() if em else ""
            seen.add(vid)
            out.append(
                {
                    "vod_id": vid,
                    "vod_name": _html.unescape(title),
                    "vod_pic": self._proxy_pic(img),
                    "vod_remarks": _html.unescape(rem),
                }
            )
        return out

    def _cards(self, html_str, all_grids=False):
        if not html_str:
            return []
        if _etree is not None:
            try:
                tree = _etree.HTML(html_str)
                if tree is not None:
                    card_xp = './/*[contains(@class,"hg-drama-card") and not(contains(@class,"hg-drama-card__"))]'
                    nodes = []
                    if all_grids:
                        for g in tree.xpath('//*[contains(@class,"hg-card-grid")]'):
                            nodes.extend(g.xpath(card_xp))
                    else:
                        grids = tree.xpath('//*[contains(@class,"hg-card-grid")]')
                        if grids:
                            nodes = grids[0].xpath(card_xp)
                        if not nodes:
                            nodes = tree.xpath(
                                '//*[contains(@class,"hg-drama-card") and not(contains(@class,"hg-drama-card__"))]'
                            )
                    out, seen = [], set()
                    for card in nodes:
                        item = self._card_lxml(card)
                        if item and item["vod_id"] not in seen:
                            seen.add(item["vod_id"])
                            out.append(item)
                    if out:
                        return out
            except Exception:
                pass
        return self._cards_regex(html_str)

    def _rank_items(self, html_str):
        if not html_str:
            return []
        if _etree is not None:
            try:
                tree = _etree.HTML(html_str)
                if tree is not None:
                    item_xp = './/*[contains(@class,"hg-rank-item") and not(contains(@class,"hg-rank-item__"))]'
                    lists = tree.xpath('//*[contains(@class,"hg-rank-list")]')
                    nodes = (
                        lists[0].xpath(item_xp)
                        if lists
                        else tree.xpath(
                            '//*[contains(@class,"hg-rank-item") and not(contains(@class,"hg-rank-item__"))]'
                        )
                    )
                    out, seen = [], set()
                    for item in nodes:
                        a = item.xpath(
                            './/a[contains(@href,"/detail/") or contains(@href,"/video/")]'
                        )
                        if not a:
                            continue
                        m = re.search(
                            r"/(?:en/)?(?:detail|video)/(\d+)", a[0].get("href", "")
                        )
                        if not m or m.group(1) in seen:
                            continue
                        seen.add(m.group(1))
                        img = (
                            item.xpath(".//img/@data-src")
                            or item.xpath(".//img/@src")
                            or [""]
                        )[0]
                        title = "".join(
                            item.xpath(
                                './/*[contains(@class,"hg-rank-item__title")]//text()'
                            )
                        ).strip()
                        if not title:
                            title = (a[0].get("title") or "").strip()
                        if not title:
                            continue
                        out.append(
                            {
                                "vod_id": m.group(1),
                                "vod_name": _html.unescape(title),
                                "vod_pic": self._proxy_pic(img),
                                "vod_remarks": _html.unescape(
                                    "".join(
                                        item.xpath(
                                            './/*[contains(@class,"hg-rank-item__tags")]//text()'
                                        )
                                    ).strip()
                                ),
                            }
                        )
                    if out:
                        return out
            except Exception:
                pass
        return self._cards_regex(html_str)

    def _panel_total(self, html_str):
        m = re.search(r'data-panel-total="(\d+)"', html_str or "")
        return int(m.group(1)) if m else 0

    # ---------- 接口 ----------
    def homeContent(self, filter=None):
        vod_list = []
        try:
            vod_list = self._cards(self._get(self.host), all_grids=True)
        except Exception:
            vod_list = []
        return {
            "class": self.categories,
            "list": vod_list,
            "filters": {},
        }

    def homeVideoContent(self):
        try:
            return {"list": self._cards(self._get(self.host), all_grids=True)}
        except Exception:
            return {"list": []}

    def categoryContent(self, tid, pg=1, filter=None, extend=None):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        tid = str(tid).strip("/")
        url = f"{self.host}/{tid}/" if pg == 1 else f"{self.host}/{tid}/{pg}/"
        html_str = ""
        err = ""
        try:
            html_str = self._get(url)
            if not html_str:
                err = "empty response"
        except Exception as e:
            err = str(e)

        if "rank" in tid:
            cards = self._rank_items(html_str) if html_str else []
            limit = 20
        else:
            cards = self._cards(html_str) if html_str else []
            limit = 24

        if not cards:
            preview = (html_str or err).replace("\n", " ").replace("\r", " ")[:120]
            cards = [
                {
                    "vod_id": "debug",
                    "vod_name": f"DEBUG v3 len={len(html_str or '')}",
                    "vod_pic": "",
                    "vod_remarks": preview or "EMPTY",
                }
            ]

        total = self._panel_total(html_str)
        pagecount = max(1, (total + limit - 1) // limit) if total else 9999
        return {
            "page": pg,
            "pagecount": pagecount,
            "limit": limit,
            "total": total or 99999,
            "list": cards,
        }

    def detailContent(self, ids):
        vid = ids[0] if isinstance(ids, (list, tuple)) and ids else ids
        vid = str(vid or "").strip()
        if not vid or vid == "debug":
            return {"list": []}
        html_str = ""
        for path in (f"/video/{vid}/", f"/en/video/{vid}/", f"/detail/{vid}/"):
            candidate = self._get(self.host + path)
            if candidate and ("hg-web-detail" in candidate or "<h1" in candidate):
                html_str = candidate
                break
        if not html_str:
            return {"list": []}

        name = ""
        pic = ""
        desc = ""
        remarks = ""
        score = ""
        meta = ""
        eps = []
        tags = []

        if _etree is not None:
            try:
                tree = _etree.HTML(html_str)
                if tree is not None:
                    name = _html.unescape("".join(tree.xpath("//h1/text()")).strip())
                    pic_l = (
                        tree.xpath('//*[contains(@class,"hg-web-detail__poster")]//img/@data-src')
                        or tree.xpath('//*[contains(@class,"hg-web-detail__poster")]//img/@src')
                    )
                    pic = pic_l[0].strip() if pic_l else ""
                    desc = _html.unescape(
                        "".join(tree.xpath('//*[contains(@class,"hg-web-detail__desc")]//text()')).strip()
                    )
                    remarks = "".join(
                        tree.xpath(
                            '//*[contains(@class,"hg-web-detail__poster")]'
                            '//*[contains(@class,"hg-web-detail__episode")]//text()'
                        )
                    ).strip()
                    score = "".join(
                        tree.xpath('//*[contains(@class,"hg-web-detail__score")]//text()')
                    ).strip()
                    meta = "".join(
                        tree.xpath(
                            '//*[contains(@class,"hg-web-detail__meta")]'
                            '/span[not(contains(@class,"score"))]//text()'
                        )
                    ).strip()
                    for a in tree.xpath('//*[contains(@class,"hg-web-detail__ep-grid")]//a'):
                        href = a.get("href", "")
                        if not href:
                            continue
                        eid = a.get("data-ep-id", "")
                        name_ep = f"第{eid}集" if eid else "".join(a.xpath(".//text()")).strip()
                        eps.append(f"{_html.unescape(name_ep or '播放')}${self._fix(href)}")
                    tags = [
                        _html.unescape(t.strip())
                        for t in tree.xpath(
                            '//*[contains(@class,"hg-web-detail__tags")]'
                            '//*[contains(@class,"hg-tag")]//text()'
                        )
                        if t.strip()
                    ]
            except Exception:
                pass

        if not name:
            hm = re.search(r"<h1[^>]*>([\s\S]*?)</h1>", html_str)
            if hm:
                name = _html.unescape(re.sub(r"<[^>]+>", "", hm.group(1))).strip()
        if not name:
            return {"list": []}

        if not eps:
            eps = [f"第1集${self.host}/video/{vid}/"]

        info = {
            "vod_id": vid,
            "vod_name": name,
            "vod_pic": self._proxy_pic(pic),
            "vod_play_from": "黄果短剧",
            "vod_play_url": "#".join(eps),
            "vod_content": desc,
        }
        if remarks:
            info["vod_remarks"] = remarks
        elif score:
            info["vod_remarks"] = f"{score}分"
        if tags:
            info["vod_class"] = ",".join(tags)
        ym = re.search(r"(20\d{2})-\d{2}-\d{2}", meta or "")
        if ym:
            info["vod_year"] = ym.group(1)
        return {"list": [info]}

    def searchContent(self, key, quick=False, pg="1"):
        try:
            pg = int(pg or 1)
        except Exception:
            pg = 1
        url = f"{self.host}/search/video/{quote(str(key))}/"
        try:
            return {"list": self._cards(self._get(url)), "page": pg}
        except Exception:
            return {"list": [], "page": pg}

    def playerContent(self, flag, id, vipFlags=None):
        if isinstance(id, (list, tuple)):
            id = id[0] if id else ""
        url = self._fix(str(id or ""))
        play = ""
        html_str = self._get(url, referer=self.host)
        if html_str:
            mm = re.search(
                r'<script id="videoInitialData" type="application/json">([\s\S]*?)</script>',
                html_str,
            )
            if mm:
                try:
                    data = json.loads(mm.group(1))
                except Exception:
                    data = {}
                if isinstance(data, dict):
                    em = re.search(r"/ep-(\d+)/", url)
                    ep = str(em.group(1)) if em else "1"
                    srcs = data.get("epPlaySrcs") or {}
                    play = (
                        srcs.get(ep)
                        or data.get("videoSrc")
                        or data.get("playUrl")
                        or ""
                    )
            if not play:
                for pat in (
                    r'"(?:playUrl|videoSrc|m3u8|url)"\s*:\s*"(https?://[^"]+\.(?:m3u8|mp4)[^"]*)"',
                    r'(https?://[^"\']+\.m3u8[^"\']*)',
                    r'(https?://[^"\']+\.mp4[^"\']*)',
                ):
                    m = re.search(pat, html_str)
                    if m:
                        play = m.group(1)
                        break
        if play:
            play = play.replace("\\u0026", "&").replace("\\/", "/")
            if not play.startswith("http"):
                mm2 = re.search(r'(https?://[^\s"\']+)', play)
                play = mm2.group(1) if mm2 else ""
        header = {
            "User-Agent": self.headers.get("User-Agent", "Mozilla/5.0"),
            "Referer": self.host + "/",
        }
        if play:
            return {"parse": 0, "url": play, "header": header}
        return {"parse": 1, "url": url, "header": header}

    def localProxy(self, param):
        try:
            if param and param.get("type") == "img":
                raw = param.get("url", "") or ""
                if raw:
                    url = b64decode(unquote(raw).encode("utf-8")).decode("utf-8")
                    url = self._img_src(url)
                    if url:
                        raw_bin = self._get_bin(url)
                        if raw_bin:
                            data = self._decrypt_img(raw_bin)
                            return [200, self._img_ct(data), data]
        except Exception:
            pass
        return None

    def isVideoFormat(self, url):
        u = str(url or "").lower()
        return ".m3u8" in u or ".mp4" in u
