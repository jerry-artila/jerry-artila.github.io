#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
《晨興聖言》Markdown 自動化擷取與驗證管線 (Morning Revival Fetcher)
遵循《專案規格.md》(SRS 3.0) 規範：
  1. Fetch: 自淡水會所來源網站（或本地快取檔）擷取最新週次內容
  2. Parse: 結構化解析特會名稱、週次、經文、完整 1～5 層綱目與每日信息（忠實保留原文出處與參讀）
  3. Export: 依 <特會名稱>/<第X週>/ 輸出 9 個獨立 .md 檔案（index.md、本週讀經.md、綱目.md、週一.md ～ 週六.md）並維護 series.json
  4. Validate: 執行品管驗證，檢查檔案完整性、結構正確性與雜訊排除
"""

import sys
import re
import ssl
import json
import argparse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

# 解決 Windows 主控台預設編碼無法輸出 Unicode 符號的問題
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

DEFAULT_SOURCE_URL = "https://churchintamsui.wixsite.com/index/morning-revival"
BIBLE_BASE_URL = "https://line.twgbr.org/recoveryversion/bible/"
DAYS = ["週一", "週二", "週三", "週四", "週五", "週六"]
EXPECTED_MD_FILES = ["index.md", "本週讀經.md", "綱目.md"] + [f"{d}.md" for d in DAYS]
BACK_TO_TOP_HTML = '<a href="#top" class="back-to-top" aria-label="回到頂部" title="回到頂部">↑</a>'

# 恢復本聖經 66 卷對照表：(檔案代碼, 全名, 簡稱, 別名串列)
BIBLE_BOOKS = [
    ("01", "創世記", "創", []),
    ("02", "出埃及記", "出", []),
    ("03", "利未記", "利", []),
    ("04", "民數記", "民", []),
    ("05", "申命記", "申", []),
    ("06", "約書亞記", "書", []),
    ("07", "士師記", "士", []),
    ("08", "路得記", "得", []),
    ("09", "撒母耳記上", "撒上", []),
    ("10", "撒母耳記下", "撒下", []),
    ("11", "列王紀上", "王上", []),
    ("12", "列王紀下", "王下", []),
    ("13", "歷代志上", "代上", []),
    ("14", "歷代志下", "代下", []),
    ("15", "以斯拉記", "拉", []),
    ("16", "尼希米記", "尼", []),
    ("17", "以斯帖記", "斯", []),
    ("18", "約伯記", "伯", []),
    ("19", "詩篇", "詩", []),
    ("20", "箴言", "箴", []),
    ("21", "傳道書", "傳", []),
    ("22", "雅歌", "歌", []),
    ("23", "以賽亞書", "賽", []),
    ("24", "耶利米書", "耶", []),
    ("25", "耶利米哀歌", "哀", []),
    ("26", "以西結書", "結", []),
    ("27", "但以理書", "但", []),
    ("28", "何西阿書", "何", []),
    ("29", "約珥書", "珥", []),
    ("30", "阿摩司書", "摩", []),
    ("31", "俄巴底亞書", "俄", []),
    ("32", "約拿書", "拿", []),
    ("33", "彌迦書", "彌", []),
    ("34", "那鴻書", "鴻", []),
    ("35", "哈巴谷書", "哈", []),
    ("36", "西番雅書", "番", []),
    ("37", "哈該書", "該", []),
    ("38", "撒迦利亞書", "亞", []),
    ("39", "瑪拉基書", "瑪", []),
    ("40", "馬太福音", "太", []),
    ("41", "馬可福音", "可", []),
    ("42", "路加福音", "路", []),
    ("43", "約翰福音", "約", []),
    ("44", "使徒行傳", "徒", []),
    ("45", "羅馬書", "羅", []),
    ("46", "哥林多前書", "林前", []),
    ("47", "哥林多後書", "林後", []),
    ("48", "加拉太書", "加", []),
    ("49", "以弗所書", "弗", []),
    ("50", "腓立比書", "腓", []),
    ("51", "歌羅西書", "西", []),
    ("52", "帖撒羅尼迦前書", "帖前", []),
    ("53", "帖撒羅尼迦後書", "帖後", []),
    ("54", "提摩太前書", "提前", []),
    ("55", "提摩太後書", "提後", []),
    ("56", "提多書", "多", []),
    ("57", "腓利門書", "門", []),
    ("58", "希伯來書", "來", []),
    ("59", "雅各書", "雅", []),
    ("60", "彼得前書", "彼前", []),
    ("61", "彼得後書", "彼後", []),
    ("62", "約翰一書", "約壹", ["約一"]),
    ("63", "約翰二書", "約貳", ["約二"]),
    ("64", "約翰三書", "約叁", ["約參", "約三"]),
    ("65", "猶大書", "猶", []),
    ("66", "啟示錄", "啟", ["啓", "啓示錄"]),
]
SINGLE_CHAPTER_BOOK_CODES = {"31", "57", "63", "64", "65"}
BIBLE_BOOK_BY_CODE = {code: (code, full, abbr) for code, full, abbr, _ in BIBLE_BOOKS}
BIBLE_BOOK_MATCHERS = sorted(
    [
        (alias, code)
        for code, full, abbr, aliases in BIBLE_BOOKS
        for alias in ([full, abbr] + aliases)
    ],
    key=lambda x: len(x[0]),
    reverse=True,
)

SITE_NOISE_KEYWORDS = [
    "新北市召會淡水會所",
    "電話：02-2621-5041",
    "傳真：02-2625-5902",
    "tschurch@ms37.hinet.net",
    "瀏覽本網站若發生異常",
    "本網站是在 Wix 建立",
    "Use tab to navigate through the menu items",
    "bottom of page",
    "top of page",
]

CN_NUM_CHARS = "壹貳叁參肆伍陸柒捌玖拾"
CN_ITEM_NUMS = "一二三四五六七八九十"


# ==============================================================================
# 1. 網頁擷取與 HTML 結構解析器 (Fetcher & Structured Extractor)
# ==============================================================================
def fetch_source_html(url: str) -> str:
    """自目標網址抓取原始 HTML，具備 SSL 容錯與 User-Agent 標頭"""
    print(f"🌐 正在從來源網址擷取資料: {url}")
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            )
        },
    )
    with urllib.request.urlopen(req, context=ctx, timeout=30) as resp:
        content = resp.read().decode("utf-8", errors="ignore")
    print(f"✅ 成功擷取 HTML 內容 (大小: {len(content):,} bytes)")
    return content


def normalize_text(text: str) -> str:
    """清除 Wix 常見零寬字元與多餘空白，忠實保留原文文字與標點"""
    text = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", text)
    text = text.replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


class StructuredBlockExtractor(HTMLParser):
    """追蹤 HTML 區塊標籤與 <ol>/<ul> 巢狀清單深度的文字提取器"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks = []  # list of {"text": str, "list_stack": tuple[tuple[str, int], ...]}
        self.current = []
        self.ignore_depth = 0
        self.list_stack = []  # list of {"tag": "ol"|"ul", "count": int}
        self.ignore_tags = {"script", "style", "noscript"}
        self.block_tags = {
            "p", "div", "h1", "h2", "h3", "h4", "h5", "h6",
            "li", "br", "tr", "td", "section", "article", "header", "footer",
        }

    def handle_starttag(self, tag, attrs):
        if tag in self.ignore_tags:
            self.ignore_depth += 1
            return
        if self.ignore_depth > 0:
            return

        if tag in ("ol", "ul"):
            self._flush()
            self.list_stack.append({"tag": tag, "count": 0})
        elif tag == "li":
            self._flush()
            if self.list_stack:
                self.list_stack[-1]["count"] += 1
        elif tag in self.block_tags:
            self._flush()

    def handle_endtag(self, tag):
        if tag in self.ignore_tags:
            self.ignore_depth = max(0, self.ignore_depth - 1)
            return
        if self.ignore_depth > 0:
            return

        if tag in ("ol", "ul"):
            self._flush()
            if self.list_stack:
                self.list_stack.pop()
        elif tag in self.block_tags:
            self._flush()

    def handle_data(self, data):
        if self.ignore_depth == 0:
            self.current.append(data)

    def _flush(self):
        if not self.current:
            return
        raw = "".join(self.current)
        self.current = []
        stack_snap = tuple((item["tag"], item["count"]) for item in self.list_stack)
        for sub in raw.splitlines():
            cleaned = normalize_text(sub)
            if cleaned:
                self.blocks.append({"text": cleaned, "list_stack": stack_snap})


