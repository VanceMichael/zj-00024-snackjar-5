from datetime import date, timedelta, datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from models import Base, Snack, Batch, Pickup, Activity, ActivityItem, ActivityParticipant, ActivityPickup
from services import SnackService, BatchService, PickupService, ActivityService

DATABASE_URI = 'sqlite:///snack_inventory.db'
engine = create_engine(DATABASE_URI, connect_args={'check_same_thread': False})
Session = sessionmaker(bind=engine)
session = Session()


def seed_data():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    
    snack_service = SnackService(session)
    batch_service = BatchService(session)
    pickup_service = PickupService(session)
    
    today = date.today()
    
    snacks = []
    
    snacks.append(snack_service.add_snack('奥利奥饼干', '饼干', daily_limit=3))
    snacks.append(snack_service.add_snack('趣多多', '饼干', daily_limit=3))
    snacks.append(snack_service.add_snack('乐事薯片', '饼干', daily_limit=3))
    
    snacks.append(snack_service.add_snack('开心果', '坚果', daily_limit=2))
    snacks.append(snack_service.add_snack('杏仁', '坚果', daily_limit=2))
    snacks.append(snack_service.add_snack('核桃', '坚果', daily_limit=1))
    
    snacks.append(snack_service.add_snack('巧克力', '糖果', daily_limit=2))
    snacks.append(snack_service.add_snack('棒棒糖', '糖果', daily_limit=3))
    snacks.append(snack_service.add_snack('软糖', '糖果', daily_limit=4))
    
    print('=== 创建零食品类 ===')
    for s in snacks:
        print(f"  [{s.category}] {s.name} (每日限额: {s.daily_limit})")
    
    print('\n=== 入库批次 ===')
    
    batch_service.stock_in(
        snack_id=snacks[0].id,
        quantity=50,
        source='京东自营',
        expiry_date=today + timedelta(days=30),
        notes='618活动采购'
    )
    batch_service.stock_in(
        snack_id=snacks[0].id,
        quantity=30,
        source='天猫超市',
        expiry_date=today - timedelta(days=5),
        notes='临期处理，已过期'
    )
    
    batch_service.stock_in(
        snack_id=snacks[1].id,
        quantity=40,
        source='公司福利',
        expiry_date=today + timedelta(days=7),
        notes='临期提醒，7天后过期'
    )
    batch_service.stock_in(
        snack_id=snacks[1].id,
        quantity=20,
        source='京东自营',
        expiry_date=today + timedelta(days=60),
        notes='常规补货'
    )
    
    batch_service.stock_in(
        snack_id=snacks[2].id,
        quantity=60,
        source='沃尔玛',
        expiry_date=today + timedelta(days=90),
        notes='大批量采购'
    )
    
    batch_service.stock_in(
        snack_id=snacks[3].id,
        quantity=25,
        source='山姆会员店',
        expiry_date=today + timedelta(days=5),
        notes='临期提醒，5天后过期'
    )
    batch_service.stock_in(
        snack_id=snacks[3].id,
        quantity=15,
        source='京东自营',
        expiry_date=today + timedelta(days=45),
        notes=''
    )
    
    batch_service.stock_in(
        snack_id=snacks[4].id,
        quantity=35,
        source='天猫超市',
        expiry_date=today + timedelta(days=120),
        notes=''
    )
    
    batch_service.stock_in(
        snack_id=snacks[5].id,
        quantity=10,
        source='特产店',
        expiry_date=today + timedelta(days=180),
        notes='散装称重'
    )
    
    batch_service.stock_in(
        snack_id=snacks[6].id,
        quantity=30,
        source='京东自营',
        expiry_date=today + timedelta(days=2),
        notes='临期提醒，2天后过期'
    )
    
    batch_service.stock_in(
        snack_id=snacks[7].id,
        quantity=80,
        source='拼多多',
        expiry_date=today + timedelta(days=365),
        notes='儿童节备货'
    )
    
    batch_service.stock_in(
        snack_id=snacks[8].id,
        quantity=100,
        source='淘宝',
        expiry_date=today + timedelta(days=15),
        notes='新批次'
    )
    
    batches = session.query(Batch).all()
    for b in batches:
        status = '已过期' if b.expiry_date < today else f'剩余{(b.expiry_date - today).days}天'
        print(f"  [{b.snack.name}] 数量:{b.quantity} 来源:{b.source} 保质期:{status}")
    
    print('\n=== 领取记录样例 ===')
    
    pickup_service.pick_up(snack_id=snacks[0].id, person='张三', quantity=2)
    pickup_service.pick_up(snack_id=snacks[0].id, person='李四', quantity=1)
    pickup_service.pick_up(snack_id=snacks[1].id, person='张三', quantity=1)
    pickup_service.pick_up(snack_id=snacks[3].id, person='王五', quantity=1)
    pickup_service.pick_up(snack_id=snacks[6].id, person='赵六', quantity=2)
    pickup_service.pick_up(snack_id=snacks[7].id, person='张三', quantity=3)
    pickup_service.pick_up(snack_id=snacks[8].id, person='李四', quantity=2)
    pickup_service.pick_up(snack_id=snacks[2].id, person='王五', quantity=1)
    
    pickups = session.query(Pickup).all()
    for p in pickups:
        print(f"  [{p.batch.snack.name}] {p.person} 领取 {p.quantity}个")
    
    print('\n=== 创建共享活动 ===')
    
    activity_service = ActivityService(session)
    
    tea_time_start = datetime.now() - timedelta(hours=1)
    tea_time_end = datetime.now() + timedelta(hours=2)
    
    activity = activity_service.create_activity(
        name='周五下午茶活动',
        start_time=tea_time_start,
        end_time=tea_time_end,
        notes='周五下午茶时光，临时提高零食领取额度'
    )
    
    print(f"  创建活动: {activity.name}")
    print(f"  时间: {tea_time_start.strftime('%Y-%m-%d %H:%M')} ~ {tea_time_end.strftime('%Y-%m-%d %H:%M')}")
    
    print('\n=== 添加活动商品 ===')
    
    oreo = snacks[0]
    result, error = activity_service.add_activity_item(
        activity_id=activity.id,
        snack_id=oreo.id,
        quantity=20,
        activity_limit=3,
        min_stock_threshold=5
    )
    if result:
        for item in result:
            print(f"  ✅ [{item.snack.name}] 预留{item.allocated_quantity}个, 每人限领{item.activity_limit}个")
    else:
        print(f"  ❌ 添加失败: {error}")
    
    pistachio = snacks[3]
    result, error = activity_service.add_activity_item(
        activity_id=activity.id,
        snack_id=pistachio.id,
        quantity=10,
        activity_limit=2,
        min_stock_threshold=5
    )
    if result:
        for item in result:
            print(f"  ✅ [{item.snack.name}] 预留{item.allocated_quantity}个, 每人限领{item.activity_limit}个")
    else:
        print(f"  ❌ 添加失败: {error}")
    
    chocolate = snacks[6]
    result, error = activity_service.add_activity_item(
        activity_id=activity.id,
        snack_id=chocolate.id,
        quantity=10,
        activity_limit=2,
        min_stock_threshold=5
    )
    if result:
        for item in result:
            print(f"  ✅ [{item.snack.name}] 预留{item.allocated_quantity}个, 每人限领{item.activity_limit}个")
    else:
        print(f"  ❌ 添加失败: {error}")
    
    print('\n=== 添加活动参与者 ===')
    
    participants, error = activity_service.add_participants(
        activity_id=activity.id,
        persons=['张三', '李四', '王五', '赵六', '小明', '小红']
    )
    if participants:
        print(f"  添加参与者: {', '.join([p.person for p in participants])}")
    else:
        print(f"  ❌ 添加失败: {error}")
    
    print('\n=== 开始活动 ===')
    
    activity, error = activity_service.start_activity(activity.id)
    if activity:
        print(f"  ✅ 活动已开始, 当前状态: {activity.status}")
    else:
        print(f"  ❌ 开始失败: {error}")
    
    print('\n=== 活动内领取记录 ===')
    
    activity_service.activity_pick_up(activity_id=activity.id, snack_id=oreo.id, person='张三', quantity=2)
    activity_service.activity_pick_up(activity_id=activity.id, snack_id=pistachio.id, person='张三', quantity=1)
    activity_service.activity_pick_up(activity_id=activity.id, snack_id=oreo.id, person='李四', quantity=1)
    activity_service.activity_pick_up(activity_id=activity.id, snack_id=pistachio.id, person='李四', quantity=2)
    activity_service.activity_pick_up(activity_id=activity.id, snack_id=chocolate.id, person='王五', quantity=1)
    activity_service.activity_pick_up(activity_id=activity.id, snack_id=oreo.id, person='王五', quantity=1)
    activity_service.activity_pick_up(activity_id=activity.id, snack_id=chocolate.id, person='赵六', quantity=2)
    
    activity_pickups = session.query(ActivityPickup).all()
    for p in activity_pickups:
        print(f"  [{p.activity_item.snack.name}] {p.person} 领取 {p.quantity}个")
    
    print('\n=== 样例数据导入完成 ===')
    print(f"零食种类: {len(snacks)}")
    print(f"入库批次: {len(batches)}")
    print(f"日常领取记录: {len(pickups)}")
    print(f"活动数量: {session.query(Activity).count()}")
    print(f"活动商品: {session.query(ActivityItem).count()}")
    print(f"活动参与者: {session.query(ActivityParticipant).count()}")
    print(f"活动领取记录: {len(activity_pickups)}")
    
    return snacks, activity


if __name__ == '__main__':
    seed_data()