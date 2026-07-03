from datetime import date, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from models import Base, Snack, Batch, Pickup
from services import SnackService, BatchService, PickupService, StatisticsService
import os


TEST_DB_URI = 'sqlite:///test_snack_inventory.db'
TEST_DB_FILE = 'test_snack_inventory.db'


def setup_test_db():
    engine = create_engine(TEST_DB_URI, connect_args={'check_same_thread': False})
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    return Session()


def cleanup_test_db():
    if os.path.exists(TEST_DB_FILE):
        os.remove(TEST_DB_FILE)


def assert_equal(actual, expected, msg):
    if actual != expected:
        raise AssertionError(f"{msg}: 期望 {expected}, 实际 {actual}")


def assert_true(condition, msg):
    if not condition:
        raise AssertionError(f"{msg}")


def create_test_snack(session, name='测试饼干', daily_limit=3):
    snack_service = SnackService(session)
    return snack_service.add_snack(name, '饼干', daily_limit=daily_limit)


def test_stock_in():
    session = setup_test_db()
    batch_service = BatchService(session)
    stats_service = StatisticsService(session)
    today = date.today()

    snack = create_test_snack(session)

    batch1, error = batch_service.stock_in(
        snack_id=snack.id,
        quantity=20,
        source='测试来源1',
        expiry_date=today + timedelta(days=10),
        notes='第一批货'
    )
    assert_equal(error, None, "入库不应有错误")
    assert_equal(batch1.remaining, 20, "批次1剩余数量")
    assert_equal(batch1.quantity, 20, "批次1总数量")

    batch2, error = batch_service.stock_in(
        snack_id=snack.id,
        quantity=10,
        source='测试来源2',
        expiry_date=today + timedelta(days=5),
        notes='第二批货（临期）'
    )
    assert_equal(error, None, "入库不应有错误")
    assert_equal(batch2.remaining, 10, "批次2剩余数量")

    valid_batches = batch_service.get_valid_batches(snack.id)
    assert_equal(len(valid_batches), 2, "有效批次数量")
    assert_equal(valid_batches[0].id, batch2.id, "临期批次应优先")

    stock_detail = stats_service.get_snack_stock_detail(snack.id)
    assert_equal(stock_detail['total_valid_stock'], 30, "总有效库存")
    assert_equal(stock_detail['total_expired_stock'], 0, "总过期库存")

    session.close()
    print("✅ 入库测试通过")


def test_normal_pickup():
    session = setup_test_db()
    batch_service = BatchService(session)
    pickup_service = PickupService(session)
    stats_service = StatisticsService(session)
    today = date.today()

    snack = create_test_snack(session)

    batch1, _ = batch_service.stock_in(
        snack_id=snack.id,
        quantity=20,
        source='测试来源1',
        expiry_date=today + timedelta(days=10)
    )
    batch2, _ = batch_service.stock_in(
        snack_id=snack.id,
        quantity=10,
        source='测试来源2',
        expiry_date=today + timedelta(days=5)
    )

    pickups, error = pickup_service.pick_up(snack_id=snack.id, person='测试用户A', quantity=2)
    assert_equal(error, None, "正常领取不应有错误")
    assert_equal(len(pickups), 1, "领取记录数量")
    assert_equal(pickups[0].quantity, 2, "领取数量")

    session.refresh(batch2)
    assert_equal(batch2.remaining, 8, "临期批次扣减后剩余")

    session.refresh(batch1)
    assert_equal(batch1.remaining, 20, "非临期批次不应被扣减")

    today_count = pickup_service.get_today_pickup_count(snack.id, '测试用户A')
    assert_equal(today_count, 2, "今日领取数量")

    stock_detail = stats_service.get_snack_stock_detail(snack.id)
    assert_equal(stock_detail['total_valid_stock'], 28, "领取后总有效库存")

    session.close()
    print("✅ 正常领取测试通过")


