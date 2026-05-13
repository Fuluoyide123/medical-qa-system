import csv
import re
import sys
import time
from collections import defaultdict, Counter

from py2neo import Graph

log = open('图谱重建日志.txt', 'w', encoding='utf-8')


def p(msg):
    print(msg)
    log.write(str(msg) + '\n')
    sys.stdout.flush()
    log.flush()


p("=" * 50)
p("医疗知识图谱 v5.0 - 纯Cypher稳定版")
p("=" * 50)

graph = Graph("http://localhost:7474", auth=("neo4j", "12345678"), name="neo4j")

p("\n[1] 清空旧数据...")
graph.run("MATCH (n) DETACH DELETE n")
p("  done")

MEDICAL_DICT = {
    "临床表现": [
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
    ],
    "推荐检查": [
        "血常规", "尿常规", "粪常规", "生化全项", "肝功能", "肾功能", "电解质",
        "血糖", "血脂", "凝血功能", "血沉", "C反应蛋白", "降钙素原",
        "甲状腺功能", "肿瘤标志物", "自身抗体", "免疫球蛋白", "补体",
        "心电图", "动态心电图", "心脏彩超", "胸部X线", "胸部CT", "增强CT",
        "头部CT", "头部MRI", "颈椎X线", "腰椎MRI", "腹部B超", "腹部CT",
        "胃肠镜", "支气管镜", "膀胱镜", "宫腔镜", "腹腔镜",
        "病理检查", "活检", "穿刺活检", "细胞学检查",
        "细菌培养", "药敏试验", "病毒检测", "PCR检测", "基因检测", "染色体检查",
        "骨密度测定", "肺功能检查", "眼底检查", "脑电图", "肌电图",
        "超声心动图", "血管造影", "DSA", "PET-CT", "骨扫描",
    ],
    "确诊依据": [
        "临床表现", "症状体征", "病史询问", "体格检查",
        "实验室检查", "影像学检查", "病理诊断", "病原学检测",
        "特异性抗体", "抗原检测", "核酸检测", "细菌培养阳性", "病毒分离",
        "内镜检查", "超声检查", "CT表现", "MRI表现", "X线表现",
        "组织病理学", "细胞学检查", "骨髓穿刺", "腰椎穿刺",
        "基因突变检测", "染色体核型分析", "酶活性测定", "激素水平测定",
        "排除性诊断", "鉴别诊断", "诊断标准", "临床诊断", "确诊标准",
        "流行病学史", "接触史", "疫区旅居史",
        "特异性体征", "特征性皮损", "典型影像", "特异性抗体阳性",
        "金标准", "确诊依据", "主要依据", "辅助依据",
    ],
    "治疗方案": [
        "药物治疗", "手术治疗", "放射治疗", "化学治疗", "介入治疗",
        "保守治疗", "对症治疗", "支持治疗", "替代治疗",
        "物理降温", "补液", "输氧", "营养支持", "康复训练",
        "抗感染治疗", "抗病毒治疗", "抗菌治疗", "抗结核治疗", "抗真菌治疗",
        "激素治疗", "免疫抑制治疗", "靶向治疗", "生物制剂治疗",
        "降压治疗", "降糖治疗", "降脂治疗", "抗凝治疗", "溶栓治疗",
        "透析治疗", "器官移植", "造血干细胞移植",
        "中医中药治疗", "针灸治疗", "推拿按摩", "理疗",
        "局部用药", "外用药物", "雾化吸入", "静脉注射", "口服给药",
    ],
    "饮食建议": [
        "清淡饮食", "低盐饮食", "低脂饮食", "低糖饮食", "低蛋白饮食", "高蛋白饮食",
        "高纤维饮食", "易消化饮食", "软食", "半流质饮食", "流质饮食",
        "禁食", "忌口", "避免刺激性食物", "戒烟限酒",
        "补充蛋白质", "补充维生素", "补充铁剂", "补充钙质", "控制总热量",
        "少量多餐", "定时定量进餐", "细嚼慢咽",
        "多吃蔬菜水果", "多吃粗粮", "适量饮水",
        "避免辛辣油腻", "避免生冷食物", "避免过敏原",
    ],
}

COL_CONFIG = [
    ("症状", "临床表现", MEDICAL_DICT["临床表现"]),
    ("检查项目", "推荐检查", MEDICAL_DICT["推荐检查"]),
    ("诊断依据", "确诊依据", MEDICAL_DICT["确诊依据"]),
    ("治疗方案", "治疗方案", MEDICAL_DICT["治疗方案"]),
    ("饮食指导", "饮食建议", MEDICAL_DICT["饮食建议"]),
]


def clean(text):
    if not text:
        return ""
    text = re.sub(r'\s+', '', text)
    text = re.sub(r'[★◆●■▲▼◇○●◎☆♡♥①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳]', '', text)
    return text.strip()


def match_terms(text, term_list):
    return [t for t in term_list if t in text]


stats = Counter()
disease_symptom_map = defaultdict(set)

p("\n[2] 读取 CSV...")
with open('yiyao.csv', 'r', encoding='gbk') as f:
    reader = csv.reader(f)
    data = list(reader)
total = len(data) - 1
p(f"  {total} 条疾病记录")

total_dict_terms = sum(len(v) for v in MEDICAL_DICT.values())
p(f"  词典总规模: {total_dict_terms} 项")
for k, v in MEDICAL_DICT.items():
    p(f"    {k}: {len(v)}项")

p("\n[3] 构建图谱（纯Cypher + 词典匹配）...")
t0 = time.time()

tx = graph.begin()
batch_count = 0
BATCH_SIZE = 100

