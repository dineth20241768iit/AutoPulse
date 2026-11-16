from flask import Flask, jsonify
from flask_cors import CORS
import config, db
from routes.api import api_bp

def create_app(test_config=None):
    app = Flask(__name__)
    app.config["DATABASE"] = config.DATABASE_PATH
    if test_config:
        app.config.update(test_config)
    CORS(app)
    app.teardown_appcontext(db.close_db)
    app.register_blueprint(api_bp, url_prefix="/api")

    @app.errorhandler(404)
    def not_found(error):
        return jsonify({"error": "That URL does not exist."}), 404

    return app

if __name__ == "__main__":
    create_app().run(debug=True)