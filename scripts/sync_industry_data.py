#!/usr/bin/env python3
"""批量同步A股行业分类数据到 MongoDB - 使用 AKShare 东方财富行业板块接口"""

import sys
import time
import os

sys.path.insert(0, '/app')

import akshare as ak
from pymongo import MongoClient, UpdateOne
from app.core.config import settings

def main():
    client = MongoClient(settings.MONGO_URI)
    db = client[settings.MONGO_DB]
    collection = db.stock_basic_info

    # 1. 获取所有行业板块
    print("📊 获取行业板块列表...")
    boards_df = ak.stock_board_industry_name_em()
    board_names = boards_df['板块名称'].tolist()
    print(f"✅ 获取到 {len(board_names)} 个行业板块")

    # 2. 遍历行业板块，建立编码→行业映射
    code_to_industry = {}
    total = len(board_names)
    start_time = time.time()

    for i, board_name in enumerate(board_names, 1):
        elapsed = time.time() - start_time
        eta = (elapsed / i) * (total - i) if i > 0 else 0
        print(f"[{i}/{total}] 处理: {board_name} (已用时 {elapsed:.0f}s, 预计剩余 {eta:.0f}s)")

        try:
            cons_df = ak.stock_board_industry_cons_em(symbol=board_name)
            for _, row in cons_df.iterrows():
                code = str(row['代码'])
                if code not in code_to_industry:
                    code_to_industry[code] = board_name
            print(f"  -> 新增 {len(cons_df)} 只股票")
        except Exception as e:
            print(f"  ⚠️ 失败: {e}")
            continue

        # Small delay between calls
        if i < total:
            time.sleep(0.3)

    # 3. 批量更新 MongoDB
    print(f"\n📝 更新 MongoDB: {len(code_to_industry)} 只股票有行业分类")
    ops = []
    for code, industry in code_to_industry.items():
        ops.append(UpdateOne(
            {"code": code},
            {"$set": {"industry": industry}}
        ))

    if ops:
        batch_size = 500
        for j in range(0, len(ops), batch_size):
            batch = ops[j:j+batch_size]
            result = collection.bulk_write(batch, ordered=False)
            print(f"  批次 {j//batch_size + 1}: 匹配 {result.matched_count}, 修改 {result.modified_count}")

    # 4. 验证
    with_industry = collection.count_documents({"industry": {"$ne": ""}})
    total_stocks = collection.count_documents({})
    print(f"\n✅ 完成: {with_industry}/{total_stocks} 只股票有行业分类 ({with_industry*100/total_stocks:.1f}%)")

    # Also update stock_screening_view
    print("📊 同步更新 stock_screening_view...")
    for code, industry in code_to_industry.items():
        db.stock_screening_view.update_many(
            {"code": code},
            {"$set": {"industry": industry}}
        )
    print("✅ stock_screening_view 更新完成")

    client.close()

if __name__ == "__main__":
    main()