def test_multiple_pickups_same_person():
    session = setup_test_db()
    batch_service = BatchService(session)
    pickup_service = PickupService(session)
    today = date.today()

    snack = create_test_snack(session)

    batch_service.stock_in(
        snack_id=snack.id,
        quantity=20,
        source='测试来源',
        expiry_date=today + timedelta(days=10)
    )

    pickups1, error = pickup_service.pick_up(snack_id=snack.id, person='测试用户A', quantity=2)
    assert_equal(error, None, "第一次领取不应有错误")

    today_count = pickup_service.get_today_pickup_count(snack.id, '测试用户A')
    assert_equal(today_count, 2, "第一次领取后今日数量")

    pickups2, error = pickup_service.pick_up(snack_id=snack.id, person='测试用户A', quantity=1)
    assert_equal(error, None, "第二次领取不应有错误")

    today_count = pickup_service.get_today_pickup_count(snack.id, '测试用户A')
    assert_equal(today_count, 3, "第二次领取后今日数量")

    pickups3, error = pickup_service.pick_up(snack_id=snack.id, person='测试用户A', quantity=1)
    assert_equal(pickups3, None, "超额领取应返回None")
    assert '超出每日限额' in error, "错误信息应包含限额提示"

    today_count = pickup_service.get_today_pickup_count(snack.id, '测试用户A')
    assert_equal(today_count, 3, "超额领取不应增加今日领取数量")

    pickup_records = pickup_service.get_pickups(snack_id=snack.id, person='测试用户A')
    assert_equal(len(pickup_records), 2, "失败领取不应产生记录")

    session.close()
    print("✅ 同一人当天多次领取测试通过")


def test_cross_batch_pickup():
    session = setup_test_db()
    batch_service = BatchService(session)
    pickup_service = PickupService(session)
    stats_service = StatisticsService(session)
    today = date.today()

    snack = create_test_snack(session)

    batch1, _ = batch_service.stock_in(
        snack_id=snack.id,
        quantity=20,
        source='正常批次',
        expiry_date=today + timedelta(days=10)
    )
    batch2, _ = batch_service.stock_in(
        snack_id=snack.id,
        quantity=5,
        source='临期批次',
        expiry_date=today + timedelta(days=2)
    )

    pickups1, error = pickup_service.pick_up(snack_id=snack.id, person='测试用户A', quantity=3)
    assert_equal(error, None, "第一次领取不应有错误")

    session.refresh(batch2)
    assert_equal(batch2.remaining, 2, "临期批次剩余2个")

    pickups2, error = pickup_service.pick_up(snack_id=snack.id, person='测试用户B', quantity=3)
    assert_equal(error, None, "跨批次领取不应有错误")
    assert_equal(len(pickups2), 2, "应产生2条领取记录")

    session.refresh(batch2)
    assert_equal(batch2.remaining, 0, "临期批次应被完全扣减")

    session.refresh(batch1)
    assert_equal(batch1.remaining, 19, "非临期批次应扣减1个")

    pickup_records = pickup_service.get_pickups(snack_id=snack.id)
    assert_equal(len(pickup_records), 3, "总领取记录数")

    stock_detail = stats_service.get_snack_stock_detail(snack.id)
    assert_equal(stock_detail['total_valid_stock'], 19, "跨批次领取后总库存")

    session.close()
    print("✅ 多个批次按保质期扣减测试通过")


def test_stock_insufficient():
    session = setup_test_db()
    batch_service = BatchService(session)
    pickup_service = PickupService(session)
    today = date.today()

    snack = create_test_snack(session)

    batch_service.stock_in(
        snack_id=snack.id,
        quantity=5,
        source='测试来源',
        expiry_date=today + timedelta(days=10)
    )

    pickups, error = pickup_service.pick_up(snack_id=snack.id, person='测试用户A', quantity=10)
    assert_equal(pickups, None, "库存不足应返回None")
    assert '库存不足' in error, "错误信息应包含库存不足提示"

    batch = batch_service.get_batch(1)
    assert_equal(batch.remaining, 5, "库存不足不应扣减库存")

    pickup_records = pickup_service.get_pickups(snack_id=snack.id)
    assert_equal(len(pickup_records), 0, "失败领取不应产生记录")

    session.close()
    print("✅ 库存不足被拦测试通过")


