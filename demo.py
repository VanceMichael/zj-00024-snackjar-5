from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from models import Base, Snack, Batch, Pickup, Activity, ActivityItem, ActivityParticipant, ActivityPickup
from services import SnackService, BatchService, PickupService, StatisticsService, ActivityService
from seed import seed_data
from datetime import date, timedelta, datetime

DATABASE_URI = 'sqlite:///snack_inventory.db'
engine = create_engine(DATABASE_URI, connect_args={'check_same_thread': False})
Session = sessionmaker(bind=engine)
session = Session()


def run_demo():
    print('=' * 70)
    print('         办公室零食罐库存服务演示 - 完整场景测试')
    print('=' * 70)
    
    result = seed_data()
    if isinstance(result, tuple):
        snacks, activity = result
    else:
        snacks = result
        activity = None
    
    snack_service = SnackService(session)
    batch_service = BatchService(session)
    pickup_service = PickupService(session)
    stat_service = StatisticsService(session)
    activity_service = ActivityService(session)
    
    print('\n' + '=' * 70)
    print('【场景一】临期批次优先扣减')
    print('=' * 70)
    
    quduoduo = snacks[1]
    print(f"\n趣多多当前批次状态:")
    for b in batch_service.get_batches_by_snack(quduoduo.id):
        status = f"{(b.expiry_date - date.today()).days}天后过期" if b.expiry_date >= date.today() else "已过期"
        print(f"  批次{b.id}: 剩余{b.remaining}个, 保质期至{b.expiry_date} ({status})")
    
    print(f"\n小明领取趣多多3个（临期批次应优先扣减）")
    result, error = pickup_service.pick_up(snack_id=quduoduo.id, person='小明', quantity=3)
    if result:
        print(f"✅ 领取成功")
        for p in result:
            print(f"   - 批次{p.batch_id}: 领取{p.quantity}个")
    else:
        print(f"❌ 领取失败: {error}")
    
    print(f"\n趣多多扣减后批次状态:")
    for b in batch_service.get_batches_by_snack(quduoduo.id):
        status = f"{(b.expiry_date - date.today()).days}天后过期" if b.expiry_date >= date.today() else "已过期"
        print(f"  批次{b.id}: 剩余{b.remaining}个, 保质期至{b.expiry_date} ({status})")
    
    print('\n' + '=' * 70)
    print('【场景二】多批次混合领取')
    print('=' * 70)
    
    multi_batch_snack = snack_service.add_snack('多批次测试零食', '测试', daily_limit=100)
    batch_service.stock_in(
        snack_id=multi_batch_snack.id,
        quantity=15,
        source='临期批次',
        expiry_date=date.today() + timedelta(days=3),
        notes='3天后过期'
    )
    batch_service.stock_in(
        snack_id=multi_batch_snack.id,
        quantity=20,
        source='新批次',
        expiry_date=date.today() + timedelta(days=60),
        notes='60天后过期'
    )
    
    print(f"\n多批次测试零食当前批次状态:")
    for b in batch_service.get_batches_by_snack(multi_batch_snack.id):
        status = f"{(b.expiry_date - date.today()).days}天后过期" if b.expiry_date >= date.today() else "已过期"
        print(f"  批次{b.id}: 剩余{b.remaining}个, 保质期至{b.expiry_date} ({status})")
    
    print(f"\n小李领取多批次测试零食5个（临期批次足够，只扣一个批次）")
    result, error = pickup_service.pick_up(snack_id=multi_batch_snack.id, person='小李', quantity=5)
    if result:
        print(f"✅ 领取成功")
        for p in result:
            print(f"   - 批次{p.batch_id}: 领取{p.quantity}个")
    else:
        print(f"❌ 领取失败: {error}")
    
    print(f"\n小张领取多批次测试零食25个（需跨两个批次扣减：10个来自临期批次+15个来自新批次）")
    result, error = pickup_service.pick_up(snack_id=multi_batch_snack.id, person='小张', quantity=25)
    if result:
        print(f"✅ 领取成功")
        for p in result:
            print(f"   - 批次{p.batch_id}: 领取{p.quantity}个")
    else:
        print(f"❌ 领取失败: {error}")
    
    print(f"\n多批次测试零食扣减后批次状态:")
    for b in batch_service.get_batches_by_snack(multi_batch_snack.id):
        status = f"{(b.expiry_date - date.today()).days}天后过期" if b.expiry_date >= date.today() else "已过期"
        print(f"  批次{b.id}: 剩余{b.remaining}个, 保质期至{b.expiry_date} ({status})")
    
    print('\n' + '=' * 70)
    print('【场景三】过期批次不参与可领库存')
    print('=' * 70)
    
    oreo = snacks[0]
    print(f"\n奥利奥饼干当前批次状态:")
    for b in batch_service.get_batches_by_snack(oreo.id):
        status = f"{(b.expiry_date - date.today()).days}天后过期" if b.expiry_date >= date.today() else "已过期"
        print(f"  批次{b.id}: 剩余{b.remaining}个, 保质期至{b.expiry_date} ({status})")
    
    detail = stat_service.get_snack_stock_detail(oreo.id)
    print(f"\n有效库存: {detail['total_valid_stock']}个, 过期库存: {detail['total_expired_stock']}个")
    
    print(f"\n尝试领取奥利奥饼干55个（超过有效库存50个）")
    result, error = pickup_service.pick_up(snack_id=oreo.id, person='小刚', quantity=55)
    if result:
        print(f"✅ 领取成功")
    else:
        print(f"❌ 领取失败: {error}")
    
    print('\n' + '=' * 70)
    print('【场景四】当天额度和库存不足分别提示')
    print('=' * 70)
    
    print(f"\n测试1: 单日额度超限")
    almond = snacks[4]
    print(f"杏仁每日限额: {almond.daily_limit}个")
    result, error = pickup_service.pick_up(snack_id=almond.id, person='小强', quantity=2)
    if result:
        print(f"✅ 小强 成功领取杏仁 2个")
    else:
        print(f"❌ 领取失败: {error}")
    
    result, error = pickup_service.pick_up(snack_id=almond.id, person='小强', quantity=1)
    if result:
        print(f"✅ 小强 成功领取杏仁 1个")
    else:
        print(f"❌ 超额领取被拦截: {error}")
    
    print(f"\n测试2: 库存不足")
    stock_test = snack_service.add_snack('库存测试零食', '测试', daily_limit=10)
    batch_service.stock_in(
        snack_id=stock_test.id,
        quantity=5,
        source='测试',
        expiry_date=date.today() + timedelta(days=30),
        notes='少量库存测试'
    )
    print(f"库存测试零食当前有效库存: {stat_service.get_snack_stock_detail(stock_test.id)['total_valid_stock']}个")
    result, error = pickup_service.pick_up(snack_id=stock_test.id, person='小丽', quantity=10)
    if result:
        print(f"✅ 小丽 成功领取 10个")
    else:
        print(f"❌ 库存不足被拦截: {error}")
    
    print(f"\n测试3: 额度和库存同时不足")
    result, error = pickup_service.pick_up(snack_id=stock_test.id, person='小丽', quantity=20)
    if result:
        print(f"✅ 领取成功")
    else:
        print(f"❌ 多条件拦截: {error}")
    
    print('\n' + '=' * 70)
    print('【场景五】失败领取不留半条记录')
    print('=' * 70)
    
    print(f"\n测试: 创建一个只有过期库存的零食")
    expired_snack = snack_service.add_snack('全过期测试', '测试', daily_limit=10)
    batch_service.stock_in(
        snack_id=expired_snack.id,
        quantity=10,
        source='测试',
        expiry_date=date.today() - timedelta(days=1),
        notes='全部过期'
    )
    
    pickup_count_before = session.query(Pickup).filter(Pickup.person == '测试用户').count()
    print(f"领取前记录数: {pickup_count_before}")
    
    result, error = pickup_service.pick_up(snack_id=expired_snack.id, person='测试用户', quantity=1)
    if result:
        print(f"✅ 领取成功")
    else:
        print(f"❌ 领取失败: {error}")
    
    pickup_count_after = session.query(Pickup).filter(Pickup.person == '测试用户').count()
    print(f"领取后记录数: {pickup_count_after}")
    
    if pickup_count_after == pickup_count_before:
        print("✅ 失败领取未产生记录，符合预期")
    else:
        print("❌ 失败领取产生了记录，不符合预期")
    
    print('\n' + '=' * 70)
    print('【场景六】临期预警和补货统计')
    print('=' * 70)
    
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
    
    print('\n📊 按零食类型统计库存:')
    stock_by_cat = stat_service.get_stock_by_category()
    for item in stock_by_cat:
        print(f"  {item['category']}: {item['total_stock']}个")
    
    print('\n' + '=' * 70)
    print('【场景七】数据对账验证')
    print('=' * 70)
    
    print(f"\n📊 库存对账:")
    all_snacks = snack_service.get_all_snacks()
    for snack in all_snacks:
        batches = batch_service.get_batches_by_snack(snack.id)
        total_in = sum(b.quantity for b in batches)
        total_remaining = sum(b.remaining for b in batches)
        
        pickups = pickup_service.get_pickups(snack_id=snack.id)
        total_picked = sum(p.quantity for p in pickups)
        
        if total_in == total_remaining + total_picked:
            status = '✅'
        else:
            status = '❌'
        
        print(f"  {status} [{snack.category}] {snack.name}: 入库{total_in} = 剩余{total_remaining} + 领取{total_picked}")
    
    print('\n' + '=' * 70)
    print('【场景八】共享活动 - 活动内领取不污染日常额度')
    print('=' * 70)
    
    if activity:
        oreo = snacks[0]
        print(f"\n奥利奥饼干: 日常每日限额{oreo.daily_limit}个")
        
        zhangsan_daily_count = pickup_service.get_today_pickup_count(oreo.id, '张三')
        print(f"张三日常已领取奥利奥: {zhangsan_daily_count}个")
        
        zhangsan_activity_count = activity_service.get_activity_pickup_count(activity.id, oreo.id, '张三')
        print(f"张三活动已领取奥利奥: {zhangsan_activity_count}个")
        
        print(f"\n测试: 张三活动领取后仍可日常领取")
        result, error = pickup_service.pick_up(snack_id=oreo.id, person='张三', quantity=1)
        if result:
            print(f"✅ 日常领取成功（活动领取未占用日常额度）")
        else:
            print(f"❌ 日常领取失败: {error}")
        
        print(f"\n测试: 活动内超额领取被拦截")
        result, error = activity_service.activity_pick_up(activity_id=activity.id, snack_id=oreo.id, person='张三', quantity=2)
        if result:
            print(f"✅ 活动领取成功")
        else:
            print(f"❌ 活动领取失败（超出活动限额）: {error}")
    
    print('\n' + '=' * 70)
    print('【场景九】共享活动 - 活动结束后余量归还库存')
    print('=' * 70)
    
    if activity:
        activity_items_before = activity_service.get_activity_items(activity.id)
        
        print(f"\n活动预留剩余量:")
        total_activity_remaining = 0
        snack_stock_before = {}
        for item in activity_items_before:
            snack = snack_service.get_snack(item.snack_id)
            batches_before = batch_service.get_batches_by_snack(item.snack_id)
            stock_before = sum(b.remaining for b in batches_before if b.expiry_date >= date.today())
            snack_stock_before[item.snack_id] = stock_before
            total_activity_remaining += item.remaining
            print(f"  [{snack.name}]: 活动剩余{item.remaining}个, 当前库存{stock_before}个")
        
        print(f"\n结束活动，归还剩余库存...")
        activity_service.end_activity(activity.id)
        
        print(f"\n活动结束后库存:")
        all_correct = True
        for item in activity_items_before:
            snack = snack_service.get_snack(item.snack_id)
            batches_after = batch_service.get_batches_by_snack(item.snack_id)
            stock_after = sum(b.remaining for b in batches_after if b.expiry_date >= date.today())
            expected = snack_stock_before[item.snack_id] + item.remaining
            if stock_after == expected:
                print(f"  ✅ [{snack.name}]: {snack_stock_before[item.snack_id]} + {item.remaining} = {stock_after}")
            else:
                print(f"  ❌ [{snack.name}]: {snack_stock_before[item.snack_id]} + {item.remaining} != {stock_after}")
                all_correct = False
        
        if all_correct:
            print(f"\n✅ 所有库存归还正确")
        else:
            print(f"\n❌ 库存归还异常")
    
    print('\n' + '=' * 70)
    print('【场景十】共享活动 - 活动统计和复盘')
    print('=' * 70)
    
    if activity:
        print(f"\n📊 活动统计:")
        stats, _ = activity_service.get_activity_statistics(activity.id)
        print(f"  活动名称: {stats['activity_name']}")
        print(f"  状态: {stats['status']}")
        print(f"  总预测量: {stats['total_allocated']}")
        print(f"  总消耗量: {stats['total_consumed']}")
        print(f"  总剩余量: {stats['total_remaining']}")
        print(f"  参与者人数: {stats['participant_count']}")
        print(f"  领取次数: {stats['pickup_count']}")
        print(f"  参与率: {stats['participation_rate']}%")
        
        print(f"\n📊 零食消耗统计:")
        for s in stats['snack_stats']:
            print(f"  [{s['snack_name']}] 预留{s['allocated']}个, 消耗{s['consumed']}个, 消耗率{s['consumption_rate']}%")
        
        print(f"\n📊 个人领取统计:")
        for p in stats['person_stats']:
            print(f"  {p['person']}: 领取{p['total_picked']}个")
        
        print(f"\n📊 活动复盘报告:")
        review, _ = activity_service.get_activity_review(activity.id)
        print(f"  活动时间: {review['start_time']} ~ {review['end_time']}")
        print(f"  实际参与人数: {review['actual_participant_count']}/{review['participant_count']}")
        print(f"  返还库存: {review['returned_to_stock']}个")
        
        print(f"\n📊 零食详细复盘:")
        for s in review['snack_details']:
            print(f"  [{s['snack_name']}] 预留{s['allocated']}个, 消耗{s['consumed']}个, 剩余{s['remaining_after_activity']}个返还")
    
    print('\n' + '=' * 70)
    print('【场景十一】共享活动 - 过期/低库存零食不能加入活动')
    print('=' * 70)
    
    print(f"\n测试1: 过期零食不能加入活动")
    expired_snack = snack_service.add_snack('过期测试零食', '测试', daily_limit=10)
    batch_service.stock_in(
        snack_id=expired_snack.id,
        quantity=20,
        source='测试',
        expiry_date=date.today() - timedelta(days=1),
        notes='已过期'
    )
    
    test_activity = activity_service.create_activity(
        name='测试活动',
        start_time=datetime.now(),
        end_time=datetime.now() + timedelta(hours=1)
    )
    
    result, error = activity_service.add_activity_item(
        activity_id=test_activity.id,
        snack_id=expired_snack.id,
        quantity=5
    )
    if result:
        print(f"❌ 过期零食被加入活动（不符合预期）")
    else:
        print(f"✅ 过期零食被拦截: {error}")
    
    print(f"\n测试2: 低库存零食不能加入活动")
    low_stock_snack = snack_service.add_snack('低库存测试零食', '测试', daily_limit=10)
    batch_service.stock_in(
        snack_id=low_stock_snack.id,
        quantity=3,
        source='测试',
        expiry_date=date.today() + timedelta(days=30),
        notes='低库存'
    )
    
    result, error = activity_service.add_activity_item(
        activity_id=test_activity.id,
        snack_id=low_stock_snack.id,
        quantity=2,
        min_stock_threshold=5
    )
    if result:
        print(f"❌ 低库存零食被加入活动（不符合预期）")
    else:
        print(f"✅ 低库存零食被拦截: {error}")
    
    print('\n' + '=' * 70)
    print('【场景十二】补货提醒含活动预留影响')
    print('=' * 70)
    
    print(f"\n📊 活动占用库存统计:")
    affected_stock = stat_service.get_activity_affected_stock()
    if affected_stock:
        for item in affected_stock:
            print(f"  [{item['category']}] {item['snack_name']}: 预留{item['allocated']}个, 已消耗{item['consumed']}个, 剩余预留{item['reserved']}个")
    else:
        print(f"  暂无活动占用库存")
    
    print(f"\n📊 补货需求(已自动扣除活动预留):")
    replenish = stat_service.get_replenishment_needs(threshold=10)
    if replenish:
        for item in replenish:
            print(f"  [{item['category']}] {item['snack_name']}: 当前{item['current_stock']}个, 建议补货{item['suggested_replenish']}个")
    else:
        print(f"  暂无补货需求")
    
    print('\n' + '=' * 70)
    print('         演示完成！')
    print('=' * 70)


if __name__ == '__main__':
    run_demo()
