from collections import defaultdict
from functools import wraps
import hashlib
import os
import re
import time

import jieba
import openai
from flask import Flask, jsonify, json, redirect, render_template, request, session, url_for
from flask_cors import CORS
from openai import OpenAI
from openai import APIConnectionError, APIError, AuthenticationError, RateLimitError
from py2neo import Graph, Node, NodeMatcher, RelationshipMatcher


NEO4J_URL = os.getenv("NEO4J_URL", "bolt://localhost:7687")
NEO4J_USER = os.getenv("NEO4J_USER", "neo4j")
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "12345678")

DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "sk-81140f5ea32a4179a7f68def8de63ece")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")

FALLBACK_MESSAGE = "抱歉，我暂时没有在知识图谱中找到明确答案，已为你切换到 AI 补充回答。"
EMPTY_MESSAGE = "抱歉，我没有理解你的问题。你可以直接询问疾病的症状、检查、治疗或饮食建议。"
MEDICAL_NOTICE = "系统回答仅供学习参考，如症状明显或持续加重，请及时到正规医疗机构就诊。"

SYMPTOM_TERMS = [
    "发热", "高热", "低热", "寒战", "盗汗", "乏力", "消瘦", "食欲不振", "体重下降",
    "咳嗽", "咳痰", "咯血", "气促", "呼吸困难", "胸痛", "胸闷", "心悸", "心慌",
    "头痛", "头晕", "眩晕", "昏厥", "意识障碍", "昏迷", "抽搐", "瘫痪",
    "腹痛", "腹胀", "腹泻", "恶心", "呕吐", "便血", "便秘", "黄疸", "腹水",
    "皮疹", "瘙痒", "紫癜", "瘀斑", "水肿", "红肿", "溃疡", "水疱", "红斑",
    "淋巴结肿大", "肝脾肿大", "甲状腺肿大", "乳房肿块",
    "关节痛", "肌肉痛", "背痛", "腰痛", "颈痛", "肢体麻木", "感觉异常", "运动障碍",
    "视力下降", "视力模糊", "复视", "失明", "眼痛", "畏光", "流泪", "结膜充血",
    "听力下降", "耳鸣", "耳痛", "耳聋", "鼻衄", "鼻塞", "流涕", "咽痛",
    "牙龈出血", "口腔溃疡", "声音嘶哑", "吞咽困难",
    "尿频", "尿急", "尿痛", "血尿", "蛋白尿", "少尿", "无尿", "多尿",
    "月经紊乱", "闭经", "阴道出血", "不孕",
    "贫血", "出血倾向", "易骨折", "生长发育迟缓",
    "焦虑", "抑郁", "失眠", "记忆力减退", "性格改变",
    "血压升高", "血压降低", "血糖升高", "血脂异常",
]

CHECK_TERMS = [
    "血常规", "尿常规", "大便常规", "生化检查", "肝功能", "肾功能", "血糖", "血脂",
    "CT", "增强CT", "头部CT", "胸部CT", "腹部CT", "CT扫描",
    "MRI", "头部MRI", "脑部MRI", "腰椎MRI", "颈椎MRI", "MRI检查",
    "B超", "腹部B超", "心脏彩超", "超声心动图",
    "X线", "胸部X线", "X光片",
    "心电图", "动态心电图", "心电图检查",
    "胃镜", "肠镜", "支气管镜", "膀胱镜", "宫腔镜", "腹腔镜",
    "病理检查", "活检", "穿刺活检", "细胞学检查",
    "细菌培养", "药敏试验", "病毒检测", "PCR检测", "核酸检测",
    "肺功能检查", "骨密度测定", "眼底检查", "脑电图", "肌电图",
    "血管造影", "DSA", "PET-CT", "骨扫描",
]

DISEASE_KEYWORDS = [
    "流感", "感冒", "肺炎", "肝炎", "肾炎", "肠炎", "胃炎", "脑炎",
    "高血压", "糖尿病", "心脏病", "癌症", "肿瘤", "白血病",
    "中风", "脑梗", "心梗", "血栓", "出血", "贫血",
    "骨折", "脱位", "关节炎", "痛风", "骨质疏松",
    "哮喘", "支气管炎", "肺炎", "肺结核",
    "胆结石", "肾结石", "阑尾炎", "胆囊炎",
    "皮肤病", "湿疹", "荨麻疹", "皮炎", "痤疮",
    "感冒", "流感", "麻疹", "水痘", "手足口",
    "梅毒", "艾滋病", "淋病",
]

RELATION_DISPLAY = {
    "症状": "临床表现",
    "检查项目": "推荐检查",
    "诊断依据": "确诊依据",
    "治疗方案": "治疗方案",
    "饮食指导": "饮食建议",
    "相似疾病": "相似疾病",
}

RELATION_ORDER = ["症状", "检查项目", "诊断依据", "治疗方案", "饮食指导", "相似疾病"]
SUPPORTED_LABELS = ["疾病", "临床表现", "推荐检查", "确诊依据", "治疗方案", "饮食建议"]

