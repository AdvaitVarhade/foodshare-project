from flask import Flask
from config import Config
from models import db
from flask_migrate import Migrate
import os

def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    # --- THIS IS THE CACHE-BUSTING FIX ---
    app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0
    # --------------------------------------

    # Initialize extensions
    db.init_app(app)
    Migrate(app, db)
    
    from routes import routes_bp 
    app.register_blueprint(routes_bp)

    return app