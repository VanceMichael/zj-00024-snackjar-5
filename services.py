from datetime import datetime, date
from sqlalchemy import func, and_, extract
from sqlalchemy.sql.functions import coalesce
from models import Snack, Batch, Pickup, Activity, ActivityItem, ActivityParticipant, ActivityPickup
from dateutil.relativedelta import relativedelta


class SnackService:
    def __init__(self, session):
        self.session = session
    
    def add_snack(self, name, category, daily_limit=3):
        snack = Snack(name=name, category=category, daily_limit=daily_limit)
        self.session.add(snack)
        self.session.commit()
        return snack
    
    def get_snack(self, snack_id):
        return self.session.query(Snack).get(snack_id)
    
    def get_all_snacks(self):
        return self.session.query(Snack).all()
    
    def get_snacks_by_category(self, category):
        return self.session.query(Snack).filter(Snack.category == category).all()


class BatchService:
    def __init__(self, session):
        self.session = session
    
    def stock_in(self, snack_id, quantity, source, expiry_date, notes=''):
        snack = self.session.query(Snack).get(snack_id)
        if not snack:
            return None, '零食不存在'
        
        batch = Batch(
            snack_id=snack_id,
            quantity=quantity,
            remaining=quantity,
            source=source,
            expiry_date=expiry_date,
            notes=notes
        )
        self.session.add(batch)
        self.session.commit()
        return batch, None
    
    def get_batch(self, batch_id):
        return self.session.query(Batch).get(batch_id)
    
    def get_batches_by_snack(self, snack_id):
        return self.session.query(Batch).filter(Batch.snack_id == snack_id).all()
    
    def get_valid_batches(self, snack_id):
        today = date.today()
        return self.session.query(Batch)\
            .filter(and_(
                Batch.snack_id == snack_id,
                Batch.remaining > 0,
                Batch.expiry_date >= today
            ))\
            .order_by(Batch.expiry_date)\
            .all()
    
    def get_expiring_batches(self, days=7):
        today = date.today()
        expiry_threshold = today + relativedelta(days=days)
        return self.session.query(Batch)\
            .filter(and_(
                Batch.remaining > 0,
                Batch.expiry_date >= today,
                Batch.expiry_date <= expiry_threshold
            ))\
            .order_by(Batch.expiry_date)\
            .all()
    
    def get_expired_batches(self):
        today = date.today()
        return self.session.query(Batch)\
            .filter(and_(
                Batch.remaining > 0,
                Batch.expiry_date < today
            ))\
            .order_by(Batch.expiry_date)\
            .all()


class PickupService:
    def __init__(self, session):
        self.session = session
    
    def get_today_pickup_count(self, snack_id, person):
        today = date.today()
        total = self.session.query(func.sum(Pickup.quantity))\
            .join(Batch)\
            .filter(and_(
                Batch.snack_id == snack_id,
                Pickup.person == person,
                extract('year', Pickup.picked_at) == today.year,
                extract('month', Pickup.picked_at) == today.month,
                extract('day', Pickup.picked_at) == today.day
            ))\
            .scalar()
        return total or 0
    
    def pick_up(self, snack_id, person, quantity):
        snack = self.session.query(Snack).get(snack_id)
        if not snack:
            return None, '零食不存在'
        
        today = date.today()
        today_count = self.get_today_pickup_count(snack_id, person)
        
        valid_batches = self.session.query(Batch)\
            .filter(and_(
                Batch.snack_id == snack_id,
                Batch.remaining > 0,
                Batch.expiry_date >= today
            ))\
            .order_by(Batch.expiry_date)\
            .all()
        
        expired_batches = self.session.query(Batch)\
            .filter(and_(
                Batch.snack_id == snack_id,
                Batch.remaining > 0,
                Batch.expiry_date < today
            ))\
            .all()
        
        total_available = sum(b.remaining for b in valid_batches)
        total_expired = sum(b.remaining for b in expired_batches)
        
        errors = []
        if total_available == 0:
            if total_expired > 0:
                errors.append(f'该零食已全部过期，过期库存{total_expired}个')
            else:
                errors.append('该零食暂无库存')
        elif total_available < quantity:
            errors.append(f'库存不足，剩余{total_available}个')
        
        if today_count + quantity > snack.daily_limit:
            errors.append(f'超出每日限额，今日已领取{today_count}个，限额{snack.daily_limit}个')
        
        if errors:
            return None, '；'.join(errors)
        
        try:
            remaining_to_pick = quantity
            pickups = []
            
            for batch in valid_batches:
                if remaining_to_pick <= 0:
                    break
                
                pick_count = min(batch.remaining, remaining_to_pick)
                batch.remaining -= pick_count
                remaining_to_pick -= pick_count
                
                pickup = Pickup(
                    batch_id=batch.id,
                    person=person,
                    quantity=pick_count
                )
                self.session.add(pickup)
                pickups.append(pickup)
            
            if remaining_to_pick > 0:
                self.session.rollback()
                return None, f'扣减库存过程中发现库存不足，剩余{total_available}个'
            
            self.session.commit()
            return pickups, None
        except Exception as e:
            self.session.rollback()
            return None, f'领取失败：{str(e)}'
    
    def get_pickups(self, snack_id=None, person=None, start_date=None, end_date=None):
        query = self.session.query(Pickup).join(Batch)
        
        if snack_id:
            query = query.filter(Batch.snack_id == snack_id)
        if person:
            query = query.filter(Pickup.person == person)
        if start_date:
            query = query.filter(Pickup.picked_at >= start_date)
        if end_date:
            query = query.filter(Pickup.picked_at <= end_date)
        
        return query.order_by(Pickup.picked_at.desc()).all()


