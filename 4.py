# -*- coding: utf-8 -*-
"""
黄果短剧 TVBox/影视仓 爬虫 (patched)
域名: https://q5a1.yhanwnftm.cc
"""
import re
import sys
import json
import time
from base64 import b64encode, b64decode
from urllib.parse import quote, unquote
from lxml import etree

try:
    import urllib3
    urllib3.disable_warnings()
except Exception:
    pass

try:
    from Crypto.Cipher import AES as _AES
except Exception:
    _AES = None

sys.path.append("..")
from base.spider import Spider


class Spider(Spider):
    def getName(self):
        return "黄果短剧"

    def init(self, extend=""):
        # 直链域名，失效时改这里
        self.host = "https://q5a1.yhanwnftm.cc"
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Linux; Android 13; Mobile) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Mobile Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": self.host + "/",
        }
        ext = str(extend or "")
        self.pics_direct = "direct=1" in ext
        self.debug = "debug=1" in ext
        self.last_error = ""
        self.categories = [
            {"type_id": "ai-duanju", "type_name": "AI成人短剧"},
            {"type_id": "ai-manju", "type_name": "AI成人漫剧"},
            {"type_id": "ai-huanlian", "type_name": "AI换脸"},
            {"type_id": "ai-mogai", "type_name": "AI魔改"},
            {"type_id": "ranks/hot", "type_name": "排行榜"},
            {"type_id": "newest", "type_name": "最近上新"},
        ]

    def _log(self, msg):
        if self.debug:
            try:
                print(f"[黄果短剧] {msg}")
            except Exception:
                pass

    # ---------- 基础 ----------
    def _extract_text(self, r):
        if r is None:
            return ""
        if isinstance(r, str):
            return r
        if isinstance(r, (bytes, bytearray)):
            return bytes(r).decode("utf-8", "ignore")
        if isinstance(r, (tuple, list)) and r:
            return self._extract_text(r[0])
        if hasattr(r, "text") and isinstance(r.text, str):
            return r.text
        if hasattr(r, "content"):
            c = r.content
            if isinstance(c, (bytes, bytearray)):
                return bytes(c).decode("utf-8", "ignore")
            if isinstance(c, str):
                return c
        return str(r)

    def _get(self, url, referer=None, asjson=False):
        headers = dict(self.headers)
        if referer:
            headers["Referer"] = referer
        for i in range(3):
            try:
                r = self.fetch(url, headers=headers, timeout=20, verify=False)
                if asjson:
                    if hasattr(r, "json"):
                        try:
                            return r.json()
                        except Exception:
                            pass
                    txt = self._extract_text(r).strip()
                    if txt:
                        try:
                            return json.loads(txt)
                        except Exception:
                            return {}
                    return {}
                txt = self._extract_text(r)
                if txt:
                    return txt
            except Exception as e:
                self.last_error = f"GET {url} err: {e}"
                self._log(self.last_error)
                if i == 2:
                    break
                time.sleep(1.2)
        return {} if asjson else ""

    def _fix(self, u):
        if not u:
            return ""
        u = u.strip()
        if u.startswith("//"):
            return "https:" + u
        if u.startswith("/"):
            return self.host + u
        if not u.startswith("http"):
            return self.host.rstrip("/") + "/" + u.lstrip("/")
        return u

    def _img_src(self, u):
        u = self._fix(u or "")
        if u.startswith("http") and "?" in u:
            u = re.sub(r"\?.*", "", u)
        return u

    def _proxy_pic(self, u):
        u = self._img_src(u)
        if not u:
            return ""
        if self.pics_direct:
            return u
        try:
            proxy = self.getProxyUrl()
            if not proxy:
                return u
            sep = "&" if "?" in proxy else "?"
            enc = quote(b64encode(u.encode("utf-8")).decode("utf-8"), safe="")
            return f"{proxy}{sep}url={enc}&type=img"
        except Exception:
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

    def _get_bin(self, url):
        headers = dict(self.headers)
        for i in range(3):
            try:
                r = self.fetch(url, headers=headers, timeout=15, verify=False)
                status = getattr(r, "status_code", 200)
                if status == 200:
                    if hasattr(r, "content") and isinstance(r.content, (bytes, bytearray)):
                        return bytes(r.content)
                    if isinstance(r, (bytes, bytearray)):
                        return bytes(r)
            except Exception as e:
                self._log(f"BIN {url} err: {e}")
                if i == 2:
                    break
                time.sleep(1)
        return None

    # ---------- 列表解析（关键：排除 __ 子节点 + 多层兜底） ----------
    def _first_img(self, node):
        for xp in (
            ".//img/@data-src",
            ".//img/@data-original",
            ".//img/@data-lazy-src",
            ".//img/@src",
        ):
            vals = node.xpath(xp)
            for v in vals:
                v = (v or "").strip()
                if v and not v.startswith("data:image"):
                    return v
        return ""

    def _card(self, card):
        a_list = card.xpath('.//a[contains(@href,"/detail/") or contains(@href,"/video/")]')
        if not a_list and card.tag == "a":
            a_list = [card]
        if not a_list:
            return None
        a = a_list[0]
        href = a.get("href", "") or ""
        m = re.search(r"/(?:detail|video)/(\d+)", href)
        if not m:
            return None
        vid = m.group(1)
        img = self._first_img(card)
        title = " ".join(
            t.strip()
            for t in card.xpath('.//*[contains(@class,"hg-drama-card__title")]//text()')
            if t.strip()
        ).strip()
        if not title:
            title = (a.get("title") or a.get("aria-label") or "").strip()
        if not title:
            imgs = card.xpath(".//img/@alt")
            if imgs:
                title = (imgs[0] or "").strip()
        if not title:
            title = " ".join(t.strip() for t in card.xpath(".//text()") if t.strip()).strip()
        if not title:
            title = f"短剧 {vid}"

        rem = " ".join(
            t.strip()
            for t in card.xpath('.//*[contains(@class,"hg-drama-card__episode")]//text()')
            if t.strip()
        ).strip()
        score = " ".join(
            t.strip()
            for t in card.xpath('.//*[contains(@class,"hg-drama-card__score")]//text()')
            if t.strip()
        ).strip()
        if rem and score:
            rem = f"{rem} · {score}"
        elif not rem:
            rem = score

        return {
            "vod_id": vid,
            "vod_name": title,
            "vod_pic": self._proxy_pic(img),
            "vod_remarks": rem,
        }

    def _cards(self, html, all_grids=False):
        if not html:
            self._log("empty html")
            return []
        try:
            tree = etree.HTML(html)
        except Exception as e:
            self._log(f"HTML parse err: {e}")
            return []
        if tree is None:
            return []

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

        # 兜底：若 class 改版，直接抓 detail/video 链接容器
        if not nodes:
            nodes = tree.xpath('//a[contains(@href,"/detail/") or contains(@href,"/video/")]')

        out, seen = [], set()
        for card in nodes:
            try:
                item = self._card(card)
                if not item or item["vod_id"] in seen:
                    continue
                seen.add(item["vod_id"])
                out.append(item)
            except Exception:
                continue

        self._log(f"parsed cards: {len(out)}")
        return out

    def _rank_items(self, html):
        if not html:
            return []
        try:
            tree = etree.HTML(html)
        except Exception:
            return []
        if tree is None:
            return []

        item_xp = './/*[contains(@class,"hg-rank-item") and not(contains(@class,"hg-rank-item__"))]'
        lists = tree.xpath('//*[contains(@class,"hg-rank-list")]')
        nodes = lists[0].xpath(item_xp) if lists else tree.xpath(
            '//*[contains(@class,"hg-rank-item") and not(contains(@class,"hg-rank-item__"))]'
        )
        out, seen = [], set()
        for item in nodes:
            try:
                a_list = item.xpath('.//a[contains(@href,"/detail/") or contains(@href,"/video/")]')
                if not a_list:
                    continue
                href = a_list[0].get("href", "") or ""
                m = re.search(r"/(?:detail|video)/(\d+)", href)
                if not m or m.group(1) in seen:
                    continue
                seen.add(m.group(1))
                img = self._first_img(item)
                title = " ".join(
                    t.strip()
                    for t in item.xpath('.//*[contains(@class,"hg-rank-item__title")]//text()')
                    if t.strip()
                ).strip()
                if not title:
                    title = (a_list[0].get("title") or "").strip()
                if not title:
                    continue
                remarks = " ".join(
                    t.strip()
                    for t in item.xpath('.//*[contains(@class,"hg-rank-item__tags")]//text()')
                    if t.strip()
                ).strip()
                out.append(
                    {
                        "vod_id": m.group(1),
                        "vod_name": title,
                        "vod_pic": self._proxy_pic(img),
                        "vod_remarks": remarks,
                    }
                )
            except Exception:
                continue
        return out

    def _panel_total(self, html):
        m = re.search(r'data-panel-total="(\d+)"', html or "")
        return int(m.group(1)) if m else 0

    # ---------- 接口 ----------
    def homeContent(self, filter):
        html = self._get(self.host.rstrip("/") + "/")
        cards = self._cards(html, all_grids=True)
        # 若首页无卡片，尝试用首个分类兜底，避免 hub 永远显示 Nothing here
        if not cards and self.categories:
            first_tid = self.categories[0]["type_id"]
            cards = self._cards(self._get(f"{self.host}/{first_tid}/"), all_grids=True)
        return {
            "class": self.categories,
            "list": cards,
            "filters": {},
        }

    def homeVideoContent(self):
        return {"list": self._cards(self._get(self.host.rstrip("/") + "/"), all_grids=True)}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        tid = str(tid).strip("/")
        url = f"{self.host}/{tid}/" if pg == 1 else f"{self.host}/{tid}/{pg}/"
        html = self._get(url)
        if "rank" in tid:
            cards = self._rank_items(html) or self._cards(html, all_grids=True)
            return {
                "page": pg,
                "pagecount": 9999,
                "limit": 20,
                "total": 99999,
                "list": cards,
            }
        cards = self._cards(html, all_grids=True)
        total = self._panel_total(html)
        pagecount = max(1, (total + 23) // 24) if total else 9999
        return {
            "page": pg,
            "pagecount": pagecount,
            "limit": 24,
            "total": total or 99999,
            "list": cards,
        }

    def detailContent(self, ids):
        vid = str(ids[0])
        html = self._get(f"{self.host}/detail/{vid}/")
        result = {"list": []}
        if not html:
            return result
        tree = etree.HTML(html)
        if tree is None:
            return result
        name = " ".join(t.strip() for t in tree.xpath("//h1//text()") if t.strip()).strip()
        if not name:
            name = f"短剧 {vid}"

        pic = self._first_img(tree)
        desc = " ".join(
            t.strip()
            for t in tree.xpath('//*[contains(@class,"hg-web-detail__desc")]//text()')
            if t.strip()
        ).strip()
        remarks = " ".join(
            t.strip()
            for t in tree.xpath(
                '//*[contains(@class,"hg-web-detail__poster")]'
                '//*[contains(@class,"hg-web-detail__episode")]//text()'
            )
            if t.strip()
        ).strip()
        score = " ".join(
            t.strip()
            for t in tree.xpath('//*[contains(@class,"hg-web-detail__score")]//text()')
            if t.strip()
        ).strip()
        meta = " ".join(
            t.strip()
            for t in tree.xpath(
                '//*[contains(@class,"hg-web-detail__meta")]'
                '/span[not(contains(@class,"score"))]//text()'
            )
            if t.strip()
        ).strip()

        eps = []
        for a in tree.xpath('//*[contains(@class,"hg-web-detail__ep-grid")]//a'):
            href = a.get("href", "")
            if not href:
                continue
            eid = a.get("data-ep-id", "")
            name_ep = f"第{eid}集" if eid else " ".join(t.strip() for t in a.xpath(".//text()") if t.strip()).strip()
            if not name_ep:
                name_ep = "播放"
            eps.append(f"{name_ep}${self._fix(href)}")

        if not eps:
            play = tree.xpath('//*[contains(@class,"hg-web-detail__play")]/@href')
            if play:
                eps = [f"第1集${self._fix(play[0])}"]
            else:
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
        tags = [
            t.strip()
            for t in tree.xpath(
                '//*[contains(@class,"hg-web-detail__tags")]'
                '//*[contains(@class,"hg-tag")]//text()'
            )
            if t.strip()
        ]
        if tags:
            info["vod_class"] = ",".join(tags)
        ym = re.search(r"(20\d{2})-\d{2}-\d{2}", meta or "")
        if ym:
            info["vod_year"] = ym.group(1)
        result["list"].append(info)
        return result

    def searchContent(self, key, quick, pg="1"):
        url = f"{self.host}/search/video/{quote(str(key))}/"
        return {"list": self._cards(self._get(url), all_grids=True), "page": int(pg or 1)}

    def playerContent(self, flag, id, vipFlags):
        url = self._fix(id)
        play = ""
        html = self._get(url, referer=self.host)
        if html:
            mm = re.search(
                r'<script id="videoInitialData" type="application/json">(.*?)</script>',
                html,
                re.S,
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
                    play = srcs.get(ep) or data.get("videoSrc") or ""
            if not play:
                m = re.search(r'(https?://[^"\']+\.m3u8[^"\']*)', html)
                if m:
                    play = m.group(1)
                else:
                    m = re.search(r'(https?://[^"\']+\.mp4[^"\']*)', html)
                    if m:
                        play = m.group(1)
        if play:
            play = play.replace("\\u0026", "&").replace("\\/", "/")
            if not play.startswith("http"):
                mm2 = re.search(r'(https?://[^\s"\']+)', play)
                play = mm2.group(1) if mm2 else ""
        header = {
            "User-Agent": self.headers.get("User-Agent", "Mozilla/5.0"),
            "Referer": self.host + "/",
        }
        return {"parse": 0, "url": play, "header": header}

    def localProxy(self, param):
        try:
            if param and param.get("type") == "img":
                raw = param.get("url", "") or ""
                if raw:
                    url = b64decode(unquote(raw).encode("utf-8")).decode("utf-8")
                    url = self._img_src(url)
                    if url:
                        data_bin = self._get_bin(url)
                        if data_bin:
                            data = self._decrypt_img(data_bin)
                            return [200, self._img_ct(data), data]
        except Exception:
            pass
        return None

    def isVideoFormat(self, url):
        u = url or ""
        return ".m3u8" in u or ".mp4" in u

