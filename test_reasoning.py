import sys
sys.path.insert(0, 'd:/桌面/毕设/医疗知识问答系统第四版')

from app import app
from app import build_graph_answer

test_cases = [
    ("我发热咳嗽，可能是什么病？", "反向推理"),
    ("流感和肺炎有什么区别？", "对比推理"),
    ("哪些病需要做CT？", "聚合推理"),
    ("感冒可能引发什么病？", "路径推理"),
    ("肺炎有什么症状？", "普通查询"),
]

print("="*60)
print("推理引擎测试")
print("="*60)

for question, expected in test_cases:
    print(f"\n测试问题: {question}")
    print(f"预期类型: {expected}")
    
    with app.app_context():
        result = build_graph_answer(question)
    
    if result:
        source = result.get("source", "")
        intent = result.get("intent", "")
        summary = result.get("summary", "")[:80] + "..." if len(result.get("summary", "")) > 80 else result.get("summary", "")
        
        print(f"✓ 推理成功")
        print(f"  来源: {source}")
        print(f"  意图: {intent}")
        print(f"  摘要: {summary}")
        
        cards = result.get("cards", [])
        if cards:
            print(f"  卡片数: {len(cards)}")
            for card in cards[:2]:
                print(f"    - {card.get('title', '')}: {card.get('preview', card.get('items', [])[:3])}")
    else:
        print(f"✗ 未命中（将走 AI 兜底）")

print("\n" + "="*60)
print("测试完成")
print("="*60)