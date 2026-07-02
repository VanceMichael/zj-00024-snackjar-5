from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from models import Base, Snack, Batch, Pickup
from services import SnackService, BatchService, PickupService, StatisticsService
from seed import seed_data

DATABASE_URI = 'sqlite:///snack_inventory.db'
engine = create_engine(DATABASE_URI, connect_args={'check_same_thread': False})
Session = sessionmaker(bind=engine)
session = Session()


def run_demo():
    print('=' * 60)
    print('         办公室零食罐库存服务演示')
    print('=' * 60)
    
    snacks = seed_data()
    
    snack_service = SnackService(session)
    batch_service = BatchService(session)
    pickup_service = PickupService(session)
    stat_service = StatisticsService(session)
    
    print('\n' + '=' * 60)
    print('【场景一】正常领取流程')
    print('=' * 60)
    
    oreo = snacks[0]
    print(f"\n奥利奥饼干当前库存: {stat_service.get_snack_stock_detail(oreo.id)['total_valid_stock']}")
    
    result, error = pickup_service.pick_up(snack_id=oreo.id, person='小明', quantity=1)
    if result:
        print(f"✅ 小明 成功领取奥利奥饼干 1个")
    else:
        print(f"❌ 领取失败: {error}")
    
    result, error = pickup_service.pick_up(snack_id=oreo.id, person='小明', quantity=2)
    if result:
        print(f"✅ 小明 成功领取奥利奥饼干 2个 (今日累计3个，达到限额)")
    else:
        print(f"❌ 领取失败: {error}")
    
    print(f"\n奥利奥饼干剩余库存: {stat_service.get_snack_stock_detail(oreo.id)['total_valid_stock']}")
    
    print('\n' + '=' * 60)
    print('【场景二】超额领取拦截')
    print('=' * 60)
    
    almond = snacks[4]
    print(f"\n杏仁每日限额: {almond.daily_limit}个")
    
    result, error = pickup_service.pick_up(snack_id=almond.id, person='小红', quantity=2)
    if result:
        print(f"✅ 小红 成功领取杏仁 2个")
    else:
        print(f"❌ 领取失败: {error}")
    
    result, error = pickup_service.pick_up(snack_id=almond.id, person='小红', quantity=1)
    if result:
        print(f"✅ 小红 成功领取杏仁 1个")
    else:
        print(f"❌ 超额领取被拦截: {error}")
    
    print('\n' + '=' * 60)
    print('【场景三】过期库存拦截')
    print('=' * 60)
    
    oreo_batches = batch_service.get_batches_by_snack(oreo.id)
    print(f"\n奥利奥饼干共有 {len(oreo_batches)} 个批次:")
    for b in oreo_batches:
        print(f"  批次{b.id}: 剩余{b.remaining}个, 保质期至{b.expiry_date}")
    
    valid_batches = batch_service.get_valid_batches(oreo.id)
    print(f"\n可用批次(未过期): {len(valid_batches)} 个")
    expired_batches = batch_service.get_expired_batches()
    print(f"过期批次: {len(expired_batches)} 个")
    
    walnuts = snacks[5]
    print(f"\n核桃库存: {stat_service.get_snack_stock_detail(walnuts.id)['total_valid_stock']}")
    
    from datetime import date, timedelta
    batch_service.stock_in(
        snack_id=walnuts.id,
        quantity=5,
        source='测试批次',
        expiry_date=date.today() - timedelta(days=10),
        notes='已过期，用于测试过期拦截'
    )
    
    result, error = pickup_service.pick_up(snack_id=walnuts.id, person='小刚', quantity=1)
    if result:
        print(f"✅ 小刚 成功领取核桃 1个")
    else:
        print(f"❌ 领取失败: {error}")
    
    new_snack = snack_service.add_snack('过期零食测试', '测试', daily_limit=10)
    batch_service.stock_in(
        snack_id=new_snack.id,
        quantity=10,
        source='测试',
        expiry_date=date.today() - timedelta(days=1),
        notes='全部过期'
    )
    
    result, error = pickup_service.pick_up(snack_id=new_snack.id, person='小刚', quantity=1)
    if result:
        print(f"✅ 小刚 成功领取过期零食")
    else:
        print(f"❌ 过期库存被拦截: {error}")
    
    print('\n' + '=' * 60)
    print('【场景四】统计报表')
    print('=' * 60)
    
    print('\n📊 按零食类型统计库存:')
    stock_by_cat = stat_service.get_stock_by_category()
    for item in stock_by_cat:
        print(f"  {item['category']}: {item['total_stock']}个")
    
    print('\n📊 按领取人统计(最近30天):')
    pickup_by_person = stat_service.get_pickup_by_person(days=30)
    for item in pickup_by_person:
        print(f"  {item['person']}: {item['total_picked']}个")
    
    print('\n📊 临期批次预警(7天内):')
    expiring = stat_service.get_expiring_batches(days=7)
    if expiring:
        for item in expiring:
            print(f"  [{item['category']}] {item['snack_name']}: 剩余{item['remaining']}个, {item['days_until_expiry']}天后过期")
    else:
        print("  暂无临期批次")
    
    print('\n📊 补货需求(库存不足10个):')
    replenish = stat_service.get_replenishment_needs(threshold=10)
    if replenish:
        for item in replenish:
            print(f"  [{item['category']}] {item['snack_name']}: 当前{item['current_stock']}个, 建议补货{item['suggested_replenish']}个")
    else:
        print("  暂无补货需求")
    
    print('\n' + '=' * 60)
    print('【场景五】单个零食库存详情')
    print('=' * 60)
    
    detail = stat_service.get_snack_stock_detail(oreo.id)
    print(f"\n{detail['snack_name']} 库存详情:")
    print(f"  有效库存: {detail['total_valid_stock']}个")
    print(f"  过期库存: {detail['total_expired_stock']}个")
    print(f"  批次列表:")
    for b in detail['batches']:
        status = '❌已过期' if b['is_expired'] else f"⏳{b['days_until_expiry']}天后过期"
        print(f"    批次{b['batch_id']}: 剩余{b['remaining']}个, {b['expiry_date']}, {status}, 来源:{b['source']}")
    
    print('\n' + '=' * 60)
    print('         演示完成！')
    print('=' * 60)


if __name__ == '__main__':
    run_demo()