def extract_structured_blocks(html_content: str) -> list:
    extractor = StructuredBlockExtractor()
    extractor.feed(html_content)
    extractor._flush()
    return extractor.blocks


# ==============================================================================
# 2. 結構化資料解析器 (Parser)
# ==============================================================================
def extract_series_info(training_info: str) -> tuple:
    """從特會／訓練標題擷取 (series_title, series_slug, training_prefix)"""
    raw = (training_info or "").strip()
    m_quote = re.search(r"[『「]([^』」]+)[』」]", raw)
    if m_quote:
        series_title = m_quote.group(1).strip()
        training_prefix = raw[:m_quote.start()].strip(" 、，。：:")
    elif raw:
        series_title = raw
        training_prefix = ""
    else:
        series_title = "晨興聖言"
        training_prefix = ""

    series_slug = re.sub(r"[、，。：:「」『』/\\*?<>|\"'\s]+", "", series_title).strip()
    if not series_slug:
        series_slug = "晨興聖言"
    return series_title, series_slug, training_prefix


def chinese_week_to_int(week_str: str) -> int:
    """將『第一週』、『第十二週』等週次字串轉為整數以便排序"""
    m = re.search(r"第([一二三四五六七八九十0-9]+)週", week_str)
    if not m:
        return 999
    s = m.group(1)
    if s.isdigit():
        return int(s)
    cn_map = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
    if s == "十":
        return 10
    if s.startswith("十"):
        return 10 + cn_map.get(s[1:], 0)
    if s.endswith("十"):
        return cn_map.get(s[:-1], 1) * 10
    if "十" in s:
        parts = s.split("十")
        return cn_map.get(parts[0], 1) * 10 + cn_map.get(parts[1], 0)
    return cn_map.get(s, 999)


def is_day_heading(text: str, week_str: str = None, day_name: str = None) -> bool:
    """判斷是否為每日進度標題（如『第一週 • 週一』、『第六週■週一』）"""
    w_pat = re.escape(week_str) if week_str else r"第[一二三四五六七八九十0-9]+週"
    d_pat = re.escape(day_name) if day_name else r"週[一二三四五六]"
    return bool(re.search(rf"^{w_pat}\s*[•■・‧·]\s*{d_pat}$", text))


def _merge_split_outline_blocks(raw_blocks: list) -> list:
    """合併因 HTML 標籤切斷的單獨大點或中點序號（如『二』與『、...』分屬不同區塊）"""
    merged = []
    skip_until = -1
    for idx, blk in enumerate(raw_blocks):
        if idx <= skip_until:
            continue
        txt = blk["text"]
        lstack = blk["list_stack"]

        # 單獨大點序號（如 壹、貳、第壹大點）
        m_l1_alone = re.match(rf"^(第?[{CN_NUM_CHARS}]大?點?)[、\s]*$", txt)
        if m_l1_alone and not lstack:
            look = idx + 1
            while look < len(raw_blocks):
                nxt = raw_blocks[look]["text"]
                if not nxt or nxt == "、":
                    look += 1
                    continue
                if nxt.startswith("【週"):
                    break
                nxt_clean = nxt[1:].strip() if nxt.startswith("、") else nxt
                merged.append({"text": f"{m_l1_alone.group(1)}、{nxt_clean}", "list_stack": lstack})
                skip_until = look
                break
            else:
                merged.append(blk)
            if skip_until >= look:
                continue

        # 單獨中點序號（如 一、二、三）
        m_l2_alone = re.match(rf"^([{CN_ITEM_NUMS}]+)[、\s]*$", txt)
        if m_l2_alone and not lstack and not txt.startswith("第"):
            look = idx + 1
            while look < len(raw_blocks):
                nxt = raw_blocks[look]["text"]
                if not nxt or nxt == "、":
                    look += 1
                    continue
                if nxt.startswith("【週"):
                    break
                nxt_clean = nxt[1:].strip() if nxt.startswith("、") else nxt
                merged.append({"text": f"{m_l2_alone.group(1)}、{nxt_clean}", "list_stack": lstack})
                skip_until = look
                break
            else:
                merged.append(blk)
            if skip_until >= look:
                continue

        merged.append(blk)
    return merged


