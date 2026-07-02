from flask import Flask
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from models import Base
from routes import api

app = Flask(__name__)

DATABASE_URI = 'sqlite:///snack_inventory.db'
engine = create_engine(DATABASE_URI, connect_args={'check_same_thread': False})
Session = sessionmaker(bind=engine)
session = Session()

app.register_blueprint(api, url_prefix='/api')


def init_db():
    Base.metadata.create_all(engine)


if __name__ == '__main__':
    init_db()
    app.run(debug=True)