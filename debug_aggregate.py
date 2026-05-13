from app import graph, CHECK_TERMS

query = '哪些病需要做CT？'

for term in CHECK_TERMS:
    if term in query:
        target = term
        print(f'找到检查术语: {target}')
        break

rel_map = {
    '临床表现': '症状',
    '推荐检查': '检查项目',
    '治疗方案': '治疗方案',
    '饮食建议': '饮食指导',
    '确诊依据': '诊断依据',
}

target_label = ''
rel_name = rel_map.get(target_label)
print(f'target_label: {target_label}')
print(f'rel_name from map: {rel_name}')

if not rel_name:
    for rn in rel_map.keys():
        cypher_check = f'MATCH (d:疾病)-[:{rn}]->(t) WHERE t.name CONTAINS "{target}" RETURN count(d) AS cnt'
        cnt = int(graph.run(cypher_check).evaluate() or 0)
        print(f'{rn}: {cnt} diseases')
        if cnt > 0:
            rel_name = rn
            break

print(f'最终 rel_name: {rel_name}')

if rel_name:
    cypher = f'MATCH (d:疾病)-[:{rel_name}]->(t) WHERE t.name CONTAINS "{target}" RETURN d.name LIMIT 5'
    rows = graph.run(cypher).data()
    print(f'\n匹配的疾病:')
    for r in rows:
        print(f'  - {r["d.name"]}')