def parse_outline_entries(raw_blocks: list) -> list:
    """
    將綱目區塊解析為保留 1～5 層全部層級與每日進度標記的結構化串列。
    每個 entry 為 dict:
      - {"type": "day_marker", "text": "【週一】"}
      - {"type": "l1", "num": "壹、", "text": "..."}
      - {"type": "l2", "num": "一、", "text": "..."}
      - {"type": "l3", "num": 1, "text": "..."}
      - {"type": "l4", "marker": "a.", "text": "..."}
      - {"type": "l5", "marker": "(一)", "text": "..."}
    """
    blocks = _merge_split_outline_blocks(raw_blocks)
    entries = []

    l3_counter = 0
    l4_counter = 0
    l5_counter = 0
    cn_l5_labels = ["(一)", "(二)", "(三)", "(四)", "(五)", "(六)", "(七)", "(八)", "(九)", "(十)", "(十一)", "(十二)"]

    for blk in blocks:
        txt = blk["text"]
        lstack = blk["list_stack"]
        depth = len(lstack)

        # 0. 每日進度標記（如 【週一】、【週  二】、【週三、週四】）
        if re.match(r"^【\s*週.+】$", txt):
            clean_marker = re.sub(r"\s+", "", txt)
            entries.append({"type": "day_marker", "text": clean_marker})
            continue

        # 1. 第 1 層（大點）：壹、貳、... 或 第壹大點
        m_l1 = re.match(rf"^(第?[{CN_NUM_CHARS}]大?點?)[、\s]+(.*)", txt)
        if m_l1 and depth == 0:
            raw_num = m_l1.group(1)
            # 統一正規化為標準中文大寫標號格式（如 壹、）
            m_cn = re.search(rf"[{CN_NUM_CHARS}]", raw_num)
            num_label = f"{m_cn.group(0)}、" if m_cn else f"{raw_num}、"
            entries.append({"type": "l1", "num": num_label, "text": m_l1.group(2).strip()})
            l3_counter = 0
            l4_counter = 0
            l5_counter = 0
            continue

        # 2. 第 2 層（中點）：一、二、三、...
        m_l2 = re.match(rf"^([{CN_ITEM_NUMS}]+、)\s*(.*)", txt)
        if m_l2 and depth == 0:
            entries.append({"type": "l2", "num": m_l2.group(1), "text": m_l2.group(2).strip()})
            l3_counter = 0
            l4_counter = 0
            l5_counter = 0
            continue

        # 3. 第 5 層（再細點）：明確標號 (一)、（一）、㈠、⑴ 或巢狀深度 >= 3
        m_l5 = re.match(r"^([\(（][一二三四五六七八九十]+[\)）]|[㈠㈡㈢㈣㈤㈥㈦㈧㈨㈩⑴⑵⑶⑷⑸⑹⑺⑻⑼⑽])\s*(.*)", txt)
        if m_l5 or depth >= 3:
            l5_counter += 1
            if m_l5:
                marker = m_l5.group(1).replace("（", "(").replace("）", ")")
                body = m_l5.group(2).strip()
            else:
                marker = cn_l5_labels[l5_counter - 1] if l5_counter <= len(cn_l5_labels) else f"({l5_counter})"
                body = txt
            entries.append({"type": "l5", "marker": marker, "text": body})
            continue

        # 4. 第 4 層（細點）：明確標號 a. / b. / (a) 或 <ul> 清單 / 巢狀深度 == 2
        m_l4 = re.match(r"^([a-z][\.\)]|[\(（][a-z][\)）])\s*(.*)", txt)
        is_ul = (depth > 0 and lstack[-1][0] == "ul")
        if m_l4 or is_ul or depth == 2:
            l4_counter += 1
            l5_counter = 0
            if m_l4:
                marker = m_l4.group(1)
                body = m_l4.group(2).strip()
            else:
                letter = chr(ord("a") + ((l4_counter - 1) % 26))
                marker = f"{letter}."
                body = txt
            entries.append({"type": "l4", "marker": marker, "text": body})
            continue

        # 5. 第 3 層（小點）：明確數字標號 1. / 2. / 3. 或 <ol> 深度 == 1
        m_l3 = re.match(r"^(\d+)[\.、]\s*(.*)", txt)
        if m_l3:
            l3_counter = int(m_l3.group(1))
            l4_counter = 0
            l5_counter = 0
            entries.append({"type": "l3", "num": l3_counter, "text": m_l3.group(2).strip()})
            continue

        if depth == 1 and lstack[-1][0] == "ol":
            l3_counter += 1
            l4_counter = 0
            l5_counter = 0
            entries.append({"type": "l3", "num": l3_counter, "text": txt})
            continue

        # 其他未匹配前綴之綱目行：視為接續第 3 層小點
        l3_counter += 1
        l4_counter = 0
        l5_counter = 0
        entries.append({"type": "l3", "num": l3_counter, "text": txt})

    return entries


def split_reference_from_text(text: str) -> tuple:
    """
    分離段落尾端或獨立行的「參讀」書目（如 --參讀：... / —參讀：... / 參讀：...）。
    回傳 (保留的內文, 參讀書目字串或 None)，絕不刪除段落中的書籍出處引文。
    """
    m = re.search(r"(?:[-—]{1,2}\s*|📚\s*)?參讀[：:]\s*(.+)$", text)
    if not m:
        return text, None
    before = text[:m.start()].rstrip(" -—　")
    ref = m.group(1).strip()
    return before, ref


def parse_morning_revival_data(blocks: list) -> dict:
    """解析結構化區塊列表為完整的晨興聖言資料物件"""
    # 1. 解析特會／訓練名稱、週次、篇題與讀經進度
    training_info = ""
    week_str = ""
    main_title = ""
    scripture = ""
    header_end_idx = 0

    for idx, blk in enumerate(blocks[:60]):
        txt = blk["text"]
        if any(k in txt for k in SITE_NOISE_KEYWORDS):
            continue
        m_week = re.search(r"^(第[一二三四五六七八九十0-9]+週)[、：:\s]*(.*)$", txt)
        if not training_info and not m_week and (
            any(k in txt for k in ["半年度訓練", "訓練", "特會", "相調"])
            or ("『" in txt and "』" in txt)
        ):
            training_info = txt
            continue
        if m_week and not week_str:
            week_str = m_week.group(1).strip()
            main_title = m_week.group(2).strip()
            header_end_idx = idx
            continue
        if (txt.startswith("讀經：") or txt.startswith("讀經:")) and not scripture:
            scripture = txt.replace("讀經:", "讀經：", 1).strip()
            header_end_idx = idx
            break

    if not week_str:
        raise ValueError("無法從來源內容解析週次標題（如『第一週、...』）")

    series_title, series_slug, training_prefix = extract_series_info(training_info)

    # 2. 定位綱目區間（於篇題／讀經之後，第一筆『第X週 • 週一』之前）
    outline_start = -1
    outline_end = -1
    for idx in range(header_end_idx + 1, len(blocks)):
        txt = blocks[idx]["text"]
        if outline_start == -1 and (
            re.match(r"^【\s*週", txt)
            or re.match(rf"^(第?[{CN_NUM_CHARS}]大?點?)[、\s]", txt)
        ):
            outline_start = idx
        if outline_start != -1 and is_day_heading(txt, week_str, "週一"):
            outline_end = idx
            break

    outline_entries = []
    if outline_start != -1 and outline_end != -1:
        outline_entries = parse_outline_entries(blocks[outline_start:outline_end])

    # 3. 定位每日信息（週一 ～ 週六）
    day_indices = []
    search_from = outline_end if outline_end != -1 else header_end_idx + 1
    for d in DAYS:
        for idx in range(search_from, len(blocks)):
            if is_day_heading(blocks[idx]["text"], week_str, d):
                day_indices.append((d, idx))
                break

    daily_data = {}
    for pos, (d, start_idx) in enumerate(day_indices):
        end_idx = day_indices[pos + 1][1] if pos + 1 < len(day_indices) else len(blocks)
        sub_blocks = blocks[start_idx + 1:end_idx]

        nourish_idx = -1
        reading_idx = -1
        for i, blk in enumerate(sub_blocks):
            if blk["text"] == "晨興餧養" and nourish_idx == -1:
                nourish_idx = i
            elif blk["text"] == "信息選讀" and reading_idx == -1:
                reading_idx = i

        if nourish_idx != -1:
            nourish_slice = sub_blocks[nourish_idx + 1:reading_idx] if reading_idx != -1 else sub_blocks[nourish_idx + 1:]
        else:
            nourish_slice = []
        reading_slice = sub_blocks[reading_idx + 1:] if reading_idx != -1 else []

        verses = []
        nourish_paragraphs = []
        for blk in nourish_slice:
            txt = blk["text"]
            if any(k in txt for k in SITE_NOISE_KEYWORDS):
                continue
            m_verse = re.match(r"^([^『「]+?\d+[\d~～節\-\s、，上下]*)\s*([『「].*[』」])$", txt)
            if m_verse:
                ref_clean = re.sub(r"\s+", "", m_verse.group(1).strip())
                verses.append({"ref": ref_clean, "text": m_verse.group(2).strip()})
            else:
                nourish_paragraphs.append(txt)

        reading_paragraphs = []
        references = []
        for blk in reading_slice:
            txt = blk["text"]
            if any(k in txt for k in SITE_NOISE_KEYWORDS) or txt == "聯絡我們":
                continue
            body_part, ref_part = split_reference_from_text(txt)
            if body_part:
                reading_paragraphs.append(body_part)
            if ref_part:
                references.append(ref_part)

        daily_data[d] = {
            "verses": verses,
            "nourish_paragraphs": nourish_paragraphs,
            "reading_paragraphs": reading_paragraphs,
            "references": references,
        }

    return {
        "training": training_info,
        "training_prefix": training_prefix,
        "series_title": series_title,
        "series_slug": series_slug,
        "week_str": week_str,
        "main_title": main_title,
        "scripture": scripture,
        "outline_entries": outline_entries,
        "daily": daily_data,
    }


