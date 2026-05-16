"""
批量股票分析脚本
================
用法:
  python batch.py NVDA AMD AVGO                     # 命令行传入多个
  python batch.py NVDA AMD AVGO ASML.AS 0700.HK     # 任意数量、任意市场
"""

import asyncio
import sys
from datetime import datetime
from analyze import analyze_stock


async def batch_analyze(tickers: list):
    total = len(tickers)
    start_time = datetime.now()
    
    print("\n" + "█" * 70)
    print(f"🚀 批量分析启动 — 共 {total} 只股票")
    print(f"📋 队列: {' → '.join(tickers)}")
    print(f"⏰ 开始时间: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("█" * 70 + "\n")
    
    success = []
    failed = []
    
    for idx, ticker in enumerate(tickers, 1):
        print("\n" + "▓" * 70)
        print(f"📊 [{idx}/{total}] 当前分析: {ticker}")
        print(f"⏳ 进度: {'■' * idx}{'□' * (total - idx)} ({idx}/{total})")
        print("▓" * 70 + "\n")
        
        try:
            await analyze_stock(ticker)
            success.append(ticker)
            print(f"\n✅ [{idx}/{total}] {ticker} 分析完成")
        except Exception as e:
            failed.append((ticker, str(e)))
            print(f"\n❌ [{idx}/{total}] {ticker} 失败: {e}")
            print("   继续下一只...")
        
        # 让 agent 喘息一下，避免触发速率限制
        if idx < total:
            print(f"\n⏸️  暂停 3 秒后继续...\n")
            await asyncio.sleep(3)
    
    # 最终汇总
    elapsed = datetime.now() - start_time
    print("\n" + "█" * 70)
    print("🏁 批量分析全部完成")
    print("█" * 70)
    print(f"⏱️  总耗时: {elapsed}")
    print(f"✅ 成功: {len(success)}/{total} — {', '.join(success) if success else '无'}")
    if failed:
        print(f"❌ 失败: {len(failed)}/{total}")
        for ticker, err in failed:
            print(f"   - {ticker}: {err[:80]}")
    print(f"📂 报告目录: reports/")
    print("█" * 70 + "\n")


def main():
    if len(sys.argv) < 2:
        print("❌ 用法: python batch.py <TICKER1> <TICKER2> ...")
        print("   示例: python batch.py NVDA AMD AVGO ASML.AS")
        sys.exit(1)
    
    tickers = [t.upper() for t in sys.argv[1:]]
    asyncio.run(batch_analyze(tickers))


if __name__ == "__main__":
    main()