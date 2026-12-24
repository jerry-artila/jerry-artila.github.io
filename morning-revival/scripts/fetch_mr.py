#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
《晨興聖言》Markdown 自動化擷取與驗證管線 (Morning Revival Fetcher)
遵循《專案規格.md》(SRS 3.0) 規範：
  1. Fetch: 自淡水會所來源網站（或本地快取檔）擷取最新週次內容
  2. Parse: 結構化解析特會名稱、週次、經文、完整 1～5 層綱目與每日信息（忠實保留原文出處與參讀）
  3. Export: 依 <特會名稱>/<第X週>/ 輸出 8 個獨立 .md 檔案（經文匯總.md、綱目.md、週一.md ～ 週六.md）並維護 series.json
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
DAYS = ["週一", "週二", "週三", "週四", "週五", "週六"]
EXPECTED_MD_FILES = ["經文匯總.md", "綱目.md"] + [f"{d}.md" for d in DAYS]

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
# 3. Markdown 生成器 (Markdown Renderers)
# ==============================================================================
def _strip_outer_quotes(text: str) -> str:
    """移除經文最外層包裹的『』或「」引號"""
    s = text.strip()
    if (s.startswith("『") and s.endswith("』")) or (s.startswith("「") and s.endswith("」")):
        return s[1:-1].strip()
    return s


def render_verses_summary_md(data: dict) -> str:
    """生成『經文匯總.md』（精簡 H1 標題＋分隔線、移除特會／讀經 metadata、經文去外層引號）"""
    title = f"{data['week_str']} 經文匯總：{data['main_title']}"
    lines = [f"# {title}", "", "---", ""]

    for d in DAYS:
        d_info = data["daily"].get(d, {"verses": []})
        lines.append(f"## {d}")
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

    return "\n".join(lines).rstrip() + "\n"


def render_outline_md(data: dict) -> str:
    """生成『綱目.md』（精簡 H1 標題＋分隔線、移除特會／讀經與每日進度標記，完整保留 1～5 層結構）"""
    title = f"{data['week_str']} 綱目：{data['main_title']}"
    lines = [f"# {title}", "", "---", ""]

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
            lines.append(f"## {entry['num']}{entry['text']}")
            lines.append("")
        elif etype == "l2":
            lines.append(f"### {entry['num']}{entry['text']}")
            lines.append("")
        elif etype == "l3":
            lines.append(f"{entry['num']}. {entry['text']}")
        elif etype == "l4":
            lines.append(f"   - **{entry['marker']}** {entry['text']}")
        elif etype == "l5":
            lines.append(f"     - **{entry['marker']}** {entry['text']}")

        prev_type = etype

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
    驗證單一週次子目錄之 8 個 Markdown 檔案。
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

        # 綱目結構檢查
        if fname == "綱目.md":
            if not re.search(r"^#\s+第[一二三四五六七八九十0-9]+週\s+綱目：", content, re.M):
                print(f"    ❌ [{label}/綱目.md] 缺少 H1 綱目主標題 (# 第X週 綱目：...)")
                passed = False
            if re.search(r"^>\s*\*\*【\s*週.+】\*\*", content, re.M):
                print(f"    ❌ [{label}/綱目.md] 不應包含每日進度標記 (> **【週X】**)")
                passed = False
            if not re.search(rf"^##\s+[{CN_NUM_CHARS}]、\S", content, re.M):
                print(f"    ❌ [{label}/綱目.md] 缺少第 1 層大點標題 (## 壹、...)")
                passed = False
            if not re.search(rf"^###\s+[{CN_ITEM_NUMS}]+、\S", content, re.M):
                print(f"    ❌ [{label}/綱目.md] 缺少第 2 層中點標題 (### 一、...)")
                passed = False

        # 經文匯總檢查
        if fname == "經文匯總.md":
            if not re.search(r"^#\s+第[一二三四五六七八九十0-9]+週\s+經文匯總：", content, re.M):
                print(f"    ❌ [{label}/經文匯總.md] 缺少 H1 經文匯總主標題 (# 第X週 經文匯總：...)")
                passed = False
            for d in DAYS:
                if f"## {d}" not in content:
                    print(f"    ❌ [{label}/經文匯總.md] 缺少『## {d}』區塊")
                    passed = False
            if "尚無經文資料" in content:
                warnings.append(f"[{label}/經文匯總.md] 偵測到來源網站有某日缺少經文資料")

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
                print(f"    ✔️ [{w_dir.name}] 8 個 Markdown 檔案全數通過驗證")
            else:
                passed = False

    if all_warnings:
        print("\n⚠️ 內容完整性提醒：")
        for w in all_warnings:
            print(f"  - {w}")

    if passed:
        print(f"\n✅ 共 {len(series_list)} 個特會、{total_weeks} 個週次（{total_weeks * 8} 個 .md 檔案）通過品質驗證！\n")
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

    # 1. 經文匯總.md
    (week_dir / "經文匯總.md").write_text(render_verses_summary_md(parsed), encoding="utf-8")
    print(f"✨ 已輸出: {series_slug}/{week_str}/經文匯總.md")

    # 2. 綱目.md
    (week_dir / "綱目.md").write_text(render_outline_md(parsed), encoding="utf-8")
    print(f"✨ 已輸出: {series_slug}/{week_str}/綱目.md")

    # 3. 週一.md ～ 週六.md
    for d in DAYS:
        (week_dir / f"{d}.md").write_text(render_daily_md(parsed, d), encoding="utf-8")
        print(f"✨ 已輸出: {series_slug}/{week_str}/{d}.md")

    # 4. 品質驗證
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
