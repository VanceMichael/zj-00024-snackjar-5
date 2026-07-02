from datetime import datetime, date
from sqlalchemy import func, and_, extract
from models import Snack, Batch, Pickup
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
        
        today_count = self.get_today_pickup_count(snack_id, person)
        if today_count + quantity > snack.daily_limit:
            return None, f'超出每日限额，今日已领取{today_count}个，限额{snack.daily_limit}个'
        
        valid_batches = self.session.query(Batch)\
            .filter(and_(
                Batch.snack_id == snack_id,
                Batch.remaining > 0,
                Batch.expiry_date >= date.today()
            ))\
            .order_by(Batch.expiry_date)\
            .all()
        
        if not valid_batches:
            return None, '无可用库存或库存已过期'
        
        total_available = sum(b.remaining for b in valid_batches)
        if total_available < quantity:
            return None, f'库存不足，剩余{total_available}个'
        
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
        
        self.session.commit()
        return pickups, None
    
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
    
    def get_stock_by_category(self):
        result = self.session.query(
            Snack.category,
            func.sum(Batch.remaining).label('total_stock')
        )\
        .join(Batch)\
        .filter(Batch.expiry_date >= date.today())\
        .group_by(Snack.category)\
        .all()
        
        return [{'category': r.category, 'total_stock': r.total_stock or 0} for r in result]
    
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
    
    def get_expiring_batches(self, days=7):
        today = date.today()
        expiry_threshold = today + relativedelta(days=days)
        
        batches = self.session.query(Batch)\
            .join(Snack)\
            .filter(and_(
                Batch.remaining > 0,
                Batch.expiry_date >= today,
                Batch.expiry_date <= expiry_threshold
            ))\
            .order_by(Batch.expiry_date)\
            .all()
        
        return [{
            'batch_id': b.id,
            'snack_name': b.snack.name,
            'category': b.snack.category,
            'remaining': b.remaining,
            'expiry_date': b.expiry_date.isoformat(),
            'days_until_expiry': (b.expiry_date - today).days
        } for b in batches]
    
    def get_replenishment_needs(self, threshold=10):
        result = self.session.query(
            Snack.id,
            Snack.name,
            Snack.category,
            func.sum(Batch.remaining).label('current_stock')
        )\
        .join(Batch)\
        .filter(Batch.expiry_date >= date.today())\
        .group_by(Snack.id, Snack.name, Snack.category)\
        .having(func.sum(Batch.remaining) < threshold)\
        .all()
        
        return [{
            'snack_id': r.id,
            'snack_name': r.name,
            'category': r.category,
            'current_stock': r.current_stock or 0,
            'suggested_replenish': max(0, threshold - (r.current_stock or 0))
        } for r in result]
    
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