# ==============================================================================
# 2.5 恢復本聖經讀經範圍解析與擷取器 (Recovery Version Bible Fetcher)
# ==============================================================================
CN_DIGIT_MAP = {
    "零": 0, "○": 0, "〇": 0, "Ｏ": 0,
    "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
    "六": 6, "七": 7, "八": 8, "九": 9,
}
CN_CHAPTER_CHARS = "零○〇Ｏ一二三四五六七八九十百"


def cn_chapter_to_int(s: str) -> int:
    """將恢復本中文或阿拉伯數字章次（如『一』、『十四』、『二一』、『一○三』、『一一八』）轉為整數"""
    s = s.strip()
    if not s:
        raise ValueError("空白章次")
    if s.isdigit():
        return int(s)

    if "百" in s or "十" in s:
        total = 0
        rem = s
        if "百" in rem:
            h_part, rem = rem.split("百", 1)
            h_val = CN_DIGIT_MAP.get(h_part, 1) if h_part else 1
            total += h_val * 100
        if "十" in rem:
            t_part, rem = rem.split("十", 1)
            t_val = CN_DIGIT_MAP.get(t_part, 1) if t_part else 1
            total += t_val * 10
        rem = rem.lstrip("零○〇Ｏ")
        if rem:
            if len(rem) == 1 and rem in CN_DIGIT_MAP:
                total += CN_DIGIT_MAP[rem]
            else:
                # 容錯如「一百一十九」或「一百十五」後剩餘多位
                sub = 0
                for ch in rem:
                    sub = sub * 10 + CN_DIGIT_MAP[ch]
                total += sub
        return total

    # 位置表示法（恢復本常見：二一=21、三三=33、一○三=103、一一八=118）
    val = 0
    for ch in s:
        if ch not in CN_DIGIT_MAP:
            raise ValueError(f"無法解析章次字元: {s}")
        val = val * 10 + CN_DIGIT_MAP[ch]
    return val


def int_to_cn_chapter(n: int) -> str:
    """將整數章次轉為中文標題數字（如 1->一、14->十四、21->二十一、119->一百一十九）"""
    digits = "零一二三四五六七八九"
    if n <= 0:
        return str(n)
    if n < 10:
        return digits[n]
    if n < 20:
        return "十" + ("" if n == 10 else digits[n % 10])
    if n < 100:
        tens, ones = divmod(n, 10)
        return digits[tens] + "十" + ("" if ones == 0 else digits[ones])
    hundreds, rem = divmod(n, 100)
    if rem == 0:
        return digits[hundreds] + "百"
    if rem < 10:
        return digits[hundreds] + "百零" + digits[rem]
    tens, ones = divmod(rem, 10)
    return digits[hundreds] + "百" + digits[tens] + "十" + ("" if ones == 0 else digits[ones])


def _match_bible_book(text: str) -> tuple:
    """從字串開頭比對聖經書卷名，回傳 (book_code 或 None, 剩餘字串)"""
    for alias, code in BIBLE_BOOK_MATCHERS:
        if text.startswith(alias):
            return code, text[len(alias):].strip()
    return None, text


def parse_scripture_ranges(scripture_str: str) -> list:
    """
    解析讀經範圍字串（如『讀經：歌一1～二7，約十四21、23，二一15～17』）。
    回傳 spec 串列，每筆為 dict：
      book_code, start_ch, start_v (int|None), start_half, end_ch, end_v (int|None), end_half
    """
    clean = re.sub(r"^讀經[：:]\s*", "", (scripture_str or "").strip())
    clean = clean.rstrip("。.")
    if not clean:
        return []

    segments = [seg.strip() for seg in re.split(r"[，,；;]", clean) if seg.strip()]
    specs = []
    current_book = None

    ch_pat = rf"[{CN_CHAPTER_CHARS}]+"
    for seg in segments:
        book_code, rest = _match_bible_book(seg)
        if book_code:
            current_book = book_code
        else:
            rest = seg

        if not current_book or not rest:
            continue

        # 統一波浪號與空白
        rest = re.sub(r"\s+", "", rest)
        rest = re.sub(r"[~—\-至]", "～", rest)

        # 單章書卷且未寫章次（如『猶3～4』、『門1～7』）
        if current_book in SINGLE_CHAPTER_BOOK_CODES and re.match(r"^\d+", rest):
            rest = f"一{rest}"

        # 1. 跨章含節次：一1～二7 / 一16下～二7
        m_cross = re.match(rf"^({ch_pat})(\d+)([上下]?)～({ch_pat})(\d+)([上下]?)$", rest)
        if m_cross:
            specs.append({
                "book_code": current_book,
                "start_ch": cn_chapter_to_int(m_cross.group(1)),
                "start_v": int(m_cross.group(2)),
                "start_half": m_cross.group(3),
                "end_ch": cn_chapter_to_int(m_cross.group(4)),
                "end_v": int(m_cross.group(5)),
                "end_half": m_cross.group(6),
            })
            continue

        # 2. 跨多整章：一～二 / 創一～三
        m_whole_range = re.match(rf"^({ch_pat})～({ch_pat})$", rest)
        if m_whole_range:
            specs.append({
                "book_code": current_book,
                "start_ch": cn_chapter_to_int(m_whole_range.group(1)),
                "start_v": None,
                "start_half": "",
                "end_ch": cn_chapter_to_int(m_whole_range.group(2)),
                "end_v": None,
                "end_half": "",
            })
            continue

        # 3. 單章含節次或跳節：十四21、23 / 二一15～17 / 一1～3、5～7
        m_single = re.match(rf"^({ch_pat})(\d.*)$", rest)
        if m_single:
            ch_num = cn_chapter_to_int(m_single.group(1))
            v_part = m_single.group(2)
            for sub in [p.strip() for p in v_part.split("、") if p.strip()]:
                m_vr = re.match(r"^(\d+)([上下]?)～(\d+)([上下]?)$", sub)
                if m_vr:
                    specs.append({
                        "book_code": current_book,
                        "start_ch": ch_num,
                        "start_v": int(m_vr.group(1)),
                        "start_half": m_vr.group(2),
                        "end_ch": ch_num,
                        "end_v": int(m_vr.group(3)),
                        "end_half": m_vr.group(4),
                    })
                    continue
                m_vs = re.match(r"^(\d+)([上下]?)$", sub)
                if m_vs:
                    v_num = int(m_vs.group(1))
                    half = m_vs.group(2)
                    specs.append({
                        "book_code": current_book,
                        "start_ch": ch_num,
                        "start_v": v_num,
                        "start_half": half,
                        "end_ch": ch_num,
                        "end_v": v_num,
                        "end_half": half,
                    })
            continue

        # 4. 單一完整章：詩二三 / 弗一
        m_ch_only = re.match(rf"^({ch_pat})$", rest)
        if m_ch_only:
            ch_num = cn_chapter_to_int(m_ch_only.group(1))
            specs.append({
                "book_code": current_book,
                "start_ch": ch_num,
                "start_v": None,
                "start_half": "",
                "end_ch": ch_num,
                "end_v": None,
                "end_half": "",
            })

    return specs


