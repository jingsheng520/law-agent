"""法条检索核心 v2：纯标准库，讲究召回准确而不是字面命中数。

三处改进（相对 v1 字面计数）：
1. 意图识别：先从问题里判断属于哪类法律主题（租赁/买卖/借贷/继承…），
   同主题的条文获得额外加成，避免泛泛的「担保」把租赁条文挤下去；
2. 同义词只做「一组」，命中一组里任一说法只记一次，防止刷分；
3. 停用该类问题的常见虚词，并按条文字数做轻度惩罚，避免长条文占便宜。
"""
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data" / "minfadian_articles.json"

CN_NUM = {"零": 0, "〇": 0, "一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
          "六": 6, "七": 7, "八": 8, "九": 9}

# 主题词 -> 该主题常见法条用语（一组内只计一次）
TOPICS = {
    "租赁": {
        "triggers": ["租房", "房东", "房客", "租客", "承租", "出租", "押金", "租金", "房子", "退租"],
        "terms": ["租赁合同", "承租人", "出租人", "租赁物", "租金", "转租", "押金", "返还"],
        # 民法典租赁合同章的范围（约 703-734 条）
        "range": (703, 734),
    },
    "买卖": {
        "triggers": ["网购", "买", "卖", "退货", "假货", "商品", "购物", "卖家", "买家"],
        "terms": ["买卖合同", "标的物", "出卖人", "买受人", "质量", "退货", "解除合同"],
        "range": (595, 647),
    },
    "借款": {
        "triggers": ["借钱", "借款", "欠钱", "利息", "还钱", "借条"],
        "terms": ["借款合同", "借款人", "贷款人", "利息", "偿还"],
        "range": (667, 680),
    },
    "违约": {
        "triggers": ["违约", "不履行", "耍赖", "赖账", "拖欠", "赔偿", "解约", "毁约"],
        "terms": ["违约责任", "违约金", "继续履行", "赔偿损失", "解除合同"],
        "range": (577, 594),
    },
    "侵权": {
        "triggers": ["侵权", "损害", "受伤", "赔偿", "赔钱"],
        "terms": ["侵权责任", "损害赔偿", "过错", "责任"],
        "range": (1164, 1258),
    },
    "继承": {
        "triggers": ["遗产", "继承", "遗嘱", "去世"],
        "terms": ["继承", "遗产", "遗嘱", "法定继承人"],
        "range": (1119, 1163),
    },
    "婚姻": {
        "triggers": ["离婚", "结婚", "夫妻", "彩礼", "共同财产"],
        "terms": ["离婚", "夫妻", "共同财产", "婚姻"],
        "range": (1040, 1118),
    },
    "无因管理": {
        "triggers": ["救", "帮忙", "见义勇为", "好心", "垫付", "替人"],
        "terms": ["无因管理", "受益", "适当补偿", "管理人"],
        "range": (979, 984),
    },
    "动物致害": {
        "triggers": ["狗", "猫", "宠物", "动物", "咬"],
        "terms": ["饲养的动物", "饲养人", "动物", "管理人"],
        "range": (1245, 1251),
    },
}

STOP = set("的了是在我你他她们都有和与及或就也还这那什么怎么办如何能不能可以吗呢吧啊呀哦嘛个把被给让对从而且还但就都很太没不")

# 关键词 -> 法条里真正会出现的说法。
# 这是关键：像「押金」，民法典全文一次都没提过，必须转译成
# 「返还」「租赁物」这些法条用语，检索才可能命中。
CONCEPTS = {
    "押金": ["押金", "返还", "结算", "扣除"],
    "定金": ["定金"],
    "不退": ["返还", "不返还", "拒不", "未返还"],
    "赖": ["违反约定", "不履行", "未按照", "承担违约责任"],
    "漏水": ["维修", "修缮", "维修义务"],
    "坏": ["维修", "毁损", "灭失", "损坏"],
    "扔": ["取回", "返还", "侵夺", "占有"],
    "东西": ["物品", "动产", "物"],
    "假货": ["质量", "瑕疵", "不符合质量要求"],
    "退货": ["退货", "解除合同", "拒绝"],
    "退": ["返还", "解除合同", "退货"],
    "修": ["维修", "修缮"],
    "欠": ["支付", "未支付", "未按照约定"],
    "还": ["返还", "偿还", "归还"],
    # 租住期间房子被卖 —— 买卖不破租赁（民法典第725条）
    "卖": ["所有权变动", "出卖", "转让"],
    "卖了": ["所有权变动", "出卖", "转让"],
    "搬走": ["继续履行", "不影响", "效力"],
    "赶": ["继续履行", "不影响", "效力"],
    "换了房主": ["所有权变动", "转让"],
    "新房东": ["所有权变动", "受让人"],
    "转手": ["所有权变动", "转让"],
    # 见义勇为 / 帮别人受伤 —— 无因管理（民法典第979条）
    "救": ["无因管理", "适当补偿", "受益"],
    "帮忙": ["无因管理", "受益"],
    "见义勇为": ["无因管理", "适当补偿"],
    "好心": ["无因管理", "受益人"],
    # 动物致害（民法典第1245条起）
    "狗": ["饲养的动物", "动物", "饲养人"],
    "宠物": ["饲养的动物", "饲养人"],
    "猫": ["饲养的动物", "饲养人"],
}