class StatisticsService:
    def __init__(self, session):
        self.session = session
    
    def get_stock_by_category(self, near_expiry_days=7):
        today = date.today()
        near_expiry_threshold = today + relativedelta(days=near_expiry_days)
        
        valid_stock = self.session.query(
            Snack.category,
            coalesce(func.sum(Batch.remaining), 0).label('valid_stock')
        )\
        .outerjoin(Batch, and_(
            Batch.snack_id == Snack.id,
            Batch.expiry_date >= today,
            Batch.remaining > 0
        ))\
        .group_by(Snack.category)\
        .all()
        
        near_expiry_stock = self.session.query(
            Snack.category,
            coalesce(func.sum(Batch.remaining), 0).label('near_expiry_stock')
        )\
        .outerjoin(Batch, and_(
            Batch.snack_id == Snack.id,
            Batch.expiry_date >= today,
            Batch.expiry_date <= near_expiry_threshold,
            Batch.remaining > 0
        ))\
        .group_by(Snack.category)\
        .all()
        
        expired_stock = self.session.query(
            Snack.category,
            coalesce(func.sum(Batch.remaining), 0).label('expired_stock')
        )\
        .outerjoin(Batch, and_(
            Batch.snack_id == Snack.id,
            Batch.expiry_date < today,
            Batch.remaining > 0
        ))\
        .group_by(Snack.category)\
        .all()
        
        result_dict = {}
        for r in valid_stock:
            result_dict[r.category] = {
                'category': r.category,
                'valid_stock': r.valid_stock or 0,
                'near_expiry_stock': 0,
                'expired_stock': 0,
                'total_stock': r.valid_stock or 0,
                'near_expiry_ratio': 0
            }
        
        for r in near_expiry_stock:
            if r.category in result_dict:
                result_dict[r.category]['near_expiry_stock'] = r.near_expiry_stock or 0
        
        for r in expired_stock:
            if r.category in result_dict:
                result_dict[r.category]['expired_stock'] = r.expired_stock or 0
        
        for category, data in result_dict.items():
            data['total_stock'] = data['valid_stock'] + data['expired_stock']
            if data['valid_stock'] > 0:
                data['near_expiry_ratio'] = round(data['near_expiry_stock'] / data['valid_stock'], 2)
        
        return sorted(result_dict.values(), key=lambda x: x['total_stock'], reverse=True)
    
    def get_pickup_by_person(self, days=30):
        start_date = date.today() - relativedelta(days=days)
        
        result = self.session.query(
            Pickup.person,
            func.sum(Pickup.quantity).label('total_picked')
        )\
        .filter(Pickup.picked_at >= start_date)\
        .group_by(Pickup.person)\
        .order_by(func.sum(Pickup.quantity).desc())\
        .all()
        
        return [{'person': r.person, 'total_picked': r.total_picked or 0} for r in result]
    
    def get_expiring_batches(self, days=7, urgent_ratio_threshold=0.5):
        today = date.today()
        expiry_threshold = today + relativedelta(days=days)
        
        expiring_batches = self.session.query(Batch)\
            .join(Snack)\
            .filter(and_(
                Batch.remaining > 0,
                Batch.expiry_date >= today,
                Batch.expiry_date <= expiry_threshold
            ))\
            .order_by(Batch.expiry_date)\
            .all()
        
        expiring_list = [{
            'batch_id': b.id,
            'snack_id': b.snack_id,
            'snack_name': b.snack.name,
            'category': b.snack.category,
            'remaining': b.remaining,
            'expiry_date': b.expiry_date.isoformat(),
            'days_until_expiry': (b.expiry_date - today).days,
            'source': b.source,
            'notes': b.notes
        } for b in expiring_batches]
        
        snack_groups = {}
        for item in expiring_list:
            snack_id = item['snack_id']
            if snack_id not in snack_groups:
                snack_groups[snack_id] = {
                    'snack_id': snack_id,
                    'snack_name': item['snack_name'],
                    'category': item['category'],
                    'near_expiry_stock': 0,
                    'total_valid_stock': 0,
                    'near_expiry_ratio': 0,
                    'urgent': False,
                    'batches': []
                }
            snack_groups[snack_id]['near_expiry_stock'] += item['remaining']
            snack_groups[snack_id]['batches'].append(item)
        
        for snack_id, group in snack_groups.items():
            all_batches = self.session.query(Batch)\
                .filter(and_(
                    Batch.snack_id == snack_id,
                    Batch.remaining > 0,
                    Batch.expiry_date >= today
                ))\
                .all()
            group['total_valid_stock'] = sum(b.remaining for b in all_batches)
            
            if group['total_valid_stock'] > 0:
                group['near_expiry_ratio'] = round(group['near_expiry_stock'] / group['total_valid_stock'], 2)
                group['urgent'] = group['near_expiry_ratio'] >= urgent_ratio_threshold
        
        snack_summary = sorted(snack_groups.values(), key=lambda x: (not x['urgent'], x['near_expiry_ratio']), reverse=True)
        
        return {
            'expiring_batches': expiring_list,
            'snack_summary': snack_summary,
            'urgent_count': sum(1 for g in snack_groups.values() if g['urgent']),
            'total_expiring_items': sum(g['near_expiry_stock'] for g in snack_groups.values())
        }
    
    def get_replenishment_needs(self, threshold=10, days_lookback=30, planning_days=14, near_expiry_days=7, near_expiry_discount=0.3):
        today = date.today()
        near_expiry_threshold = today + relativedelta(days=near_expiry_days)
        start_date = today - relativedelta(days=days_lookback)
        
        snacks = self.session.query(Snack).all()
        result = []
        
        for snack in snacks:
            batches = self.session.query(Batch)\
                .filter(Batch.snack_id == snack.id)\
                .order_by(Batch.expiry_date)\
                .all()
            
            total_valid = sum(b.remaining for b in batches if b.expiry_date >= today)
            near_expiry_stock = sum(b.remaining for b in batches if near_expiry_threshold >= b.expiry_date >= today)
            expired_stock = sum(b.remaining for b in batches if b.expiry_date < today)
            
            effective_stock = (total_valid - near_expiry_stock) + (near_expiry_stock * near_expiry_discount)
            
            pickup_total = self.session.query(func.sum(Pickup.quantity))\
                .join(Batch)\
                .filter(and_(
                    Batch.snack_id == snack.id,
                    Pickup.picked_at >= start_date
                ))\
                .scalar() or 0
            
            daily_consumption_rate = pickup_total / days_lookback if days_lookback > 0 else 0
            
            projected_consumption = daily_consumption_rate * planning_days
            suggested_replenish = max(0, int(round(projected_consumption - effective_stock)))
            
            batch_details = []
            for b in batches:
                days_left = (b.expiry_date - today).days
                batch_details.append({
                    'batch_id': b.id,
                    'remaining': b.remaining,
                    'expiry_date': b.expiry_date.isoformat(),
                    'days_until_expiry': days_left,
                    'status': 'expired' if days_left < 0 else 'near_expiry' if days_left <= near_expiry_days else 'valid',
                    'source': b.source,
                    'notes': b.notes
                })
            
            needs_replenishment = effective_stock < threshold or suggested_replenish > 0
            
            if needs_replenishment:
                result.append({
                    'snack_id': snack.id,
                    'snack_name': snack.name,
                    'category': snack.category,
                    'total_valid_stock': total_valid,
                    'near_expiry_stock': near_expiry_stock,
                    'expired_stock': expired_stock,
                    'effective_stock': round(effective_stock, 1),
                    'daily_consumption_rate': round(daily_consumption_rate, 2),
                    'projected_consumption': round(projected_consumption, 1),
                    'suggested_replenish': suggested_replenish,
                    'needs_replenishment': needs_replenishment,
                    'batch_details': batch_details
                })
        
        return sorted(result, key=lambda x: x['suggested_replenish'], reverse=True)
    
    def get_snack_stock_detail(self, snack_id):
        batches = self.session.query(Batch)\
            .filter(Batch.snack_id == snack_id)\
            .order_by(Batch.expiry_date)\
            .all()
        
        today = date.today()
        total_valid = sum(b.remaining for b in batches if b.expiry_date >= today)
        total_expired = sum(b.remaining for b in batches if b.expiry_date < today)
        
        return {
            'snack_id': snack_id,
            'snack_name': batches[0].snack.name if batches else None,
            'total_valid_stock': total_valid,
            'total_expired_stock': total_expired,
            'batches': [{
                'batch_id': b.id,
                'remaining': b.remaining,
                'expiry_date': b.expiry_date.isoformat(),
                'is_expired': b.expiry_date < today,
                'days_until_expiry': (b.expiry_date - today).days if b.expiry_date >= today else None,
                'source': b.source,
                'notes': b.notes
            } for b in batches]
        }
    
    def get_activity_affected_stock(self):
        result = self.session.query(
            Snack.id,
            Snack.name,
            Snack.category,
            coalesce(func.sum(ActivityItem.allocated_quantity), 0).label('allocated'),
            coalesce(func.sum(ActivityItem.remaining), 0).label('reserved')
        )\
        .outerjoin(ActivityItem, and_(
            ActivityItem.snack_id == Snack.id,
            ActivityItem.activity_id.in_(
                self.session.query(Activity.id).filter(Activity.status == 'active')
            )
        ))\
        .group_by(Snack.id, Snack.name, Snack.category)\
        .having(coalesce(func.sum(ActivityItem.allocated_quantity), 0) > 0)\
        .all()
        
        return [{
            'snack_id': r.id,
            'snack_name': r.name,
            'category': r.category,
            'allocated': r.allocated or 0,
            'reserved': r.reserved or 0,
            'consumed': (r.allocated or 0) - (r.reserved or 0)
        } for r in result]
    
    def get_stock_audit_report(self, days_lookback=30, planning_days=14, near_expiry_days=7, near_expiry_discount=0.3, replenish_threshold=10):
        today = date.today()
        near_expiry_threshold = today + relativedelta(days=near_expiry_days)
        start_date = today - relativedelta(days=days_lookback)
        
        snacks = self.session.query(Snack).all()
        snack_reports = []
        summary = {
            'total_snacks': len(snacks),
            'total_valid_stock': 0,
            'total_near_expiry_stock': 0,
            'total_expired_stock': 0,
            'total_suggested_replenish': 0,
            'needs_replenishment_count': 0,
            'urgent_expiry_count': 0
        }
        
        for snack in snacks:
            batches = self.session.query(Batch)\
                .filter(Batch.snack_id == snack.id)\
                .order_by(Batch.expiry_date)\
                .all()
            
            total_valid = sum(b.remaining for b in batches if b.expiry_date >= today)
            near_expiry_stock = sum(b.remaining for b in batches if near_expiry_threshold >= b.expiry_date >= today)
            expired_stock = sum(b.remaining for b in batches if b.expiry_date < today)
            total_quantity = sum(b.quantity for b in batches)
            total_picked = sum(b.quantity - b.remaining for b in batches)
            
            effective_stock = (total_valid - near_expiry_stock) + (near_expiry_stock * near_expiry_discount)
            
            pickup_total = self.session.query(func.sum(Pickup.quantity))\
                .join(Batch)\
                .filter(and_(
                    Batch.snack_id == snack.id,
                    Pickup.picked_at >= start_date
                ))\
                .scalar() or 0
            
            daily_consumption_rate = pickup_total / days_lookback if days_lookback > 0 else 0
            projected_consumption = daily_consumption_rate * planning_days
            suggested_replenish = max(0, int(round(projected_consumption - effective_stock)))
            needs_replenishment = effective_stock < replenish_threshold or suggested_replenish > 0
            
            near_expiry_ratio = round(near_expiry_stock / total_valid, 2) if total_valid > 0 else 0
            urgent_expiry = near_expiry_ratio >= 0.5
            
            batch_details = []
            for b in batches:
                days_left = (b.expiry_date - today).days
                picked_from_batch = b.quantity - b.remaining
                batch_details.append({
                    'batch_id': b.id,
                    'initial_quantity': b.quantity,
                    'picked': picked_from_batch,
                    'remaining': b.remaining,
                    'expiry_date': b.expiry_date.isoformat(),
                    'days_until_expiry': days_left,
                    'status': 'expired' if days_left < 0 else 'near_expiry' if days_left <= near_expiry_days else 'valid',
                    'source': b.source,
                    'notes': b.notes
                })
            
            recent_pickups = self.session.query(Pickup)\
                .join(Batch)\
                .filter(and_(
                    Batch.snack_id == snack.id,
                    Pickup.picked_at >= start_date
                ))\
                .order_by(Pickup.picked_at.desc())\
                .limit(10)\
                .all()
            
            pickup_records = [{
                'pickup_id': p.id,
                'batch_id': p.batch_id,
                'person': p.person,
                'quantity': p.quantity,
                'picked_at': p.picked_at.isoformat()
            } for p in recent_pickups]
            
            snack_report = {
                'snack_id': snack.id,
                'snack_name': snack.name,
                'category': snack.category,
                'daily_limit': snack.daily_limit,
                'stock_summary': {
                    'total_quantity': total_quantity,
                    'total_picked': total_picked,
                    'total_valid_stock': total_valid,
                    'near_expiry_stock': near_expiry_stock,
                    'expired_stock': expired_stock,
                    'near_expiry_ratio': near_expiry_ratio,
                    'urgent_expiry': urgent_expiry
                },
                'consumption': {
                    'days_lookback': days_lookback,
                    'period_total_picked': pickup_total,
                    'daily_consumption_rate': round(daily_consumption_rate, 2),
                    'projected_consumption': round(projected_consumption, 1)
                },
                'replenishment': {
                    'effective_stock': round(effective_stock, 1),
                    'threshold': replenish_threshold,
                    'suggested_replenish': suggested_replenish,
                    'needs_replenishment': needs_replenishment,
                    'explanation': f"基于过去{days_lookback}天日均消耗{round(daily_consumption_rate, 2)}个，预计{planning_days}天消耗{round(projected_consumption, 1)}个，有效库存{round(effective_stock, 1)}个（临期库存{near_expiry_stock}个按{int(near_expiry_discount*100)}%折算）"
                },
                'batch_details': batch_details,
                'recent_pickups': pickup_records
            }
            
            snack_reports.append(snack_report)
            
            summary['total_valid_stock'] += total_valid
            summary['total_near_expiry_stock'] += near_expiry_stock
            summary['total_expired_stock'] += expired_stock
            summary['total_suggested_replenish'] += suggested_replenish
            if needs_replenishment:
                summary['needs_replenishment_count'] += 1
            if urgent_expiry:
                summary['urgent_expiry_count'] += 1
        
        category_stats = self.get_stock_by_category(near_expiry_days=near_expiry_days)
        
        return {
            'report_date': today.isoformat(),
            'summary': summary,
            'category_stats': category_stats,
            'snack_reports': snack_reports
        }


