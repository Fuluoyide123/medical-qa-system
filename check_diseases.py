from app import graph

rows = graph.run('MATCH (d:疾病) WHERE d.name CONTAINS "流" OR d.name CONTAINS "感" RETURN d.name ORDER BY d.name LIMIT 10').data()
print('包含"流"或"感"的疾病:')
for r in rows:
    print(f'  - {r["d.name"]}')

rows2 = graph.run('MATCH (d:疾病) WHERE d.name CONTAINS "冒" RETURN d.name ORDER BY d.name LIMIT 10').data()
print('\n包含"冒"的疾病:')
for r in rows2:
    print(f'  - {r["d.name"]}')

print('\n肺炎是否存在:')
cnt = graph.run('MATCH (d:疾病 {name: "肺炎"}) RETURN count(d) AS cnt').evaluate()
print(f'  肺炎: {cnt}')