def cn_to_int(s: str) -> int:
    total = section = number = 0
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


def load_articles(path=None):
    p = Path(path) if path else DATA
    with open(p, encoding="utf8") as f:
        return json.load(f)


def detect_topics(query: str):
    """判断问题涉及哪些主题，按触发词命中数排序。"""
    hits = []
    for name, cfg in TOPICS.items():
        n = sum(1 for t in cfg["triggers"] if t in query)
        if n:
            hits.append((n, name))
    hits.sort(reverse=True)
    return [name for _, name in hits]


def group_terms(query: str, topic_names):
    """返回 [(组名, [候选词...], 权重)]，同组只计一次命中。

    权重设计：问题里的具体说法（押金/漏水/扔）权重最高，主题词次之。
    否则同一主题下的问题会返回一模一样的条文。
    """
    groups = []
    # 概念转译：把口语词换成法条用语，这是命中的关键
    for key, legal in CONCEPTS.items():
        if key in query:
            groups.append(("c:" + key, legal, 5.0))
    # 问题里的原词，权重低一些（很多词在法典里并不出现）
    # 先去标点再切词，否则会切出「合同，住」这种带标点的废词
    core = "".join(
        ch for ch in query
        if ch not in STOP and not ch.isspace() and ("\u4e00" <= ch <= "\u9fff" or ch.isalnum())
    )
    words = []
    for n in (4, 3, 2):
        for i in range(max(0, len(core) - n + 1)):
            w = core[i:i + n]
            if w not in words:
                words.append(w)
    for w in words:
        groups.append(("w:" + w, [w], 1.0 + len(w) * 0.3))
    # 主题用语作为背景
    for name in topic_names:
        cfg = TOPICS[name]
        groups.append((name, cfg["terms"], 1.0))
    return groups


def search(query: str, articles, top_k: int = 6):
    topic_names = detect_topics(query)
    groups = group_terms(query, topic_names)
    if not groups:
        return [], topic_names

    topic_ranges = [TOPICS[n]["range"] for n in topic_names]
    scored = []
    for a in articles:
        text = a["text"]
        num = a["num"]
        s = 0.0
        for gname, variants, weight in groups:
            if any(v in text for v in variants):
                s += weight
        if s <= 0:
            continue
        # 命中主题范围内的条文额外加分（这是最有效的一条）
        for lo, hi in topic_ranges:
            if lo <= num <= hi:
                s += 2.5
                break
        # 轻微惩罚超长条文，避免「什么都沾一点」的条文霸榜
        s -= len(text) / 4000.0
        scored.append((s, a))
    scored.sort(key=lambda x: -x[0])
    return [a for _, a in scored[:top_k]], topic_names


def build_answer_fallback(query, arts, topics):
    """没有模型时，用检索结果拼出一段可读的说明。"""
    if not arts:
        return ("在《民法典》中没有检索到与这个问题直接相关的条文。"
                "这个问题可能不属于民法调整范围，或者要看其他法律的规定。")
    head = "根据《民法典》检索到的相关条文：\n\n"
    body = "\n\n".join("%s\n%s" % (a["num_cn"], a["text"]) for a in arts)
    tail = "\n\n（以上为法条原文，本回答仅为法律知识科普，不构成正式法律意见。）"
    return head + body + tail


if __name__ == "__main__":
    arts = load_articles()
    tests = [
        "房东不退我押金怎么办",
        "租的房子漏水了谁修",
        "房东把我东西扔了",
        "网购买到假货能退吗",
        "朋友借钱不还怎么办",
    ]
    for q in tests:
        hits, topics = search(q, arts, 5)
        print("\n问：", q)
        print("  主题：", topics)
        for h in hits:
            print("   %-8s %s" % (h["num_cn"], h["text"][:60].replace("\n", " ")))