class BibleBookHTMLParser(HTMLParser):
    """解析 line.twgbr.org/recoveryversion/bible/<code >.html 單卷聖經 HTML，僅擷取純經文"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.chapters = {}  # chapter_int -> list of (verse_int, half_str, text_str)
        self.current_ch = 0
        self.in_h3 = False
        self.h3_id = ""
        self.in_verse_p = False
        self.in_sup = False
        self.sup_buf = []
        self.cur_v_num = None
        self.cur_v_half = ""
        self.cur_v_buf = []

    def _flush_verse(self):
        if self.current_ch > 0 and self.cur_v_num is not None:
            txt = normalize_text("".join(self.cur_v_buf))
            if txt:
                self.chapters.setdefault(self.current_ch, []).append(
                    (self.cur_v_num, self.cur_v_half, txt)
                )
        self.cur_v_num = None
        self.cur_v_half = ""
        self.cur_v_buf = []

    def handle_starttag(self, tag, attrs):
        attr_map = dict(attrs)
        if tag == "h3":
            hid = attr_map.get("id", "")
            m = re.match(r"^C(\d+)", hid)
            if m:
                self._flush_verse()
                self.current_ch = int(m.group(1))
                self.in_h3 = True
        elif tag == "p" and self.current_ch > 0:
            cls = attr_map.get("class", "")
            if "calibre2" in cls:
                self.in_verse_p = True
        elif tag == "sup" and self.in_verse_p:
            self._flush_verse()
            self.in_sup = True
            self.sup_buf = []

    def handle_endtag(self, tag):
        if tag == "h3":
            self.in_h3 = False
        elif tag == "sup" and self.in_sup:
            self.in_sup = False
            raw_sup = normalize_text("".join(self.sup_buf))
            m = re.match(r"^(\d+)([上下]?)$", raw_sup)
            if m:
                self.cur_v_num = int(m.group(1))
                self.cur_v_half = m.group(2)
                self.cur_v_buf = []
        elif tag == "p" and self.in_verse_p:
            self._flush_verse()
            self.in_verse_p = False

    def handle_data(self, data):
        if self.in_sup:
            self.sup_buf.append(data)
        elif self.in_verse_p and self.cur_v_num is not None:
            self.cur_v_buf.append(data)


def fetch_bible_book_chapters(book_code: str, cache: dict) -> dict:
    """自 line.twgbr.org 擷取單卷聖經所有章節純經文並快取於記憶體"""
    if book_code in cache:
        return cache[book_code]
    url = f"{BIBLE_BASE_URL}{book_code}.html"
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            )
        },
    )
    with urllib.request.urlopen(req, context=ctx, timeout=20) as resp:
        html_text = resp.read().decode("utf-8", errors="ignore")
    parser = BibleBookHTMLParser()
    parser.feed(html_text)
    parser._flush_verse()
    cache[book_code] = parser.chapters
    return parser.chapters


def _format_verse_range_label(verse_labels: list) -> str:
    """將一組節次標籤（如 ['1','2',...,'17'] 或 ['21','23']）整理為精簡中文範圍（如『1～17節』、『21、23節』）"""
    if not verse_labels:
        return ""
    groups = []
    start_lbl = verse_labels[0]
    prev_lbl = verse_labels[0]
    prev_num = int(re.match(r"^(\d+)", start_lbl).group(1))

    for lbl in verse_labels[1:]:
        num = int(re.match(r"^(\d+)", lbl).group(1))
        if num == prev_num + 1 and not re.search(r"[上下]$", prev_lbl):
            prev_lbl = lbl
            prev_num = num
        else:
            groups.append(start_lbl if start_lbl == prev_lbl else f"{start_lbl}～{prev_lbl}")
            start_lbl = lbl
            prev_lbl = lbl
            prev_num = num
    groups.append(start_lbl if start_lbl == prev_lbl else f"{start_lbl}～{prev_lbl}")
    return "、".join(groups) + "節"


def fetch_weekly_reading_sections(scripture_str: str, book_cache: dict = None) -> list:
    """
    依讀經範圍字串抓取恢復本聖經純經文，回傳按章分組之串列：
      [{"book_code": "22", "book_name": "雅歌", "chapter": 1, "range_label": "1～17節", "verses": [("1", "..."), ...]}, ...]
    """
    specs = parse_scripture_ranges(scripture_str)
    if not specs:
        return []

    cache = book_cache if book_cache is not None else {}
    sections = []

    for spec in specs:
        book_code = spec["book_code"]
        _, book_name, _ = BIBLE_BOOK_BY_CODE[book_code]
        chapters_map = fetch_bible_book_chapters(book_code, cache)

        for ch in range(spec["start_ch"], spec["end_ch"] + 1):
            raw_verses = chapters_map.get(ch, [])
            if not raw_verses:
                continue

            v_min = spec["start_v"] if ch == spec["start_ch"] else None
            v_max = spec["end_v"] if ch == spec["end_ch"] else None
            h_min = spec["start_half"] if ch == spec["start_ch"] else ""
            h_max = spec["end_half"] if ch == spec["end_ch"] else ""

            selected = []
            for v_num, v_half, v_txt in raw_verses:
                if v_min is not None and v_num < v_min:
                    continue
                if v_max is not None and v_num > v_max:
                    continue
                if v_min is not None and v_num == v_min and h_min == "下" and v_half == "上":
                    continue
                if v_max is not None and v_num == v_max and h_max == "上" and v_half == "下":
                    continue
                selected.append((v_num, v_half, v_txt))

            # 若同節同時選到「上」與「下」，合併回完整單節（標號不帶上/下）
            merged = []
            idx = 0
            while idx < len(selected):
                v_num, v_half, v_txt = selected[idx]
                if (
                    v_half == "上"
                    and idx + 1 < len(selected)
                    and selected[idx + 1][0] == v_num
                    and selected[idx + 1][1] == "下"
                ):
                    merged.append((str(v_num), v_txt + selected[idx + 1][2]))
                    idx += 2
                else:
                    lbl = f"{v_num}{v_half}" if v_half else str(v_num)
                    merged.append((lbl, v_txt))
                    idx += 1

            if not merged:
                continue

            if sections and sections[-1]["book_code"] == book_code and sections[-1]["chapter"] == ch:
                existing_labels = {lbl for lbl, _ in sections[-1]["verses"]}
                for lbl, txt in merged:
                    if lbl not in existing_labels:
                        sections[-1]["verses"].append((lbl, txt))
                        existing_labels.add(lbl)
            else:
                sections.append({
                    "book_code": book_code,
                    "book_name": book_name,
                    "chapter": ch,
                    "verses": merged,
                })

    for sec in sections:
        sec["range_label"] = _format_verse_range_label([lbl for lbl, _ in sec["verses"]])
    return sections


# ==============================================================================
# 3. Markdown 生成器 (Markdown Renderers)
# ==============================================================================
def _strip_outer_quotes(text: str) -> str:
    """移除經文最外層包裹的『』或「」引號"""
    s = text.strip()
    if (s.startswith("『") and s.endswith("』")) or (s.startswith("「") and s.endswith("」")):
        return s[1:-1].strip()
    return s


def render_verses_summary_md(data: dict) -> str:
    """生成『index.md』（該週晨興聖言入口：H1 入口標題、主題標籤、本週讀經與綱目連結、每日標題 .html 連結與經文）"""
    sc = re.sub(r"^讀經[：:]\s*", "", data.get("scripture") or "").strip()
    reading_link = f"讀經：[{sc}](本週讀經.html)" if sc else "讀經：[本週讀經](本週讀經.html)"
    lines = [
        f"# {data['week_str']} 晨興聖言",
        "",
        f"主題：`{data['main_title']}`",
        "",
        reading_link,
        "",
        "綱目：[點擊進入](綱目.html)",
        "",
        "---",
        "",
    ]

    for d in DAYS:
        d_info = data["daily"].get(d, {"verses": []})
        lines.append(f"## [{d}]({d}.html)")
        lines.append("")
        verses = d_info.get("verses", [])
        if verses:
            for i, v in enumerate(verses):
                lines.append(f"> **{v['ref']}**　{_strip_outer_quotes(v['text'])}")
                if i < len(verses) - 1:
                    lines.append(">")
            lines.append("")
        else:
            lines.append("> *(來源網站本日尚無經文資料)*")
            lines.append("")

    lines.append(BACK_TO_TOP_HTML)
    return "\n".join(lines).rstrip() + "\n"


def render_weekly_reading_md(data: dict) -> str:
    """生成『本週讀經.md』（依讀經範圍自動擷取恢復本聖經純經文，逐節條列不加綠框）"""
    sc = re.sub(r"^讀經[：:]\s*", "", data.get("scripture") or "").strip()
    lines = [
        f"# {data['week_str']} 本週讀經",
        "",
        f"主題：`{data['main_title']}`",
        "",
    ]
    if sc:
        lines.append(f"讀經：{sc}")
        lines.append("")
    lines.extend(["---", ""])

    sections = data.get("weekly_reading_sections") or []
    if sections:
        for sec in sections:
            unit = "篇" if sec["book_code"] == "19" else "章"
            ch_cn = int_to_cn_chapter(sec["chapter"])
            lines.append(f"## {sec['book_name']} 第{ch_cn}{unit}（{sec['range_label']}）")
            lines.append("")
            for lbl, txt in sec["verses"]:
                lines.append(f"**{lbl}**　{txt}")
                lines.append("")
    else:
        lines.append("> *(尚未擷取到本週讀經經文，請確認網路連線或來源讀經範圍格式)*")
        lines.append("")

    lines.append(BACK_TO_TOP_HTML)
    return "\n".join(lines).rstrip() + "\n"


def render_outline_md(data: dict) -> str:
    """生成『綱目.md』（精簡 H1 標題、主題與讀經連結、移除每日進度標記；大點 H3、中點 H4，完整保留 1～5 層結構）"""
    sc = re.sub(r"^讀經[：:]\s*", "", data.get("scripture") or "").strip()
    reading_link = f"讀經：[{sc}](本週讀經.html)" if sc else "讀經：[本週讀經](本週讀經.html)"
    lines = [
        f"# {data['week_str']} 綱目",
        "",
        f"主題：`{data['main_title']}`",
        "",
        reading_link,
        "",
        "---",
        "",
    ]

    entries = data.get("outline_entries", [])
    prev_type = None

    for entry in entries:
        etype = entry["type"]
        if etype == "day_marker":
            continue

        # 清單與非清單區塊切換時維持單一空行
        if prev_type in ("l3", "l4", "l5") and etype not in ("l3", "l4", "l5"):
            lines.append("")

        if etype == "l1":
            lines.append(f"### {entry['num']}{entry['text']}")
            lines.append("")
        elif etype == "l2":
            lines.append(f"#### {entry['num']}{entry['text']}")
            lines.append("")
        elif etype == "l3":
            lines.append(f"{entry['num']}. {entry['text']}")
        elif etype == "l4":
            lines.append(f"   - **{entry['marker']}** {entry['text']}")
        elif etype == "l5":
            lines.append(f"     - **{entry['marker']}** {entry['text']}")

        prev_type = etype

    if lines and lines[-1] != "":
        lines.append("")
    lines.append(BACK_TO_TOP_HTML)
    return "\n".join(lines).rstrip() + "\n"


def render_daily_md(data: dict, day_name: str) -> str:
    """生成『週一.md』～『週六.md』（精簡篇題 H1、每日標題帶星期、經文去外層引號、完整保留原文出處與參讀書目）"""
    lines = [f"# {data['main_title']}", ""]

    d_info = data["daily"].get(day_name, {})
    verses = d_info.get("verses", [])
    nourish_paras = d_info.get("nourish_paragraphs", [])
    reading_paras = d_info.get("reading_paragraphs", [])
    references = d_info.get("references", [])

    # 晨興餧養
    lines.append(f"## {day_name} 晨興餧養")
    lines.append("")
    if verses:
        for i, v in enumerate(verses):
            lines.append(f"> **{v['ref']}**　{_strip_outer_quotes(v['text'])}")
            if i < len(verses) - 1:
                lines.append(">")
        lines.append("")

    for p in nourish_paras:
        lines.append(p)
        lines.append("")

    # 信息選讀
    lines.append(f"## {day_name} 信息選讀")
    lines.append("")
    for p in reading_paras:
        lines.append(p)
        lines.append("")

    # 參讀書目（完整保留，清晰獨立排版）
    if references:
        lines.append("---")
        lines.append("")
        for ref in references:
            lines.append(f"> **參讀**：{ref}")
        lines.append("")

    lines.append(BACK_TO_TOP_HTML)
    return "\n".join(lines).rstrip() + "\n"


# ==============================================================================
# 4. 特會詮釋資料與品管驗證器 (Metadata & Quality Validator)
# ==============================================================================
def discover_series_directories(root_dir: Path) -> list:
    """掃描專案根目錄下所有特會資料夾（含 series.json 或第X週子資料夾）"""
    skip_dirs = {"scripts", ".git", ".agents", "temp", "__pycache__"}
    series_list = []

    for d in root_dir.iterdir():
        if not d.is_dir() or d.name.startswith(".") or d.name in skip_dirs:
            continue
        meta_file = d / "series.json"
        week_dirs = [
            w for w in d.iterdir()
            if w.is_dir() and re.match(r"^第[一二三四五六七八九十0-9]+週$", w.name)
        ]
        if not meta_file.exists() and not week_dirs:
            continue

        meta = {}
        if meta_file.exists():
            try:
                meta = json.loads(meta_file.read_text(encoding="utf-8"))
            except Exception:
                meta = {}

        week_dirs.sort(key=lambda w: chinese_week_to_int(w.name))
        series_list.append({
            "dir": d,
            "slug": d.name,
            "title": meta.get("title") or d.name,
            "training": meta.get("training") or "",
            "order": int(meta.get("order", 0)),
            "week_dirs": week_dirs,
        })

    series_list.sort(key=lambda s: (-s["order"], s["slug"]))
    return series_list


def ensure_series_metadata(root_dir: Path, series_dir: Path, parsed_data: dict):
    """建立或更新 <特會名稱>/series.json（新特會自動遞增 order）"""
    meta_file = series_dir / "series.json"
    existing_meta = {}
    if meta_file.exists():
        try:
            existing_meta = json.loads(meta_file.read_text(encoding="utf-8"))
        except Exception:
            existing_meta = {}

    if "order" in existing_meta:
        order = int(existing_meta["order"])
    else:
        existing_series = discover_series_directories(root_dir)
        max_order = max((s["order"] for s in existing_series), default=0)
        order = max_order + 1

    meta = {
        "title": parsed_data.get("series_title") or existing_meta.get("title") or series_dir.name,
        "training": parsed_data.get("training") or existing_meta.get("training") or "",
        "order": order,
    }
    meta_file.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def validate_week_directory(week_dir: Path, label: str) -> tuple:
    """
    驗證單一週次子目錄之 9 個 Markdown 檔案。
    回傳 (passed: bool, warnings: list[str])
    """
    passed = True
    warnings = []

    for fname in EXPECTED_MD_FILES:
        fpath = week_dir / fname
        if not fpath.exists():
            print(f"    ❌ [{label}] 缺少檔案: {fname}")
            passed = False
            continue

        content = fpath.read_text(encoding="utf-8").strip()
        if not content:
            print(f"    ❌ [{label}/{fname}] 檔案內容為空")
            passed = False
            continue

        # 檢查雜訊洩漏
        for noise in SITE_NOISE_KEYWORDS:
            if noise in content:
                print(f"    ❌ [{label}/{fname}] 發現未清除之網站雜訊: {noise}")
                passed = False

        # 回到頂部按鈕檢查（全週 9 個檔案皆須具備）
        if 'class="back-to-top"' not in content:
            print(f"    ❌ [{label}/{fname}] 缺少回到頂部浮動按鈕 (class=\"back-to-top\")")
            passed = False

        # 綱目結構檢查
        if fname == "綱目.md":
            if not re.search(r"^#\s+第[一二三四五六七八九十0-9]+週\s+綱目\s*$", content, re.M):
                print(f"    ❌ [{label}/綱目.md] 缺少 H1 綱目主標題 (# 第X週 綱目)")
                passed = False
            if not re.search(r"^主題：`[^`\n]+`\s*$", content, re.M):
                print(f"    ❌ [{label}/綱目.md] 缺少主題行內標籤 (主題：`...`)")
                passed = False
            if "(本週讀經.html)" not in content:
                print(f"    ❌ [{label}/綱目.md] 缺少本週讀經連結 ((本週讀經.html))")
                passed = False
            if re.search(r"^>\s*\*\*【\s*週.+】\*\*", content, re.M):
                print(f"    ❌ [{label}/綱目.md] 不應包含每日進度標記 (> **【週X】**)")
                passed = False
            if not re.search(rf"^###\s+[{CN_NUM_CHARS}]、\S", content, re.M):
                print(f"    ❌ [{label}/綱目.md] 缺少第 1 層大點標題 (### 壹、...)")
                passed = False
            if not re.search(rf"^####\s+[{CN_ITEM_NUMS}]+、\S", content, re.M):
                print(f"    ❌ [{label}/綱目.md] 缺少第 2 層中點標題 (#### 一、...)")
                passed = False

        # 首頁／晨興聖言檢查 (index.md)
        if fname == "index.md":
            if not re.search(r"^#\s+第[一二三四五六七八九十0-9]+週\s+晨興聖言\s*$", content, re.M):
                print(f"    ❌ [{label}/index.md] 缺少 H1 首頁主標題 (# 第X週 晨興聖言)")
                passed = False
            if not re.search(r"^主題：`[^`\n]+`\s*$", content, re.M):
                print(f"    ❌ [{label}/index.md] 缺少主題行內標籤 (主題：`...`)")
                passed = False
            if "(本週讀經.html)" not in content:
                print(f"    ❌ [{label}/index.md] 缺少本週讀經連結 ((本週讀經.html))")
                passed = False
            if "綱目：[點擊進入](綱目.html)" not in content:
                print(f"    ❌ [{label}/index.md] 缺少綱目入口連結 (綱目：[點擊進入](綱目.html))")
                passed = False
            for d in DAYS:
                expected_h2 = f"## [{d}]({d}.html)"
                if expected_h2 not in content:
                    print(f"    ❌ [{label}/index.md] 缺少『{expected_h2}』區塊")
                    passed = False
            if "尚無經文資料" in content:
                warnings.append(f"[{label}/index.md] 偵測到來源網站有某日缺少經文資料")

        # 本週讀經檢查
        if fname == "本週讀經.md":
            if not re.search(r"^#\s+第[一二三四五六七八九十0-9]+週\s+本週讀經\s*$", content, re.M):
                print(f"    ❌ [{label}/本週讀經.md] 缺少 H1 本週讀經主標題 (# 第X週 本週讀經)")
                passed = False
            if not re.search(r"^主題：`[^`\n]+`\s*$", content, re.M):
                print(f"    ❌ [{label}/本週讀經.md] 缺少主題行內標籤 (主題：`...`)")
                passed = False
            if "尚未擷取到本週讀經經文" in content:
                warnings.append(f"[{label}/本週讀經.md] 尚未擷取到恢復本聖經經文內容")
            elif not re.search(r"^##\s+\S", content, re.M):
                print(f"    ❌ [{label}/本週讀經.md] 缺少章節標題 (## <書卷> 第X章)")
                passed = False

        # 每日檔案內容完整性檢查
        if fname in [f"{d}.md" for d in DAYS]:
            day_label = fname[:-3]
            if not re.search(r"^#\s+\S", content, re.M):
                print(f"    ❌ [{label}/{fname}] 缺少 H1 篇題主標題 (# <篇題>)")
                passed = False
            h_nourish = f"## {day_label} 晨興餧養"
            h_reading = f"## {day_label} 信息選讀"
            if h_nourish not in content or h_reading not in content:
                print(f"    ❌ [{label}/{fname}] 缺少『{h_nourish}』或『{h_reading}』區塊")
                passed = False
            else:
                nourish_part = content.split(h_nourish, 1)[1].split(h_reading, 1)[0].strip()
                reading_part = content.split(h_reading, 1)[1].strip()
                if not nourish_part:
                    warnings.append(f"[{label}/{fname}] 『{day_label} 晨興餧養』內容為空（可能來源網站漏填）")
                if not reading_part:
                    warnings.append(f"[{label}/{fname}] 『{day_label} 信息選讀』內容為空（可能來源網站漏填）")

    return passed, warnings


def validate_root_directory(root_dir: Path) -> bool:
    """驗證專案根目錄下所有特會與週次子目錄"""
    print("\n🔍 正在執行產出品質規範驗證 (SRS 3.0 Validation)...")
    series_list = discover_series_directories(root_dir)
    if not series_list:
        print("❌ 未發現任何特會／週次目錄")
        return False

    passed = True
    all_warnings = []
    total_weeks = 0

    for s in series_list:
        print(f"  📂 特會：[{s['title']}] ({s['slug']}/)")
        if not s["week_dirs"]:
            print("    ❌ 此特會目錄下無任何週次子資料夾")
            passed = False
            continue
        for w_dir in s["week_dirs"]:
            total_weeks += 1
            label = f"{s['slug']}/{w_dir.name}"
            ok, warns = validate_week_directory(w_dir, label)
            all_warnings.extend(warns)
            if ok:
                print(f"    ✔️ [{w_dir.name}] {len(EXPECTED_MD_FILES)} 個 Markdown 檔案全數通過驗證")
            else:
                passed = False

    if all_warnings:
        print("\n⚠️ 內容完整性提醒：")
        for w in all_warnings:
            print(f"  - {w}")

    if passed:
        print(f"\n✅ 共 {len(series_list)} 個特會、{total_weeks} 個週次（{total_weeks * len(EXPECTED_MD_FILES)} 個 .md 檔案）通過品質驗證！\n")
    else:
        print("\n❌ 品質驗證未全數通過，請檢視上方錯誤訊息。\n")

    return passed


# ==============================================================================
# 5. 主流程控制器 (CLI Runner)
# ==============================================================================
def run_pipeline(
    source_url: str = DEFAULT_SOURCE_URL,
    input_file: str = None,
    root_dir_path: str = None,
    series_override: str = None,
    dry_run: bool = False,
    verify_only: bool = False,
):
    root_dir = Path(root_dir_path).resolve() if root_dir_path else Path(__file__).resolve().parent.parent

    if verify_only:
        ok = validate_root_directory(root_dir)
        sys.exit(0 if ok else 1)

    if input_file:
        print(f"📂 正在從本機快取檔案讀取: {input_file}")
        html_content = Path(input_file).read_text(encoding="utf-8")
    else:
        html_content = fetch_source_html(source_url)

    blocks = extract_structured_blocks(html_content)
    print(f"📝 擷取到 {len(blocks):,} 個結構化文字區塊")

    parsed = parse_morning_revival_data(blocks)
    series_slug = series_override or parsed["series_slug"]
    week_str = parsed["week_str"]

    # 擷取本週讀經範圍經文（自 line.twgbr.org 恢復本聖經）
    weekly_reading_sections = []
    if parsed.get("scripture"):
        try:
            print(f"📖 正在自恢復本聖經網站擷取讀經範圍：{parsed['scripture']}")
            weekly_reading_sections = fetch_weekly_reading_sections(parsed["scripture"])
            total_verses = sum(len(s["verses"]) for s in weekly_reading_sections)
            print(f"✅ 成功擷取 {len(weekly_reading_sections)} 章、共 {total_verses} 節讀經經文")
        except Exception as exc:
            print(f"⚠️ 擷取本週讀經經文失敗（將以提醒訊息輸出）：{exc}")
    parsed["weekly_reading_sections"] = weekly_reading_sections

    l1_count = sum(1 for e in parsed["outline_entries"] if e["type"] == "l1")
    l2_count = sum(1 for e in parsed["outline_entries"] if e["type"] == "l2")
    l3_count = sum(1 for e in parsed["outline_entries"] if e["type"] == "l3")
    l4_count = sum(1 for e in parsed["outline_entries"] if e["type"] == "l4")
    l5_count = sum(1 for e in parsed["outline_entries"] if e["type"] == "l5")

    print(f"📚 解析特會: {parsed['series_title']} (資料夾: {series_slug}/)")
    print(f"📌 解析主題: {week_str} • {parsed['main_title']}")
    print(f"📖 讀經進度: {parsed['scripture']}")
    print(
        f"📋 綱目統計: 大點 {l1_count} / 中點 {l2_count} / 小點 {l3_count} "
        f"/ 第4層 {l4_count} / 第5層 {l5_count}"
    )
    for d in DAYS:
        di = parsed["daily"].get(d, {})
        print(
            f"   • {d}: 經文 {len(di.get('verses', []))} 處 / "
            f"餧養 {len(di.get('nourish_paragraphs', []))} 段 / "
            f"選讀 {len(di.get('reading_paragraphs', []))} 段 / "
            f"參讀 {len(di.get('references', []))} 筆"
        )

    if dry_run:
        print("\n💡 Dry-run 模式：略過檔案寫入。")
        return

    series_dir = root_dir / series_slug
    series_dir.mkdir(parents=True, exist_ok=True)
    ensure_series_metadata(root_dir, series_dir, parsed)

    week_dir = series_dir / week_str
    week_dir.mkdir(parents=True, exist_ok=True)

    # 1. index.md（該週首頁／經文匯總）
    (week_dir / "index.md").write_text(render_verses_summary_md(parsed), encoding="utf-8")
    print(f"✨ 已輸出: {series_slug}/{week_str}/index.md")

    # 2. 本週讀經.md
    (week_dir / "本週讀經.md").write_text(render_weekly_reading_md(parsed), encoding="utf-8")
    print(f"✨ 已輸出: {series_slug}/{week_str}/本週讀經.md")

    # 3. 綱目.md
    (week_dir / "綱目.md").write_text(render_outline_md(parsed), encoding="utf-8")
    print(f"✨ 已輸出: {series_slug}/{week_str}/綱目.md")

    # 4. 週一.md ～ 週六.md
    for d in DAYS:
        (week_dir / f"{d}.md").write_text(render_daily_md(parsed, d), encoding="utf-8")
        print(f"✨ 已輸出: {series_slug}/{week_str}/{d}.md")

    # 5. 品質驗證
    ok = validate_root_directory(root_dir)
    if not ok:
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="《晨興聖言》Markdown 自動化擷取管線")
    parser.add_argument("--url", default=DEFAULT_SOURCE_URL, help="來源網址（預設淡水會所晨興網址）")
    parser.add_argument("--input-file", help="使用本地 HTML 快取檔離線解析")
    parser.add_argument("--root-dir", default=None, help="專案輸出根目錄（預設為 morning-revival/）")
    parser.add_argument("--series", default=None, help="手動指定特會資料夾名稱（預設自動擷取）")
    parser.add_argument("--dry-run", action="store_true", help="僅擷取解析並印出摘要，不寫入檔案")
    parser.add_argument("--verify-only", action="store_true", help="僅驗證現有特會與週次之 Markdown 品質")

    args = parser.parse_args()
    run_pipeline(
        source_url=args.url,
        input_file=args.input_file,
        root_dir_path=args.root_dir,
        series_override=args.series,
        dry_run=args.dry_run,
        verify_only=args.verify_only,
    )


if __name__ == "__main__":
    main()