INTENT_CONFIG = [
    {
        "intent": "symptom",
        "title": "临床表现",
        "relations": ["症状"],
        "keywords": ["症状", "表现", "临床表现", "不舒服", "反应"],
    },
    {
        "intent": "check",
        "title": "推荐检查",
        "relations": ["检查项目"],
        "keywords": ["检查", "查什么", "查哪些", "确诊", "推荐检查", "化验", "ct", "mri"],
    },
    {
        "intent": "diagnosis",
        "title": "确诊依据",
        "relations": ["诊断依据"],
        "keywords": ["诊断", "确诊", "依据", "判断", "怎么确定"],
    },
    {
        "intent": "treatment",
        "title": "治疗方案",
        "relations": ["治疗方案"],
        "keywords": ["治疗", "怎么治", "如何治疗", "用药", "方案"],
    },
    {
        "intent": "diet",
        "title": "饮食建议",
        "relations": ["饮食指导"],
        "keywords": ["饮食", "吃什么", "忌口", "饮食建议", "食谱"],
    },
    {
        "intent": "similar",
        "title": "相似疾病",
        "relations": ["相似疾病"],
        "keywords": ["相似", "像什么", "类似", "还有什么病", "相关疾病", "同类型"],
    },
]

CONTEXT_WORDS = ["它", "这个病", "该病", "这种病", "那这个", "那它", "这个", "它的"]

REASONING_PATTERNS = [
    {
        "type": "reverse_diagnosis",
        "keywords": ["可能是什么病", "什么病", "得了什么", "是不是", "可能是", "怀疑是", "会不会是", "什么疾病"],
        "desc": "根据症状反推疾病",
    },
    {
        "type": "compare",
        "keywords": ["区别", "不同", "差异", "对比", "有什么不同", "哪个严重", "哪个好治", "相比"],
        "desc": "两种疾病对比",
    },
    {
        "type": "aggregate",
        "keywords": ["哪些病", "什么病需要", "什么病要", "哪些疾病", "什么病会"],
        "desc": "按属性反查疾病",
    },
    {
        "type": "path",
        "keywords": ["引发", "导致", "有关", "关联", "相关", "引起", "发展成", "变成"],
        "desc": "路径推理",
    },
]

graph = Graph(NEO4J_URL, auth=(NEO4J_USER, NEO4J_PASSWORD))
matcher = NodeMatcher(graph)

app = Flask(__name__)
CORS(app, supports_credentials=True)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "your_secret_key")
app.config["PERMANENT_SESSION_LIFETIME"] = 3600
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0


@app.after_request
def add_no_cache_headers(response):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response

all_entities = []
all_rel = []
entity_label_map = {}


def encrypt_password(password):
    md5 = hashlib.md5()
    md5.update(password.encode("utf-8"))
    return md5.hexdigest()