def test_expired_batch_not_pickable():
    session = setup_test_db()
    batch_service = BatchService(session)
    pickup_service = PickupService(session)
    stats_service = StatisticsService(session)
    today = date.today()

    snack = create_test_snack(session)

    expired_batch, _ = batch_service.stock_in(
        snack_id=snack.id,
        quantity=5,
        source='过期来源',
        expiry_date=today - timedelta(days=1),
        notes='已过期批次'
    )

    valid_batches = batch_service.get_valid_batches(snack.id)
    assert_equal(len(valid_batches), 0, "过期批次不应计入有效库存")

    expired_batches = batch_service.get_expired_batches()
    assert_equal(len(expired_batches), 1, "应能查询到过期批次")

    stock_detail = stats_service.get_snack_stock_detail(snack.id)
    assert_equal(stock_detail['total_valid_stock'], 0, "过期批次不应计入有效库存")
    assert_equal(stock_detail['total_expired_stock'], 5, "过期批次应计入过期库存")

    pickups, error = pickup_service.pick_up(snack_id=snack.id, person='测试用户A', quantity=1)
    assert_equal(pickups, None, "仅过期库存时领取应失败")
    assert '已全部过期' in error, "错误信息应包含过期提示"

    session.refresh(expired_batch)
    assert_equal(expired_batch.remaining, 5, "过期批次不应被扣减")

    session.close()
    print("✅ 过期批次不可领测试通过")


def test_replenishment_advice():
    session = setup_test_db()
    batch_service = BatchService(session)
    pickup_service = PickupService(session)
    stats_service = StatisticsService(session)
    today = date.today()

    snack = create_test_snack(session)

    replenish_empty = stats_service.get_replenishment_needs(threshold=10, days_lookback=1, planning_days=7)
    assert_equal(len(replenish_empty), 1, "无库存时应产生补货建议")

    batch_service.stock_in(
        snack_id=snack.id,
        quantity=20,
        source='初始库存',
        expiry_date=today + timedelta(days=30)
    )

    replenish_full = stats_service.get_replenishment_needs(threshold=10, days_lookback=1, planning_days=7)
    assert_equal(len(replenish_full), 0, "库存充足时不应产生补货建议")

    for i in range(5):
        pickup_service.pick_up(snack_id=snack.id, person=f'用户{i}', quantity=3)

    replenish_low = stats_service.get_replenishment_needs(threshold=10, days_lookback=1, planning_days=7)
    assert_equal(len(replenish_low), 1, "库存不足时应产生补货建议")
    assert_equal(replenish_low[0]['snack_name'], '测试饼干', "补货建议应针对测试饼干")
    assert_equal(replenish_low[0]['total_valid_stock'], 5, "有效库存")
    assert_equal(replenish_low[0]['expired_stock'], 0, "过期库存")
    assert replenish_low[0]['suggested_replenish'] > 0, "应建议补货数量"

    session.close()
    print("✅ 补货建议变化测试通过")