for i in range(1, len(data)):
    row = data[i]
    name = row[0].strip()
    if not name:
        continue

    try:
        tx.run("""
            MERGE (d:疾病 {name: $name})
            SET d.raw_症状 = $s0, d.raw_检查 = $s1,
                d.raw_诊断 = $s2, d.raw_治疗 = $s3, d.raw_饮食 = $s4
        """, name=name,
            s0=(row[1].strip() if len(row) > 1 else "")[:500],
            s1=(row[2].strip() if len(row) > 2 else "")[:500],
            s2=(row[3].strip() if len(row) > 3 else "")[:500],
            s3=(row[4].strip() if len(row) > 4 else "")[:500],
            s4=(row[5].strip() if len(row) > 5 else "")[:500])
        stats["疾病"] += 1

        for col_idx, (rel_name, target_label, dict_terms) in enumerate(COL_CONFIG):
            raw_text = row[col_idx + 1].strip() if (col_idx + 1) < len(row) else ""
            text = clean(raw_text)
            matched = match_terms(text, dict_terms)

            for term in matched:
                tx.run("""
                    MERGE (t:""" + target_label + """ {name: $term})
                    WITH $name AS dn, $term AS tn, $rel AS rl
                    MATCH (d:疾病 {name: dn})
                    MATCH (t:""" + target_label + """ {name: tn})
                    MERGE (d)-[r:""" + rel_name + """]->(t)
                """, name=name, term=term, rel=rel_name)
                stats[target_label] += 1
                stats[f"rel_{rel_name}"] += 1

                if col_idx == 0:
                    disease_symptom_map[name].add(term)

        batch_count += 1
        if batch_count >= BATCH_SIZE:
            graph.commit(tx)
            tx = graph.begin()
            batch_count = 0

    except Exception as e:
        p(f"  skip {name}: {e}")
        try:
            tx = graph.begin()
            batch_count = 0
        except:
            pass

    if i % 500 == 0:
        el = time.time() - t0
        nodes = sum(v for k, v in stats.items() if not k.startswith('rel'))
        p(f"  {i}/{total} ({i*100//total}%) | {el:.0f}s | {nodes} nodes")

if batch_count > 0:
    try:
        graph.commit(tx)
    except:
        pass

el = time.time() - t0
p(f"\n  done! {total} diseases processed, {el:.0f}s")

p("\n[4] 构建相似疾病关系...")
sym2dis = defaultdict(list)
for d, syms in disease_symptom_map.items():
    for s in syms:
        sym2dis[s].append(d)

pair_count = Counter()
pair_shared = defaultdict(set)
for sym, diseases in sym2dis.items():
    for i in range(len(diseases)):
        for j in range(i + 1, len(diseases)):
            pair = (min(diseases[i], diseases[j]), max(diseases[i], diseases[j]))
            pair_count[pair] += 1
            pair_shared[pair].add(sym)

sim_pairs = sorted([(d1, d2, c, pair_shared[(d1,d2)]) for (d1,d2),c in pair_count.items()],
                   key=lambda x: -x[2])

tx = graph.begin()
created_sim = 0
for d1, d2, cnt, shared in sim_pairs[:1500]:
    try:
        shared_str = "、".join(list(shared)[:8])
        tx.run("""
            MATCH (d1:疾病 {name: $d1})
            MATCH (d2:疾病 {name: $d2})
            MERGE (d1)-[r:相似疾病]->(d2)
            SET r.shared_count = $cnt, r.shared_symptoms = $syms
        """, d1=d1, d2=d2, cnt=cnt, syms=shared_str)
        created_sim += 1
        stats["rel_相似"] += 1
        if created_sim % 200 == 0:
            graph.commit(tx)
            tx = graph.begin()
    except Exception as e:
        pass

try:
    graph.commit(tx)
except:
    pass

p(f"  {created_sim} similar relations created")

if sim_pairs:
    p(f"\n  Top 15 similar pairs:")
    for d1, d2, cnt, shared in sim_pairs[:15]:
        p(f"    [{cnt:2d}] {d1} <-> {d2}")
        p(f"         {' '.join(list(shared)[:6])}")

p(f"\n{'='*50}")
p("[STATS]")
total_nodes = sum(v for k, v in stats.items() if not k.startswith('rel'))
total_rels = sum(v for k, v in stats.items() if k.startswith('rel'))
p(f"  nodes: {total_nodes}")
p(f"  relations: {total_rels}")

try:
    db_n = int(graph.run("MATCH (n) RETURN count(n)").evaluate())
    db_r = int(graph.run("MATCH ()-[r]->() RETURN count(r)").evaluate())
    p(f"  neo4j actual: {db_n} nodes, {db_r} rels")
except:
    pass

p(f"\n  --- 节点分布 ---")
for label in ["疾病", "临床表现", "推荐检查", "确诊依据", "治疗方案", "饮食建议"]:
    cnt = stats.get(label, 0)
    p(f"  {label:8s}: {cnt:5d}")

p(f"\n  --- 关系分布 ---")
for key in sorted(stats.keys()):
    if key.startswith('rel_'):
        p(f"  {key[4:]:8s}: {stats[key]:5d}")

covered = sum(1 for v in disease_symptom_map.values() if len(v) > 0)
avg_sym = sum(len(v) for v in disease_symptom_map.values()) / max(len(disease_symptom_map), 1)
p(f"\n  diseases with symptoms: {covered}/{len(disease_symptom_map)} ({covered*100//max(len(disease_symptom_map),1)}%)")
p(f"  avg symptoms/disease: {avg_sym:.1f}")

p(f"\n{'='*50}")
p("DONE")
log.close()
