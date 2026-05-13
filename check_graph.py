from py2neo import Graph
g = Graph('http://localhost:7474', auth=('neo4j', '12345678'), name='neo4j')

print('=== 总量 ===')
n = int(g.run('MATCH(n) RETURN count(n)').evaluate())
r = int(g.run('MATCH()-[r]->() RETURN count(r)').evaluate())
print(f'nodes={n}, rels={r}')

print()
print('=== 各类节点数 ===')
for label in ['疾病','临床表现','推荐检查','确诊依据','治疗方案','饮食建议']:
    cnt = int(g.run("MATCH(n:" + label + ") RETURN count(n)").evaluate())
    print(f'{label}: {cnt}')

print()
print('=== 各类关系数 ===')
for rel in ['症状','检查项目','诊断依据','治疗方案','饮食指导','相似疾病']:
    cypher = "MATCH()-[r:" + rel + "]->() RETURN count(r)"
    cnt = int(g.run(cypher).evaluate())
    print(f'{rel}: {cnt}')

print()
print('=== 热门共享节点 Top10 ===')
rows = g.run("""
MATCH (n) WHERE labels(n)[0] IN ['临床表现','推荐检查','治疗方案','饮食建议']
OPTIONAL MATCH (d:疾病)-[r]->(n)
WITH n, count(d) AS cnt
ORDER BY cnt DESC LIMIT 10
RETURN labels(n)[0] AS label, n.name AS name, cnt
""").data()
for r in rows:
    print(f"  ({r['label']:8s}) {r['name']:12s} <-- {r['cnt']:3d} diseases")

print()
print('=== 相似疾病 Top5 ===')
rows = g.run("""
MATCH (d1:疾病)-[r:相似疾病]->(d2:疾病)
RETURN d1.name, d2.name, r.shared_count
ORDER BY r.shared_count DESC LIMIT 5
""").data()
for r in rows:
    print(f"  {r['d1.name']} <-> {r['d2.name']} ({r['r.shared_count']} common symptoms)")
