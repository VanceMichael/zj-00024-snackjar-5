from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Date, DateTime, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship

Base = declarative_base()


class Snack(Base):
    __tablename__ = 'snacks'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    category = Column(String(50), nullable=False)
    daily_limit = Column(Integer, default=3)
    created_at = Column(DateTime, default=datetime.now)
    
    batches = relationship('Batch', back_populates='snack')
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'category': self.category,
            'daily_limit': self.daily_limit,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class Batch(Base):
    __tablename__ = 'batches'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    snack_id = Column(Integer, ForeignKey('snacks.id'), nullable=False)
    quantity = Column(Integer, nullable=False)
    remaining = Column(Integer, nullable=False)
    source = Column(String(100))
    expiry_date = Column(Date, nullable=False)
    notes = Column(String(500))
    created_at = Column(DateTime, default=datetime.now)
    
    snack = relationship('Snack', back_populates='batches')
    pickups = relationship('Pickup', back_populates='batch')
    
    def to_dict(self):
        return {
            'id': self.id,
            'snack_id': self.snack_id,
            'snack_name': self.snack.name if self.snack else None,
            'quantity': self.quantity,
            'remaining': self.remaining,
            'source': self.source,
            'expiry_date': self.expiry_date.isoformat() if self.expiry_date else None,
            'notes': self.notes,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class Pickup(Base):
    __tablename__ = 'pickups'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    batch_id = Column(Integer, ForeignKey('batches.id'), nullable=False)
    person = Column(String(50), nullable=False)
    quantity = Column(Integer, nullable=False)
    picked_at = Column(DateTime, default=datetime.now)
    
    batch = relationship('Batch', back_populates='pickups')
    
    def to_dict(self):
        return {
            'id': self.id,
            'batch_id': self.batch_id,
            'snack_id': self.batch.snack_id if self.batch else None,
            'snack_name': self.batch.snack.name if self.batch and self.batch.snack else None,
            'person': self.person,
            'quantity': self.quantity,
            'picked_at': self.picked_at.isoformat() if self.picked_at else None
        }


class Activity(Base):
    __tablename__ = 'activities'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)
    status = Column(String(20), default='pending')
    notes = Column(String(500))
    created_at = Column(DateTime, default=datetime.now)
    
    items = relationship('ActivityItem', back_populates='activity')
    participants = relationship('ActivityParticipant', back_populates='activity')
    pickups = relationship('ActivityPickup', back_populates='activity')
    
    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'start_time': self.start_time.isoformat() if self.start_time else None,
            'end_time': self.end_time.isoformat() if self.end_time else None,
            'status': self.status,
            'notes': self.notes,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class ActivityItem(Base):
    __tablename__ = 'activity_items'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    activity_id = Column(Integer, ForeignKey('activities.id'), nullable=False)
    snack_id = Column(Integer, ForeignKey('snacks.id'), nullable=False)
    batch_id = Column(Integer, ForeignKey('batches.id'), nullable=False)
    allocated_quantity = Column(Integer, nullable=False)
    remaining = Column(Integer, nullable=False)
    activity_limit = Column(Integer, default=1)
    
    activity = relationship('Activity', back_populates='items')
    snack = relationship('Snack')
    batch = relationship('Batch')
    pickups = relationship('ActivityPickup', back_populates='activity_item')
    
    def to_dict(self):
        return {
            'id': self.id,
            'activity_id': self.activity_id,
            'snack_id': self.snack_id,
            'snack_name': self.snack.name if self.snack else None,
            'batch_id': self.batch_id,
            'allocated_quantity': self.allocated_quantity,
            'remaining': self.remaining,
            'activity_limit': self.activity_limit,
            'consumed': self.allocated_quantity - self.remaining
        }


class ActivityParticipant(Base):
    __tablename__ = 'activity_participants'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    activity_id = Column(Integer, ForeignKey('activities.id'), nullable=False)
    person = Column(String(50), nullable=False)
    
    activity = relationship('Activity', back_populates='participants')
    
    def to_dict(self):
        return {
            'id': self.id,
            'activity_id': self.activity_id,
            'person': self.person
        }


class ActivityPickup(Base):
    __tablename__ = 'activity_pickups'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    activity_id = Column(Integer, ForeignKey('activities.id'), nullable=False)
    activity_item_id = Column(Integer, ForeignKey('activity_items.id'), nullable=False)
    person = Column(String(50), nullable=False)
    quantity = Column(Integer, nullable=False)
    picked_at = Column(DateTime, default=datetime.now)
    
    activity = relationship('Activity', back_populates='pickups')
    activity_item = relationship('ActivityItem', back_populates='pickups')
    
    def to_dict(self):
        return {
            'id': self.id,
            'activity_id': self.activity_id,
            'activity_item_id': self.activity_item_id,
            'snack_id': self.activity_item.snack_id if self.activity_item else None,
            'snack_name': self.activity_item.snack.name if self.activity_item and self.activity_item.snack else None,
            'person': self.person,
            'quantity': self.quantity,
            'picked_at': self.picked_at.isoformat() if self.picked_at else None
        }