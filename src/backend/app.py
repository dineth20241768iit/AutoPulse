from flask import Flask, jsonify
from flask_cors import CORS

app = Flask(__name__)
CORS(app)


@app.get("/api/health")
def health():
    return jsonify({"status": "ok"})


@app.errorhandler(404)
def not_found(error):
    return jsonify({"error": "That URL does not exist."}), 404


if __name__ == "__main__":
    app.run(debug=True)