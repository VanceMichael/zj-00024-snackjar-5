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