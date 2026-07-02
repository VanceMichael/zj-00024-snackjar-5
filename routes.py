from flask import Blueprint, jsonify, request
from services import SnackService, BatchService, PickupService, StatisticsService
from datetime import datetime

api = Blueprint('api', __name__)


@api.route('/snacks', methods=['GET'])
def get_snacks():
    from app import session
    service = SnackService(session)
    snacks = service.get_all_snacks()
    return jsonify([s.to_dict() for s in snacks])


@api.route('/snacks', methods=['POST'])
def add_snack():
    from app import session
    data = request.get_json()
    service = SnackService(session)
    snack = service.add_snack(
        name=data['name'],
        category=data['category'],
        daily_limit=data.get('daily_limit', 3)
    )
    return jsonify(snack.to_dict()), 201


@api.route('/snacks/<int:snack_id>', methods=['GET'])
def get_snack(snack_id):
    from app import session
    service = SnackService(session)
    snack = service.get_snack(snack_id)
    if not snack:
        return jsonify({'error': '零食不存在'}), 404
    return jsonify(snack.to_dict())


@api.route('/batches', methods=['GET'])
def get_batches():
    from app import session
    from models import Batch
    service = BatchService(session)
    snack_id = request.args.get('snack_id', type=int)
    if snack_id:
        batches = service.get_batches_by_snack(snack_id)
    else:
        batches = session.query(Batch).all()
    return jsonify([b.to_dict() for b in batches])


@api.route('/batches', methods=['POST'])
def stock_in():
    from app import session
    data = request.get_json()
    service = BatchService(session)
    
    expiry_date = datetime.strptime(data['expiry_date'], '%Y-%m-%d').date()
    
    batch, error = service.stock_in(
        snack_id=data['snack_id'],
        quantity=data['quantity'],
        source=data.get('source', ''),
        expiry_date=expiry_date,
        notes=data.get('notes', '')
    )
    
    if error:
        return jsonify({'error': error}), 400
    
    return jsonify(batch.to_dict()), 201


@api.route('/pickups', methods=['GET'])
def get_pickups():
    from app import session
    service = PickupService(session)
    snack_id = request.args.get('snack_id', type=int)
    person = request.args.get('person')
    start_date = request.args.get('start_date')
    end_date = request.args.get('end_date')
    
    if start_date:
        start_date = datetime.strptime(start_date, '%Y-%m-%d')
    if end_date:
        end_date = datetime.strptime(end_date, '%Y-%m-%d')
    
    pickups = service.get_pickups(
        snack_id=snack_id,
        person=person,
        start_date=start_date,
        end_date=end_date
    )
    
    return jsonify([p.to_dict() for p in pickups])


@api.route('/pickups', methods=['POST'])
def pick_up():
    from app import session
    data = request.get_json()
    service = PickupService(session)
    
    pickups, error = service.pick_up(
        snack_id=data['snack_id'],
        person=data['person'],
        quantity=data['quantity']
    )
    
    if error:
        return jsonify({'error': error}), 400
    
    return jsonify([p.to_dict() for p in pickups]), 201


@api.route('/statistics/stock-by-category', methods=['GET'])
def get_stock_by_category():
    from app import session
    service = StatisticsService(session)
    result = service.get_stock_by_category()
    return jsonify(result)


@api.route('/statistics/pickup-by-person', methods=['GET'])
def get_pickup_by_person():
    from app import session
    service = StatisticsService(session)
    days = request.args.get('days', 30, type=int)
    result = service.get_pickup_by_person(days=days)
    return jsonify(result)


@api.route('/statistics/expiring-batches', methods=['GET'])
def get_expiring_batches():
    from app import session
    service = StatisticsService(session)
    days = request.args.get('days', 7, type=int)
    result = service.get_expiring_batches(days=days)
    return jsonify(result)


@api.route('/statistics/replenishment-needs', methods=['GET'])
def get_replenishment_needs():
    from app import session
    service = StatisticsService(session)
    threshold = request.args.get('threshold', 10, type=int)
    result = service.get_replenishment_needs(threshold=threshold)
    return jsonify(result)


@api.route('/statistics/snack-stock/<int:snack_id>', methods=['GET'])
def get_snack_stock_detail(snack_id):
    from app import session
    service = StatisticsService(session)
    result = service.get_snack_stock_detail(snack_id)
    return jsonify(result)