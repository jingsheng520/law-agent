"""把官方法典文档切成逐条结构化数据，供法律智能体检索与引用。

数据来源：国家法律法规数据库 flk.npc.gov.cn（官方，无需登录）
《中华人民共和国民法典》bbbs = ff808081729d1efe01729d50b5c500bf
"""
import json
import os
import re

from docx import Document

OUT_DIR = r"C:\Users\lmx\Documents\deepseek-harness\default-workspace\lawagent"
DOCX = os.path.join(OUT_DIR, "minfadian.docx")
JSON_OUT = os.path.join(OUT_DIR, "minfadian_articles.json")

ART_RE = re.compile(r"^第([一二三四五六七八九十百零〇]+)条[　\s]*(.*)$")
CN_NUM = {"零": 0, "〇": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
          "六": 6, "七": 7, "八": 8, "九": 9}


def cn_to_int(s):
    """中文数字转阿拉伯数字（支持到千位，够法条用了）。"""
    if not s:
        return 0
    total, section, number = 0, 0, 0
    for ch in s:
        if ch in CN_NUM:
            number = CN_NUM[ch]
        elif ch == "十":
            section += (number or 1) * 10
            number = 0
        elif ch == "百":
            section += (number or 1) * 100
            number = 0
        elif ch == "千":
            section += (number or 1) * 1000
            number = 0
    return total + section + number


def main():
    doc = Document(DOCX)
    paras = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]

    # 目录部分跳过：目录里的条目没有条文正文
    try:
        toc_end = next(i for i, t in enumerate(paras) if ART_RE.match(t))
    except StopIteration:
        toc_end = 0

    articles = []
    book = chapter = section = ""
    cur = None
    body_start = False

    for text in paras:
        m = ART_RE.match(text)
        if m:
            if cur:
                articles.append(cur)
            cur = {
                "num": cn_to_int(m.group(1)),
                "num_cn": "第%s条" % m.group(1),
                "text": m.group(2).strip(),
                "book": book,
                "chapter": chapter,
                "section": section,
            }
            body_start = True
            continue
        if not body_start:
            continue
        if re.match(r"^第[一二三四五六七八九十]+编", text):
            book, chapter, section = text, "", ""
        elif re.match(r"^第[一二三四五六七八九十]+章", text):
            chapter, section = text, ""
        elif re.match(r"^第[一二三四五六七八九十]+节", text):
            section = text
        elif cur is not None:
            # 条文续行（款、项）
            cur["text"] += "\n" + text

    if cur:
        articles.append(cur)

    # 只保留正文条数最多的一遍（目录区也可能含『第X条』字样）
    with open(JSON_OUT, "w", encoding="utf8") as f:
        json.dump(articles, f, ensure_ascii=False, indent=1)

    nums = [a["num"] for a in articles]
    print("条文总数:", len(articles))
    print("编号范围:", min(nums), "-", max(nums))
    print("编号连续:", len(set(nums)) == len(nums) == (max(nums) - min(nums) + 1))
    print("输出:", JSON_OUT, "%.2f MB" % (os.path.getsize(JSON_OUT) / 1e6))
    print()
    for a in articles[:2]:
        print("  %s [%s]" % (a["num_cn"], a["chapter"]))
        print("   ", a["text"][:100])
    # 抽查押金/租赁相关
    for a in articles:
        if "押金" in a["text"]:
            print("\n含『押金』:", a["num_cn"], "|", a["text"][:120])


if __name__ == "__main__":
    main()