def test_failed_pickup_no_record():
    session = setup_test_db()
    batch_service = BatchService(session)
    pickup_service = PickupService(session)
    today = date.today()

    snack = create_test_snack(session)

    batch_service.stock_in(
        snack_id=snack.id,
        quantity=5,
        source='测试来源',
        expiry_date=today + timedelta(days=10)
    )

    pickup_service.pick_up(snack_id=snack.id, person='测试用户A', quantity=3)

    initial_count = session.query(Pickup).count()
    assert_equal(initial_count, 1, "初始领取记录数")

    pickups_fail1, error = pickup_service.pick_up(snack_id=snack.id, person='测试用户A', quantity=1)
    assert_equal(pickups_fail1, None, "超限额应失败")

    pickups_fail2, error = pickup_service.pick_up(snack_id=999, person='测试用户B', quantity=1)
    assert_equal(pickups_fail2, None, "不存在的零食应失败")

    pickups_fail3, error = pickup_service.pick_up(snack_id=snack.id, person='测试用户C', quantity=10)
    assert_equal(pickups_fail3, None, "库存不足应失败")

    final_count = session.query(Pickup).count()
    assert_equal(final_count, initial_count, "失败领取不应产生记录")

    session.close()
    print("✅ 失败领取不产生记录测试通过")


def test_statistics_sync():
    session = setup_test_db()
    batch_service = BatchService(session)
    pickup_service = PickupService(session)
    stats_service = StatisticsService(session)
    today = date.today()

    snack = create_test_snack(session)

    batch_service.stock_in(
        snack_id=snack.id,
        quantity=20,
        source='测试来源',
        expiry_date=today + timedelta(days=10)
    )

    pickup_service.pick_up(snack_id=snack.id, person='测试用户A', quantity=2)
    pickup_service.pick_up(snack_id=snack.id, person='测试用户B', quantity=1)

    audit_report = stats_service.get_stock_audit_report(days_lookback=1, planning_days=7)

    assert_equal(audit_report['summary']['total_snacks'], 1, "零食种类数")
    assert_equal(audit_report['summary']['total_valid_stock'], 17, "总有效库存")
    assert_equal(audit_report['summary']['total_expired_stock'], 0, "总过期库存")

    snack_report = audit_report['snack_reports'][0]
    assert_equal(snack_report['snack_name'], '测试饼干', "零食名称")
    assert_equal(snack_report['stock_summary']['total_valid_stock'], 17, "有效库存")
    assert_equal(snack_report['consumption']['period_total_picked'], 3, "期间领取总量")

    session.close()
    print("✅ 统计数据同步验证测试通过")


def test_sequential_multi_user():
    session = setup_test_db()
    snack_service = SnackService(session)
    batch_service = BatchService(session)
    pickup_service = PickupService(session)
    today = date.today()

    snack = snack_service.add_snack('多用户测试饼干', '饼干', daily_limit=3)

    batch_service.stock_in(
        snack_id=snack.id,
        quantity=10,
        source='多用户测试',
        expiry_date=today + timedelta(days=10)
    )

    users = ['用户1', '用户2', '用户3', '用户4']
    success_count = 0

    for user in users:
        for i in range(3):
            pickups, error = pickup_service.pick_up(snack_id=snack.id, person=user, quantity=1)
            if error is None:
                success_count += 1

    batch = batch_service.get_batch(1)
    assert_equal(batch.remaining, 0, "库存应被完全领取")

    assert_equal(success_count, 10, "总成功领取次数")

    pickup_records = pickup_service.get_pickups(snack_id=snack.id)
    assert_equal(len(pickup_records), 10, "总领取记录数")

    session.close()
    print("✅ 多用户顺序领取测试通过")


def run_all_tests():
    print("=" * 60)
    print("零食罐业务测试套件")
    print("=" * 60)

    tests = [
        test_stock_in,
        test_normal_pickup,
        test_multiple_pickups_same_person,
        test_cross_batch_pickup,
        test_stock_insufficient,
        test_expired_batch_not_pickable,
        test_replenishment_advice,
        test_failed_pickup_no_record,
        test_statistics_sync,
        test_sequential_multi_user
    ]

    for test in tests:
        print(f"\n--- 运行 {test.__name__} ---")
        try:
            test()
        except Exception as e:
            print(f"❌ {test.__name__} 失败: {e}")
            cleanup_test_db()
            raise

    cleanup_test_db()
    print("\n" + "=" * 60)
    print("所有业务测试全部通过!")
    print("=" * 60)


if __name__ == '__main__':
    run_all_tests()