def login_required(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if "username" not in session:
            return redirect(url_for("login"))
        return func(*args, **kwargs)

    return wrapper


def refresh_graph_metadata():
    global all_entities, all_rel, entity_label_map

    entity_label_map = {}
    all_entities = []
    all_rel = []

    try:
        rows = graph.run(
            """
            MATCH (n)
            WHERE any(label in labels(n) WHERE label IN $labels)
            RETURN n.name AS name, labels(n)[0] AS label
            """
            ,
            labels=SUPPORTED_LABELS,
        ).data()
        for row in rows:
            name = (row.get("name") or "").strip()
            if not name:
                continue
            entity_label_map[name] = row.get("label", "")
            all_entities.append(name)
    except Exception as exc:
        print(f"[初始化错误] 加载实体数据失败: {exc}")

    try:
        rel_rows = graph.run("CALL db.relationshipTypes()").data()
        all_rel = [row["relationshipType"] for row in rel_rows]
    except Exception as exc:
        print(f"[初始化错误] 加载关系数据失败: {exc}")

    all_entities = sorted(set(all_entities), key=lambda item: (-len(item), item))
    for word in all_entities + all_rel:
        try:
            jieba.add_word(word)
        except Exception:
            pass


def safe_strip(text):
    return (text or "").strip()


def shorten_text(text, limit=110):
    text = safe_strip(text)
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def split_text_points(text, max_items=3):
    text = safe_strip(text)
    if not text:
        return []
    parts = [item.strip(" ；;，,。") for item in re.split(r"[。；;]\s*", text) if item.strip()]
    if not parts:
        return [text]
    return parts[:max_items]


def detect_entities(query):
    query = safe_strip(query)
    if not query:
        return []

    found = []
    seen = set()

    for token in jieba.lcut(query):
        if token in entity_label_map and token not in seen:
            found.append(token)
            seen.add(token)

    for entity in all_entities:
        if entity in query and entity not in seen:
            found.append(entity)
            seen.add(entity)
        if len(found) >= 5:
            break

    if not found and any(word in query for word in CONTEXT_WORDS):
        last_entity = session.get("last_entity")
        if last_entity:
            found.append(last_entity)

    for term in CHECK_TERMS:
        if term in query and term not in seen:
            found.append(term)
            seen.add(term)
        if len(found) >= 5:
            break

    for keyword in DISEASE_KEYWORDS:
        if keyword in query and keyword not in seen:
            found.append(keyword)
            seen.add(keyword)
        if len(found) >= 5:
            break

    return found[:5]


def detect_intent(query):
    query_lower = safe_strip(query).lower()
    for config in INTENT_CONFIG:
        if any(keyword in query_lower for keyword in config["keywords"]):
            return config
    return None


def query_entity_relations(entity_name, relation_name=None):
    if relation_name:
        cypher_sql = """
            MATCH (n {name: $name})-[r]->(p)
            WHERE type(r) = $relation
            RETURN n, r, p
        """
        return graph.run(cypher_sql, name=entity_name, relation=relation_name).data()

    cypher_sql = """
        MATCH (n {name: $name})-[r]-(p)
        RETURN n, r, p
    """
    return graph.run(cypher_sql, name=entity_name).data()


def query_entity_relation(entity_a, entity_b):
    cypher_sql = """
        MATCH (n {name: $entity_a})-[r]-(p {name: $entity_b})
        RETURN n, r, p
    """
    return graph.run(cypher_sql, entity_a=entity_a, entity_b=entity_b).data()


def build_cards_from_records(records, preferred_relations=None):
    grouped = defaultdict(list)
    for item in records:
        rel_name = type(item["r"]).__name__
        target_name = dict(item["p"]).get("name", "")
        if target_name:
            grouped[rel_name].append(target_name)

    relation_names = preferred_relations or RELATION_ORDER + [name for name in grouped if name not in RELATION_ORDER]
    cards = []
    for relation_name in relation_names:
        values = grouped.get(relation_name, [])
        if not values:
            continue
        unique_values = []
        for value in values:
            if value not in unique_values:
                unique_values.append(value)
        cards.append(
            {
                "relation": relation_name,
                "title": RELATION_DISPLAY.get(relation_name, relation_name),
                "items": unique_values[:4],
                "preview": [shorten_text(value, 80) for value in unique_values[:2]],
            }
        )
    return cards


def build_entity_summary(entity_name, cards, intent_title=None):
    if not cards:
        return f"知识图谱中暂时没有找到与“{entity_name}”相关的结构化信息。"

    if intent_title:
        first_preview = cards[0]["preview"][0] if cards[0]["preview"] else cards[0]["items"][0]
        return f"已为你定位到“{entity_name}”的{intent_title}信息，重点内容是：{first_preview}"

    summary_parts = []
    for card in cards[:3]:
        if not card["preview"]:
            continue
        summary_parts.append(f"{card['title']}：{card['preview'][0]}")
    if not summary_parts:
        return f"已为你整理“{entity_name}”的知识图谱信息。"
    return f"已为你整理“{entity_name}”的关键信息：" + "；".join(summary_parts)


def detect_reasoning_type(query):
    query_lower = safe_strip(query).lower()
    for pattern in REASONING_PATTERNS:
        if any(kw in query_lower for kw in pattern["keywords"]):
            return pattern["type"]
    return None


def reason_reverse_diagnosis(query, entities):
    symptom_entities = [e for e in entities if entity_label_map.get(e) == "临床表现"]
    if not symptom_entities:
        disease_entities = [e for e in entities if entity_label_map.get(e) == "疾病"]
        if disease_entities:
            return None
        potential_symptoms = [e for e in entities if e not in entity_label_map or entity_label_map.get(e) != "疾病"]
        if potential_symptoms:
            symptom_entities = potential_symptoms

    if not symptom_entities:
        all_symptom_terms = SYMPTOM_TERMS
        found_symptoms = [s for s in all_symptom_terms if s in query]
        if found_symptoms:
            symptom_entities = found_symptoms[:5]

    if not symptom_entities:
        return None

    symptom_list = symptom_entities[:5]
    cypher = """
        MATCH (d:疾病)-[:症状]->(s:临床表现)
        WHERE s.name IN $symptoms
        WITH d, collect(s.name) AS matched_symptoms, size(collect(s.name)) AS match_count
        ORDER BY match_count DESC
        LIMIT 6
        RETURN d.name AS disease, matched_symptoms, match_count
    """
    try:
        rows = graph.run(cypher, symptoms=symptom_list).data()
    except Exception as exc:
        print(f"[推理-反向诊断] 查询失败: {exc}")
        return None

    if not rows:
        return None

    cards = []
    disease_items = []
    for row in rows:
        disease_name = row["disease"]
        matched = row["matched_symptoms"]
        count = row["match_count"]
        total = len(symptom_list)
        pct = int(count * 100 / total) if total > 0 else 0
        disease_items.append(f"{disease_name}（匹配{count}/{total}个症状，{pct}%吻合）")

    cards.append({
        "relation": "reverse_diagnosis",
        "title": "可能的疾病（按症状匹配度排序）",
        "items": disease_items,
        "preview": disease_items[:3],
    })

    summary = f"根据你描述的症状「{'、'.join(symptom_list)}」，知识图谱推理发现 {len(rows)} 种可能的疾病，最可能的是「{rows[0]['disease']}」（匹配{rows[0]['match_count']}个症状）。"

    return {
        "source": "graph_reasoning",
        "source_label": "图谱推理",
        "summary": summary,
        "cards": cards,
        "matched_entities": symptom_list,
        "intent": "reverse_diagnosis",
    }


def reason_compare(entities):
    if len(entities) < 2:
        return None

    disease_candidates = []
    for e in entities:
        if entity_label_map.get(e) == "疾病":
            disease_candidates.append(e)
        else:
            cypher_check = "MATCH (d:疾病 {name: $name}) RETURN count(d) AS cnt"
            try:
                cnt = int(graph.run(cypher_check, name=e).evaluate() or 0)
                if cnt > 0:
                    disease_candidates.append(e)
            except:
                continue

    if len(disease_candidates) < 2:
        for e in entities:
            if e not in disease_candidates:
                cypher_fuzzy = "MATCH (d:疾病) WHERE d.name CONTAINS $name RETURN d.name LIMIT 1"
                try:
                    result = graph.run(cypher_fuzzy, name=e).data()
                    if result:
                        disease_candidates.append(result[0]["d.name"])
                except:
                    continue

    if len(disease_candidates) < 2:
        return None

    d1, d2 = disease_candidates[0], disease_candidates[1]

    cypher = """
    MATCH (d:疾病 {name: $d1})-[r1:症状]->(s:临床表现)
    RETURN collect(DISTINCT s.name) AS d1_symptoms
    """
    try:
        d1_data = graph.run(cypher, d1=d1).data()
        d2_data = graph.run(cypher, d1=d2).data()
    except Exception as exc:
        print(f"[推理-对比] 查询失败: {exc}")
        return None

    d1_symptoms = set(d1_data[0]["d1_symptoms"]) if d1_data else set()
    d2_symptoms = set(d2_data[0]["d1_symptoms"]) if d2_data else set()

    shared = d1_symptoms & d2_symptoms
    only_d1 = d1_symptoms - d2_symptoms
    only_d2 = d2_symptoms - d1_symptoms

    cards = []

    if shared:
        cards.append({
            "relation": "compare_shared",
            "title": f"共同症状（{len(shared)}个）",
            "items": sorted(list(shared))[:8],
            "preview": sorted(list(shared))[:3],
        })
    if only_d1:
        cards.append({
            "relation": "compare_d1_only",
            "title": f"{d1}独有症状（{len(only_d1)}个）",
            "items": sorted(list(only_d1))[:6],
            "preview": sorted(list(only_d1))[:2],
        })
    if only_d2:
        cards.append({
            "relation": "compare_d2_only",
            "title": f"{d2}独有症状（{len(only_d2)}个）",
            "items": sorted(list(only_d2))[:6],
            "preview": sorted(list(only_d2))[:2],
        })

    for rel_type, rel_label in [("治疗方案", "治疗方案"), ("推荐检查", "推荐检查")]:
        cypher_detail = f"""
        MATCH (d:疾病 {{name: $name}})-[:{rel_type}]->(t)
        RETURN collect(DISTINCT t.name) AS items
        """
        try:
            r1 = graph.run(cypher_detail, name=d1).data()
            r2 = graph.run(cypher_detail, name=d2).data()
            items1 = set(r1[0]["items"]) if r1 else set()
            items2 = set(r2[0]["items"]) if r2 else set()
            shared_items = items1 & items2
            diff_items = (items1 | items2) - shared_items
            if shared_items or diff_items:
                card_items = []
                if shared_items:
                    card_items.append(f"共同: {'、'.join(sorted(list(shared_items))[:4])}")
                d1_only = items1 - items2
                d2_only = items2 - items1
                if d1_only:
                    card_items.append(f"{d1}: {'、'.join(sorted(list(d1_only))[:3])}")
                if d2_only:
                    card_items.append(f"{d2}: {'、'.join(sorted(list(d2_only))[:3])}")
                cards.append({
                    "relation": f"compare_{rel_type}",
                    "title": rel_label + "对比",
                    "items": card_items,
                    "preview": card_items[:2],
                })
        except:
            pass

    if not cards:
        return None

    summary = f"「{d1}」和「{d2}」的症状对比：共同症状{len(shared)}个，{d1}独有{len(only_d1)}个，{d2}独有{len(only_d2)}个。"

    return {
        "source": "graph_reasoning",
        "source_label": "图谱推理",
        "summary": summary,
        "cards": cards,
        "matched_entities": [d1, d2],
        "intent": "compare",
    }


def reason_aggregate(query, entities):
    non_disease = [e for e in entities if entity_label_map.get(e) != "疾病"]
    
    if not non_disease:
        for term in CHECK_TERMS:
            if term in query:
                non_disease.append(term)
                break

    if not non_disease:
        return None

    target = non_disease[0]
    target_label = entity_label_map.get(target, "")

    rel_map = {
        "临床表现": "症状",
        "推荐检查": "检查项目",
        "治疗方案": "治疗方案",
        "饮食建议": "饮食指导",
        "确诊依据": "诊断依据",
    }

    rel_name = rel_map.get(target_label)
    if not rel_name:
        for rn in rel_map.values():
            cypher_check = f"MATCH (d:疾病)-[:{rn}]->(t) WHERE t.name CONTAINS $name RETURN count(d) AS cnt"
            try:
                cnt = int(graph.run(cypher_check, name=target).evaluate() or 0)
                if cnt > 0:
                    rel_name = rn
                    break
            except:
                continue

    if not rel_name:
        return None

    cypher = f"""
    MATCH (d:疾病)-[:{rel_name}]->(t)
    WHERE t.name CONTAINS $target
    RETURN d.name AS disease
    ORDER BY d.name
    LIMIT 20
    """
    try:
        rows = graph.run(cypher, target=target).data()
    except Exception as exc:
        print(f"[推理-聚合] 查询失败: {exc}")
        return None

    if not rows:
        return None

    disease_names = [r["disease"] for r in rows]
    cards = [{
        "relation": "aggregate",
        "title": f"涉及「{target}」的疾病（共{len(disease_names)}种）",
        "items": disease_names,
        "preview": disease_names[:4],
    }]

    summary = f"知识图谱中，有 {len(disease_names)} 种疾病涉及「{target}」，包括：{'、'.join(disease_names[:5])}等。"

    return {
        "source": "graph_reasoning",
        "source_label": "图谱推理",
        "summary": summary,
        "cards": cards,
        "matched_entities": [target],
        "intent": "aggregate",
    }


def reason_path(entities):
    disease_entities = [e for e in entities if entity_label_map.get(e) == "疾病"]
    
    if not disease_entities:
        for e in entities:
            cypher_check = "MATCH (d:疾病 {name: $name}) RETURN count(d) AS cnt"
            try:
                cnt = int(graph.run(cypher_check, name=e).evaluate() or 0)
                if cnt > 0:
                    disease_entities.append(e)
                    break
            except:
                continue

    if not disease_entities:
        for e in entities:
            cypher_fuzzy = "MATCH (d:疾病) WHERE d.name CONTAINS $name RETURN d.name LIMIT 1"
            try:
                result = graph.run(cypher_fuzzy, name=e).data()
                if result:
                    disease_entities.append(result[0]["d.name"])
                    break
            except:
                continue

    if not disease_entities:
        return None

    disease_name = disease_entities[0]

    cypher = """
    MATCH (d1:疾病 {name: $name})-[:相似疾病]->(d2:疾病)
    RETURN d2.name AS related_disease, 
           d1.name + '<->' + d2.name AS rel_key
    UNION
    MATCH (d2:疾病)-[:相似疾病]->(d1:疾病 {name: $name})
    RETURN d2.name AS related_disease,
           d2.name + '<->' + d1.name AS rel_key
    """
    try:
        rows = graph.run(cypher, name=disease_name).data()
    except:
        rows = []

    related_diseases = list(dict.fromkeys([r["related_disease"] for r in rows]))[:8]

    cypher2 = """
    MATCH (d:疾病 {name: $name})-[r:症状]->(s:临床表现)
    RETURN collect(DISTINCT s.name) AS symptoms
    """
    try:
        symptom_data = graph.run(cypher2, name=disease_name).data()
        symptoms = symptom_data[0]["symptoms"] if symptom_data else []
    except:
        symptoms = []

    cards = []

    if related_diseases:
        cards.append({
            "relation": "path_similar",
            "title": "相关/相似疾病",
            "items": related_diseases,
            "preview": related_diseases[:4],
        })

    if symptoms:
        cypher3 = """
        MATCH (other:疾病)-[:症状]->(s:临床表现)
        WHERE s.name IN $symptoms AND other.name <> $name
        WITH other, count(s) AS shared_count
        WHERE shared_count >= 2
        ORDER BY shared_count DESC
        LIMIT 8
        RETURN other.name AS disease, shared_count
        """
        try:
            path_rows = graph.run(cypher3, symptoms=symptoms, name=disease_name).data()
            if path_rows:
                path_items = [f"{r['disease']}（{r['shared_count']}个共同症状）" for r in path_rows]
                cards.append({
                    "relation": "path_symptom_link",
                    "title": "通过共享症状关联的疾病",
                    "items": path_items,
                    "preview": path_items[:3],
                })
        except:
            pass

    if not cards:
        return None

    summary = f"「{disease_name}」的关联疾病推理："
    if related_diseases:
        summary += f"图谱中直接标记为相似的有{len(related_diseases)}种；"
    summary += "以下是通过共享症状路径发现的关联疾病。"

    return {
        "source": "graph_reasoning",
        "source_label": "图谱推理",
        "summary": summary,
        "cards": cards,
        "matched_entities": [disease_name],
        "intent": "path",
    }


def build_graph_answer(question):
    entities = detect_entities(question)
    intent = detect_intent(question)
    reasoning_type = detect_reasoning_type(question)

    reasoning_result = None

    if reasoning_type == "reverse_diagnosis":
        reasoning_result = reason_reverse_diagnosis(question, entities)

    if not reasoning_result and reasoning_type == "compare" and len(entities) >= 2:
        reasoning_result = reason_compare(entities)

    if not reasoning_result and reasoning_type == "aggregate":
        reasoning_result = reason_aggregate(question, entities)

    if not reasoning_result and reasoning_type == "path":
        reasoning_result = reason_path(entities)

    if not reasoning_result and intent:
        reasoning_result = reason_intent(intent, entities)

    if reasoning_result:
        return reasoning_result

    if not entities:
        return None

    if len(entities) >= 2:
        disease_entities = [e for e in entities if entity_label_map.get(e) == "疾病"]
        if len(disease_entities) >= 2 and not intent:
            result = reason_compare(entities)
            if result:
                return result

        entity_a, entity_b = entities[0], entities[1]
        records = query_entity_relation(entity_a, entity_b)
        if not records:
            return None

        relation_items = []
        for item in records:
            relation_items.append(f"{dict(item['n']).get('name', entity_a)} - {type(item['r']).__name__} - {dict(item['p']).get('name', entity_b)}")

        return {
            "source": "graph",
            "source_label": "知识图谱",
            "summary": f"知识图谱显示“{entity_a}”和“{entity_b}”之间存在直接关系。",
            "cards": [{"title": "实体关系", "items": relation_items[:6], "relation": "实体关系"}],
            "matched_entities": [entity_a, entity_b],
            "intent": intent["intent"] if intent else "relationship",
        }

    entity_name = entities[0]
    relation_names = intent["relations"] if intent else None
    records = []

    if relation_names:
        for relation_name in relation_names:
            records.extend(query_entity_relations(entity_name, relation_name))
    else:
        records = query_entity_relations(entity_name)

    cards = build_cards_from_records(records, relation_names)
    if not cards:
        return None

    return {
        "source": "graph",
        "source_label": "知识图谱",
        "summary": build_entity_summary(entity_name, cards, intent["title"] if intent else None),
        "cards": cards,
        "matched_entities": [entity_name],
        "intent": intent["intent"] if intent else "overview",
    }


def reason_intent(intent, entities):
    if not entities:
        return None

    entity_name = entities[0]
    relation_names = intent.get("relations") if intent else None
    records = []

    if relation_names:
        for relation_name in relation_names:
            records.extend(query_entity_relations(entity_name, relation_name))
    else:
        records = query_entity_relations(entity_name)

    cards = build_cards_from_records(records, relation_names)
    if not cards:
        return None

    return {
        "source": "graph",
        "source_label": "知识图谱",
        "summary": build_entity_summary(entity_name, cards, intent.get("title") if intent else None),
        "cards": cards,
        "matched_entities": [entity_name],
        "intent": intent["intent"] if intent else "overview",
    }


def call_deepseek_api(question):
    if not DEEPSEEK_API_KEY:
        print("[DeepSeek] API Key 未配置")
        return "当前没有配置 DeepSeek API Key，请先在环境变量中配置 DEEPSEEK_API_KEY。"

    try:
        print(f"[DeepSeek] 开始调用 API，问题：{question}")
        print(f"[DeepSeek] API Key: {DEEPSEEK_API_KEY[:8]}...")
        print(f"[DeepSeek] Base URL: {DEEPSEEK_BASE_URL}")
        
        client = OpenAI(
            api_key=DEEPSEEK_API_KEY,
            base_url=DEEPSEEK_BASE_URL
        )
        
        print("[DeepSeek] 创建客户端成功")
        
        response = client.chat.completions.create(
            model="deepseek-chat",
            messages=[
                {"role": "system", "content": "你是一位医疗知识问答助手，专注于提供专业、简洁、易懂的医学信息。当用户询问你的身份时，只回答你是医疗知识问答助手，不要提及DeepSeek或其他技术细节。请用中文回答问题，并提醒用户在严重情况下及时就医。"},
                {"role": "user", "content": question},
            ],
            temperature=0.7,
            max_tokens=1200,
            stream=False,
        )
        
        print("[DeepSeek] API 调用成功")
        print(f"[DeepSeek] 响应：{response.choices[0].message.content[:100]}...")
        
        return response.choices[0].message.content.strip()
    except AuthenticationError as e:
        print(f"[DeepSeek] 认证错误：{e}")
        return "DeepSeek API Key 无效或已过期，请检查配置。"
    except RateLimitError as e:
        print(f"[DeepSeek] 速率限制错误：{e}")
        return "DeepSeek 调用频率过高或额度不足，请稍后再试。"
    except APIConnectionError as e:
        print(f"[DeepSeek] 连接错误：{e}")
        return "当前无法连接到 DeepSeek 服务，请检查网络连接或代理设置。"
    except APIError as e:
        print(f"[DeepSeek] API 错误：{e}")
        return f"DeepSeek 服务返回错误：{e}"
    except Exception as e:
        print(f"[DeepSeek] 未知错误：{e}")
        import traceback
        traceback.print_exc()
        return f"调用 DeepSeek 时出现异常：{e}"


def save_question_history(username, question, payload):
    try:
        history_node = Node(
            "QuestionHistory",
            username=username,
            question=question,
            answer=payload.get("summary", ""),
            source=payload.get("source_label", ""),
            intent=payload.get("intent", ""),
            matched_entities="、".join(payload.get("matched_entities", [])),
            created_at=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
        )
        graph.create(history_node)
    except Exception as exc:
        print(f"[历史记录] 保存失败: {exc}")


def build_ai_payload(question):
    entities = detect_entities(question)
    graph_context = ""

    if entities:
        entity_name = entities[0]
        context_parts = []

        for rel, label in [("症状", "临床表现"), ("检查项目", "推荐检查"),
                           ("治疗方案", "治疗方案"), ("饮食指导", "饮食建议")]:
            cypher = f"MATCH (d:疾病 {{name: $name}})-[:{rel}]->(n) RETURN collect(n.name) AS items"
            try:
                result = graph.run(cypher, name=entity_name).data()
                items = result[0]["items"] if result and result[0]["items"] else []
                if items:
                    context_parts.append(f"「{entity_name}」的{label}：{'、'.join(items[:6])}")
            except:
                pass

        if context_parts:
            graph_context = "以下是知识图谱中已有的相关信息：\n" + "\n".join(context_parts) + "\n\n"

    answer = call_deepseek_api(graph_context + question)
    points = split_text_points(answer, max_items=4)
    return {
        "source": "ai",
        "source_label": "AI 补充",
        "summary": answer,
        "cards": [{"title": "AI 建议", "items": points or [answer], "relation": "AI"}],
        "matched_entities": entities,
        "intent": "ai_fallback",
    }


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = safe_strip(request.form.get("username"))
        password = safe_strip(request.form.get("password"))
        confirm_pwd = safe_strip(request.form.get("confirm_pwd"))

        if not username or not password:
            return jsonify({"status": "error", "message": "用户名和密码不能为空。"})
        if password != confirm_pwd:
            return jsonify({"status": "error", "message": "两次输入的密码不一致。"})

        user_node = matcher.match("User", name=username).first()
        if user_node:
            return jsonify({"status": "error", "message": "用户名已存在。"})

        try:
            user = Node(
                "User",
                name=username,
                password=encrypt_password(password),
                register_time=time.strftime("%Y-%m-%d %H:%M:%S", time.localtime()),
            )
            graph.create(user)
            return jsonify({"status": "success", "message": "注册成功，请登录。"})
        except Exception as exc:
            return jsonify({"status": "error", "message": f"注册失败：{exc}"})

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = safe_strip(request.form.get("username"))
        password = safe_strip(request.form.get("password"))

        user_node = matcher.match("User", name=username).first()
        if not user_node:
            return jsonify({"status": "error", "message": "用户名不存在。"})

        if user_node["password"] != encrypt_password(password):
            return jsonify({"status": "error", "message": "密码错误。"})

        session["username"] = username
        session.permanent = True
        return jsonify({"status": "success", "message": "登录成功", "redirect": "/"})

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.pop("username", None)
    session.pop("last_entity", None)
    return redirect(url_for("login"))


@app.route("/", methods=["GET", "POST"])
@login_required
def query_node():
    return render_template("query_node.html", username=session["username"])


@app.route("/answer_robot", methods=["GET", "POST"])
@login_required
def answer_robot():
    return render_template("answer_robot.html", username=session["username"])


@app.route("/disease_search", methods=["GET", "POST"])
@login_required
def disease_search():
    return render_template("disease_search.html", username=session["username"])


@app.route("/api/disease_search")
@login_required
def api_disease_search():
    keyword = safe_strip(request.args.get("q"))
    page = request.args.get("page", 1, type=int)
    page_size = request.args.get("page_size", 12, type=int)
    if page < 1:
        page = 1
    if page_size < 1 or page_size > 50:
        page_size = 12

    items = []
    total = 0

    try:
        if keyword:
            count_sql = """
                MATCH (n:疾病)
                WHERE n.name CONTAINS $keyword
                RETURN count(n) AS cnt
            """
            total = graph.run(count_sql, keyword=keyword).evaluate() or 0

            skip = (page - 1) * page_size
            cypher_sql = """
                MATCH (n:疾病)
                WHERE n.name CONTAINS $keyword
                OPTIONAL MATCH (n)-[r1:症状]->(s)
                OPTIONAL MATCH (n)-[r2:治疗方案]->(t)
                OPTIONAL MATCH (n)-[r3:饮食指导]->(d)
                RETURN n.name AS name,
                       collect(DISTINCT s.name) AS symptoms,
                       t.name AS treatment,
                       d.name AS diet
                ORDER BY n.name
                SKIP $skip LIMIT $limit
            """
            rows = graph.run(cypher_sql, keyword=keyword, skip=skip, limit=page_size).data()
        else:
            count_sql = "MATCH (n:疾病) RETURN count(n) AS cnt"
            total = graph.run(count_sql).evaluate() or 0

            skip = (page - 1) * page_size
            cypher_sql = """
                MATCH (n:疾病)
                OPTIONAL MATCH (n)-[r1:症状]->(s)
                OPTIONAL MATCH (n)-[r2:治疗方案]->(t)
                OPTIONAL MATCH (n)-[r3:饮食指导]->(d)
                RETURN n.name AS name,
                       collect(DISTINCT s.name) AS symptoms,
                       t.name AS treatment,
                       d.name AS diet
                ORDER BY n.name
                SKIP $skip LIMIT $limit
            """
            rows = graph.run(cypher_sql, skip=skip, limit=page_size).data()

        for row in rows:
            name = row.get("name", "").strip()
            if not name:
                continue

            symptoms = row.get("symptoms") or []
            if isinstance(symptoms, list) and len(symptoms) == 1 and not symptoms[0]:
                symptoms = []

            items.append({
                "name": name,
                "symptoms": symptoms[:8],
                "treatment": safe_strip(row.get("treatment")),
                "diet": safe_strip(row.get("diet")),
            })

    except Exception as exc:
        print(f"[疾病查询] 搜索失败: {exc}")

    return jsonify({"items": items, "total": total, "page": page, "page_size": page_size})


@app.route("/getalldata")
@login_required
def getalldata():
    try:
        rel_matcher = RelationshipMatcher(graph)
        rels = rel_matcher.match()
        node_names = []
        nodes = []
        links = []
        links_id = []

        for item in rels:
            if dict(item.end_node)["name"] not in node_names:
                node_names.append(dict(item.end_node)["name"])
                nodes.append({**dict(item.end_node), "id_": item.end_node.identity, "label_": list(item.end_node.labels)[0]})

            if dict(item.start_node)["name"] not in node_names:
                node_names.append(dict(item.start_node)["name"])
                nodes.append({**dict(item.start_node), "id_": item.start_node.identity, "label_": list(item.start_node.labels)[0]})

            rel_key = dict(item.start_node)["name"] + "-" + type(item).__name__ + "-" + dict(item.end_node)["name"]
            if rel_key not in links_id and item.identity not in links_id:
                links_id.append(rel_key)
                links_id.append(item.identity)
                links.append(
                    {
                        "source": {**dict(item.start_node), "id_": item.start_node.identity, "label_": list(item.start_node.labels)[0]},
                        "target": {**dict(item.end_node), "id_": item.end_node.identity, "label_": list(item.end_node.labels)[0]},
                        "name": type(item).__name__,
                        "id_": item.identity,
                    }
                )

        return json.dumps({"nodes": nodes, "links": links, "status": 200, "message": "success"})
    except Exception as exc:
        return jsonify({"message": f"error: {exc}", "status": 400})


@app.route("/search_node", methods=["GET", "POST"])
@login_required
def search_node():
    name = safe_strip(request.args.get("name"))
    json_data = {"nodes": [], "links": [], "html": ""}

    data = graph.run(
        """
        MATCH (m)-[r]-(n)
        WHERE m.name = $name OR n.name = $name
        RETURN r
        """,
        name=name,
    ).data()

    node_id = []
    links_id = []
    nodes = []
    links = []

    for item in data:
        rel = item["r"]
        rel_key = dict(rel.start_node)["name"] + "-" + type(rel).__name__ + "-" + dict(rel.end_node)["name"]
        if rel_key not in links_id and rel.identity not in links_id:
            if dict(rel.start_node)["name"] not in node_id:
                node_id.append(dict(rel.start_node)["name"])
                nodes.append({**dict(rel.start_node), "id_": rel.start_node.identity, "label_": list(rel.start_node.labels)[0]})

            if dict(rel.end_node)["name"] not in node_id:
                node_id.append(dict(rel.end_node)["name"])
                nodes.append({**dict(rel.end_node), "id_": rel.end_node.identity, "label_": list(rel.end_node.labels)[0]})

            links_id.append(rel_key)
            links_id.append(rel.identity)
            links.append(
                {
                    "name": type(rel).__name__,
                    "target": {**dict(rel.end_node), "id_": rel.end_node.identity, "label_": list(rel.end_node.labels)[0]},
                    "source": {**dict(rel.start_node), "id_": rel.start_node.identity, "label_": list(rel.start_node.labels)[0]},
                    "id_": rel.identity,
                }
            )

    json_data["nodes"] = nodes
    json_data["links"] = links
    return jsonify(json_data)


@app.route("/search_suggestions")
@login_required
def search_suggestions():
    keyword = safe_strip(request.args.get("q"))
    if not keyword:
        return jsonify({"items": []})

    suggestions = []
    keyword_lower = keyword.lower()

    for entity in all_entities:
        entity_lower = entity.lower()
        if keyword_lower not in entity_lower:
            continue
        label = entity_label_map.get(entity, "")
        score = 0
        if label == "疾病":
            if entity_lower.startswith(keyword_lower):
                score += 3
            if entity == keyword:
                score += 4
        else:
            score += 2
            if entity_lower.startswith(keyword_lower):
                score += 2
        score += max(0, 20 - len(entity))
        suggestions.append(
            {
                "name": entity,
                "label": label or "实体",
                "score": score,
            }
        )

    suggestions.sort(key=lambda item: (-item["score"], len(item["name"]), item["name"]))
    return jsonify({"items": [{"name": item["name"], "label": item["label"]} for item in suggestions[:8]]})


@app.route("/dialogue_answer", methods=["GET", "POST"])
@login_required
def dialogue_answer():
    question = safe_strip(request.args.get("text"))
    if not question:
        return jsonify({"data": EMPTY_MESSAGE, "summary": EMPTY_MESSAGE, "cards": [], "source": "empty", "source_label": "未命中", "notice": MEDICAL_NOTICE})

    print(f"\n[用户提问]：{question}")
    payload = build_graph_answer(question)

    if payload:
        print(f"[知识图谱回答]：{payload['summary']}")
    else:
        print("[知识图谱回答]：未命中，切换 AI")
        payload = build_ai_payload(question)

    if payload.get("matched_entities"):
        session["last_entity"] = payload["matched_entities"][0]

    if "summary" in payload:
        payload["data"] = payload["summary"].replace("\n", "<br/>")
    else:
        payload["data"] = ""
    payload["notice"] = MEDICAL_NOTICE

    save_question_history(session["username"], question, payload)
    return jsonify(payload)


@app.route("/question_history")
@login_required
def question_history():
    rows = graph.run(
        """
        MATCH (n:QuestionHistory {username: $username})
        RETURN n.question AS question,
               n.answer AS answer,
               n.source AS source,
               n.intent AS intent,
               n.matched_entities AS matched_entities,
               n.created_at AS created_at
        ORDER BY n.created_at DESC
        LIMIT 10
        """,
        username=session["username"],
    ).data()
    return jsonify({"items": rows})


@app.route("/clear_history", methods=["POST"])
@login_required
def clear_history():
    try:
        graph.run(
            """
            MATCH (n:QuestionHistory {username: $username})
            DETACH DELETE n
            """,
            username=session["username"],
        )
        return jsonify({"status": "success", "message": "历史记录已清空"})
    except Exception as exc:
        print(f"[历史记录] 清空失败: {exc}")
        return jsonify({"status": "error", "message": str(exc)})


refresh_graph_metadata()

try:
    admin_node = matcher.match("User", name="admin").first()
    if not admin_node:
        admin = Node(
            "User",
            name="admin",
            password=encrypt_password("admin123"),
            register_time="2024-01-01 00:00:00",
        )
        graph.create(admin)
        print("[系统] 管理员账号已创建: admin / admin123")
    else:
        print("[系统] 管理员账号已存在: admin")
except Exception as exc:
    print(f"[系统] 管理员账号初始化失败: {exc}")


if __name__ == "__main__":
    app.debug = False
    app.run(host="0.0.0.0", port=8000, use_reloader=False, threaded=True)