class ActivityService:
    def __init__(self, session):
        self.session = session
    
    def create_activity(self, name, start_time, end_time, notes=''):
        activity = Activity(
            name=name,
            start_time=start_time,
            end_time=end_time,
            notes=notes,
            status='pending'
        )
        self.session.add(activity)
        self.session.commit()
        return activity
    
    def get_activity(self, activity_id):
        return self.session.query(Activity).get(activity_id)
    
    def get_activities(self, status=None):
        query = self.session.query(Activity).order_by(Activity.created_at.desc())
        if status:
            query = query.filter(Activity.status == status)
        return query.all()
    
    def add_activity_item(self, activity_id, snack_id, quantity, activity_limit=1, min_stock_threshold=0):
        activity = self.session.query(Activity).get(activity_id)
        if not activity:
            return None, '活动不存在'
        
        if activity.status not in ['pending', 'active']:
            return None, '活动状态不允许添加商品'
        
        snack = self.session.query(Snack).get(snack_id)
        if not snack:
            return None, '零食不存在'
        
        today = date.today()
        valid_batches = self.session.query(Batch)\
            .filter(and_(
                Batch.snack_id == snack_id,
                Batch.remaining > 0,
                Batch.expiry_date >= today
            ))\
            .order_by(Batch.expiry_date)\
            .all()
        
        total_valid_stock = sum(b.remaining for b in valid_batches)
        
        if total_valid_stock == 0:
            return None, '该零食无有效库存'
        
        if total_valid_stock < quantity:
            return None, f'库存不足，有效库存{total_valid_stock}个，需预留{quantity}个'
        
        if total_valid_stock <= min_stock_threshold:
            return None, f'库存低于阈值({min_stock_threshold})，不能加入活动'
        
        try:
            remaining_to_allocate = quantity
            activity_items = []
            
            for batch in valid_batches:
                if remaining_to_allocate <= 0:
                    break
                
                allocate_count = min(batch.remaining, remaining_to_allocate)
                batch.remaining -= allocate_count
                remaining_to_allocate -= allocate_count
                
                activity_item = ActivityItem(
                    activity_id=activity_id,
                    snack_id=snack_id,
                    batch_id=batch.id,
                    allocated_quantity=allocate_count,
                    remaining=allocate_count,
                    activity_limit=activity_limit
                )
                self.session.add(activity_item)
                activity_items.append(activity_item)
            
            if remaining_to_allocate > 0:
                self.session.rollback()
                return None, '预留过程中库存不足'
            
            self.session.commit()
            return activity_items, None
        except Exception as e:
            self.session.rollback()
            return None, f'添加活动商品失败：{str(e)}'
    
    def add_participants(self, activity_id, persons):
        activity = self.session.query(Activity).get(activity_id)
        if not activity:
            return None, '活动不存在'
        
        if activity.status not in ['pending', 'active']:
            return None, '活动状态不允许添加参与者'
        
        existing_persons = {p.person for p in activity.participants}
        added = []
        
        for person in persons:
            if person not in existing_persons:
                participant = ActivityParticipant(
                    activity_id=activity_id,
                    person=person
                )
                self.session.add(participant)
                added.append(participant)
                existing_persons.add(person)
        
        self.session.commit()
        return added, None
    
    def get_participants(self, activity_id):
        return self.session.query(ActivityParticipant)\
            .filter(ActivityParticipant.activity_id == activity_id)\
            .all()
    
    def get_activity_items(self, activity_id):
        return self.session.query(ActivityItem)\
            .filter(ActivityItem.activity_id == activity_id)\
            .all()
    
    def get_activity_pickup_count(self, activity_id, snack_id, person):
        total = self.session.query(func.sum(ActivityPickup.quantity))\
            .join(ActivityItem)\
            .filter(and_(
                ActivityPickup.activity_id == activity_id,
                ActivityItem.snack_id == snack_id,
                ActivityPickup.person == person
            ))\
            .scalar()
        return total or 0
    
    def activity_pick_up(self, activity_id, snack_id, person, quantity):
        activity = self.session.query(Activity).get(activity_id)
        if not activity:
            return None, '活动不存在'
        
        if activity.status != 'active':
            return None, '活动未开始或已结束'
        
        now = datetime.now()
        if now < activity.start_time or now > activity.end_time:
            return None, '不在活动时间范围内'
        
        snack = self.session.query(Snack).get(snack_id)
        if not snack:
            return None, '零食不存在'
        
        activity_items = self.session.query(ActivityItem)\
            .filter(and_(
                ActivityItem.activity_id == activity_id,
                ActivityItem.snack_id == snack_id,
                ActivityItem.remaining > 0
            ))\
            .order_by(ActivityItem.id)\
            .all()
        
        if not activity_items:
            return None, '该零食未在活动中配置或已领完'
        
        total_activity_stock = sum(item.remaining for item in activity_items)
        
        if total_activity_stock < quantity:
            return None, f'活动库存不足，剩余{total_activity_stock}个'
        
        person_activity_count = self.get_activity_pickup_count(activity_id, snack_id, person)
        activity_limit = activity_items[0].activity_limit
        
        if person_activity_count + quantity > activity_limit:
            return None, f'超出活动领取限额，已领取{person_activity_count}个，限额{activity_limit}个'
        
        try:
            remaining_to_pick = quantity
            pickups = []
            
            for item in activity_items:
                if remaining_to_pick <= 0:
                    break
                
                pick_count = min(item.remaining, remaining_to_pick)
                item.remaining -= pick_count
                remaining_to_pick -= pick_count
                
                pickup = ActivityPickup(
                    activity_id=activity_id,
                    activity_item_id=item.id,
                    person=person,
                    quantity=pick_count
                )
                self.session.add(pickup)
                pickups.append(pickup)
            
            if remaining_to_pick > 0:
                self.session.rollback()
                return None, '扣减活动库存过程中发现库存不足'
            
            self.session.commit()
            return pickups, None
        except Exception as e:
            self.session.rollback()
            return None, f'活动领取失败：{str(e)}'
    
    def start_activity(self, activity_id):
        activity = self.session.query(Activity).get(activity_id)
        if not activity:
            return None, '活动不存在'
        
        if activity.status != 'pending':
            return None, '活动状态不允许开始'
        
        activity.status = 'active'
        self.session.commit()
        return activity, None
    
    def end_activity(self, activity_id):
        activity = self.session.query(Activity).get(activity_id)
        if not activity:
            return None, '活动不存在'
        
        if activity.status not in ['pending', 'active']:
            return None, '活动状态不允许结束'
        
        activity_items = self.session.query(ActivityItem)\
            .filter(ActivityItem.activity_id == activity_id)\
            .all()
        
        for item in activity_items:
            batch = self.session.query(Batch).get(item.batch_id)
            if batch:
                batch.remaining += item.remaining
        
        activity.status = 'ended'
        self.session.commit()
        return activity, None
    
    def cancel_activity(self, activity_id):
        activity = self.session.query(Activity).get(activity_id)
        if not activity:
            return None, '活动不存在'
        
        if activity.status != 'pending':
            return None, '只能取消未开始的活动'
        
        activity_items = self.session.query(ActivityItem)\
            .filter(ActivityItem.activity_id == activity_id)\
            .all()
        
        for item in activity_items:
            batch = self.session.query(Batch).get(item.batch_id)
            if batch:
                batch.remaining += item.allocated_quantity
        
        activity.status = 'cancelled'
        self.session.commit()
        return activity, None
    
    def get_activity_statistics(self, activity_id):
        activity = self.session.query(Activity).get(activity_id)
        if not activity:
            return None, '活动不存在'
        
        activity_items = self.session.query(ActivityItem)\
            .filter(ActivityItem.activity_id == activity_id)\
            .all()
        
        total_allocated = sum(item.allocated_quantity for item in activity_items)
        total_remaining = sum(item.remaining for item in activity_items)
        total_consumed = total_allocated - total_remaining
        
        participant_count = self.session.query(ActivityParticipant)\
            .filter(ActivityParticipant.activity_id == activity_id)\
            .count()
        
        pickup_count = self.session.query(ActivityPickup)\
            .filter(ActivityPickup.activity_id == activity_id)\
            .count()
        
        person_stats = self.session.query(
            ActivityPickup.person,
            func.sum(ActivityPickup.quantity).label('total_picked')
        )\
        .filter(ActivityPickup.activity_id == activity_id)\
        .group_by(ActivityPickup.person)\
        .order_by(func.sum(ActivityPickup.quantity).desc())\
        .all()
        
        snack_stats = self.session.query(
            ActivityItem.snack_id,
            Snack.name.label('snack_name'),
            func.sum(ActivityItem.allocated_quantity).label('allocated'),
            func.sum(ActivityItem.allocated_quantity - ActivityItem.remaining).label('consumed')
        )\
        .join(Snack, ActivityItem.snack_id == Snack.id)\
        .filter(ActivityItem.activity_id == activity_id)\
        .group_by(ActivityItem.snack_id, Snack.name)\
        .all()
        
        return {
            'activity_id': activity_id,
            'activity_name': activity.name,
            'status': activity.status,
            'total_allocated': total_allocated,
            'total_consumed': total_consumed,
            'total_remaining': total_remaining,
            'participant_count': participant_count,
            'pickup_count': pickup_count,
            'participation_rate': round(pickup_count / participant_count * 100, 1) if participant_count > 0 else 0,
            'person_stats': [{'person': r.person, 'total_picked': r.total_picked or 0} for r in person_stats],
            'snack_stats': [{
                'snack_id': r.snack_id,
                'snack_name': r.snack_name,
                'allocated': r.allocated or 0,
                'consumed': r.consumed or 0,
                'consumption_rate': round((r.consumed or 0) / (r.allocated or 1) * 100, 1)
            } for r in snack_stats]
        }, None
    
    def get_activity_review(self, activity_id):
        activity = self.session.query(Activity).get(activity_id)
        if not activity:
            return None, '活动不存在'
        
        activity_items = self.session.query(ActivityItem)\
            .filter(ActivityItem.activity_id == activity_id)\
            .all()
        
        total_allocated = sum(item.allocated_quantity for item in activity_items)
        total_remaining = sum(item.remaining for item in activity_items)
        total_consumed = total_allocated - total_remaining
        
        participant_count = self.session.query(ActivityParticipant)\
            .filter(ActivityParticipant.activity_id == activity_id)\
            .count()
        
        pickup_stats = self.session.query(
            ActivityPickup.person,
            func.sum(ActivityPickup.quantity).label('total_picked'),
            func.count(ActivityPickup.id).label('pickup_times')
        )\
        .filter(ActivityPickup.activity_id == activity_id)\
        .group_by(ActivityPickup.person)\
        .order_by(func.sum(ActivityPickup.quantity).desc())\
        .all()
        
        snack_details = []
        for item in activity_items:
            batch = self.session.query(Batch).get(item.batch_id)
            consumed = item.allocated_quantity - item.remaining
            snack_details.append({
                'snack_name': item.snack.name if item.snack else None,
                'batch_id': item.batch_id,
                'allocated': item.allocated_quantity,
                'consumed': consumed,
                'remaining_after_activity': item.remaining,
                'consumption_rate': round(consumed / item.allocated_quantity * 100, 1),
                'batch_source': batch.source if batch else None,
                'batch_expiry_date': batch.expiry_date.isoformat() if batch else None
            })
        
        return {
            'activity_id': activity_id,
            'activity_name': activity.name,
            'status': activity.status,
            'start_time': activity.start_time.isoformat() if activity.start_time else None,
            'end_time': activity.end_time.isoformat() if activity.end_time else None,
            'total_allocated': total_allocated,
            'total_consumed': total_consumed,
            'total_remaining': total_remaining,
            'returned_to_stock': total_remaining if activity.status == 'ended' else 0,
            'participant_count': participant_count,
            'actual_participant_count': len(pickup_stats),
            'participation_rate': round(len(pickup_stats) / participant_count * 100, 1) if participant_count > 0 else 0,
            'snack_details': snack_details,
            'person_details': [{
                'person': r.person,
                'total_picked': r.total_picked or 0,
                'pickup_times': r.pickup_times or 0
            } for r in pickup_stats]
        }, None