# -*- coding: utf-8 -*-
"""
黄果短剧 TVBox/影视仓 爬虫 (修复 + 调试版)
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
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Cookie": "hg_age=1; hg_lang=zh-hans",
            "Referer": self.host + "/",
        }
        ext = extend or ""
        self.pics_direct = "direct=1" in ext or "direct=1" in str(ext)
        self.categories = [
            {"type_id": "ai-duanju", "type_name": "AI成人短剧"},
            {"type_id": "ai-manju", "type_name": "AI成人漫剧"},
            {"type_id": "ai-huanlian", "type_name": "AI换脸"},
            {"type_id": "ai-mogai", "type_name": "AI魔改"},
            {"type_id": "ranks/hot", "type_name": "排行榜"},
            {"type_id": "newest", "type_name": "最近上新"},
        ]

    # ---------- 基础 ----------
    def _get(self, url, referer=None, asjson=False):
        headers = dict(self.headers)
        if referer:
            headers["Referer"] = referer
        for i in range(3):
            try:
                r = self.fetch(url, headers=headers, timeout=20, verify=False)
                if not asjson:
                    return (
                        r.text
                        if hasattr(r, "text")
                        else (r.content.decode("utf-8", "ignore") if hasattr(r, "content") else str(r))
                    )
                try:
                    return r.json()
                except Exception:
                    return {}
            except Exception:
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
            enc = quote(b64encode(u.encode("utf-8")).decode("utf-8"), safe="")
            return f"{self.getProxyUrl()}&url={enc}&type=img"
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
                if getattr(r, "status_code", 200) == 200:
                    return r.content
            except Exception:
                if i == 2:
                    break
                time.sleep(1)
        return None

    # ---------- 列表解析（关键：排除 __ 子节点） ----------
    def _card(self, card):
        a = card.xpath('.//a[contains(@href,"/detail/") or contains(@href,"/video/")]')
        if not a:
            return None
        a = a[0]
        href = a.get("href", "")
        m = re.search(r"/(?:en/)?(?:detail|video)/(\d+)", href)
        if not m:
            return None
        img = (card.xpath(".//img/@data-src") or card.xpath(".//img/@src") or [""])[0]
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
        return {
            "vod_id": m.group(1),
            "vod_name": title,
            "vod_pic": self._proxy_pic(img),
            "vod_remarks": rem,
        }

    def _cards(self, html, all_grids=False):
        if not html:
            return []
        tree = etree.HTML(html)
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
        return out

    def _rank_items(self, html):
        if not html:
            return []
        tree = etree.HTML(html)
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
                a = item.xpath('.//a[contains(@href,"/detail/") or contains(@href,"/video/")]')
                if not a:
                    continue
                m = re.search(r"/(?:en/)?(?:detail|video)/(\d+)", a[0].get("href", ""))
                if not m or m.group(1) in seen:
                    continue
                seen.add(m.group(1))
                img = (item.xpath(".//img/@data-src") or item.xpath(".//img/@src") or [""])[0]
                title = "".join(
                    item.xpath('.//*[contains(@class,"hg-rank-item__title")]//text()')
                ).strip()
                if not title:
                    title = (a[0].get("title") or "").strip()
                if not title:
                    continue
                out.append(
                    {
                        "vod_id": m.group(1),
                        "vod_name": title,
                        "vod_pic": self._proxy_pic(img),
                        "vod_remarks": "".join(
                            item.xpath(
                                './/*[contains(@class,"hg-rank-item__tags")]//text()'
                            )
                        ).strip(),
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
        return {
            "class": self.categories,
            "list": self._cards(self._get(self.host), all_grids=True),
            "filters": {},
        }

    def homeVideoContent(self):
        return {"list": self._cards(self._get(self.host), all_grids=True)}

    def categoryContent(self, tid, pg, filter, extend):
        pg = int(pg or 1)
        tid = str(tid).strip("/")
        url = f"{self.host}/{tid}/" if pg == 1 else f"{self.host}/{tid}/{pg}/"
        err = ""
        html = ""
        code = ""
        try:
            r = self.fetch(url, headers=self.headers, timeout=20, verify=False)
            code = str(getattr(r, "status_code", "?"))
            html = (
                r.text
                if hasattr(r, "text")
                else (r.content.decode("utf-8", "ignore") if hasattr(r, "content") else str(r))
            )
        except Exception as e:
            err = str(e)

        if "rank" in tid:
            cards = self._rank_items(html) if html else []
            limit = 20
        else:
            cards = self._cards(html) if html else []
            limit = 24

        # 如果依然为空，显示调试卡片以便直接看到状态码 / HTML 预览 / 报错
        if not cards:
            preview = (html or err).replace("\n", " ").replace("\r", " ")[:120]
            cards = [
                {
                    "vod_id": "debug",
                    "vod_name": f"DEBUG code={code} len={len(html or '')}",
                    "vod_pic": "",
                    "vod_remarks": preview or "EMPTY",
                }
            ]

        total = self._panel_total(html)
        pagecount = max(1, (total + limit - 1) // limit) if total else 9999
        return {
            "page": pg,
            "pagecount": pagecount,
            "limit": limit,
            "total": total or 99999,
            "list": cards,
        }

    def detailContent(self, ids):
        vid = str(ids[0])
        html = ""
        for path in (f"/video/{vid}/", f"/en/video/{vid}/", f"/detail/{vid}/"):
            candidate = self._get(self.host + path)
            if candidate and ("hg-web-detail" in candidate or "<h1" in candidate):
                html = candidate
                break
        result = {"list": []}
        if not html:
            return result
        tree = etree.HTML(html)
        if tree is None:
            return result
        name = "".join(tree.xpath("//h1/text()")).strip()
        if not name:
            return result
        pic_l = tree.xpath(
            '//*[contains(@class,"hg-web-detail__poster")]//img/@data-src'
        )
        if not pic_l:
            pic_l = tree.xpath(
                '//*[contains(@class,"hg-web-detail__poster")]//img/@src'
            )
        pic = pic_l[0].strip() if pic_l else ""
        desc = "".join(
            tree.xpath('//*[contains(@class,"hg-web-detail__desc")]//text()')
        ).strip()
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

        eps = []
        for a in tree.xpath('//*[contains(@class,"hg-web-detail__ep-grid")]//a'):
            href = a.get("href", "")
            if not href:
                continue
            eid = a.get("data-ep-id", "")
            name_ep = f"第{eid}集" if eid else "".join(a.xpath(".//text()")).strip()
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
        url = f"{self.host}/search/video/{quote(key)}/"
        return {"list": self._cards(self._get(url)), "page": int(pg or 1)}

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
                    play = srcs.get(ep) or data.get("videoSrc") or data.get("playUrl") or ""
            if not play:
                for pat in (
                    r'"(?:playUrl|videoSrc|m3u8|url)"\s*:\s*"(https?://[^"]+\.(?:m3u8|mp4)[^"]*)"',
                    r'(https?://[^"\']+\.m3u8[^"\']*)',
                    r'(https?://[^"\']+\.mp4[^"\']*)',
                ):
                    m = re.search(pat, html)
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
        u = url or ""
        return ".m3u8" in u or ".mp4" in u
