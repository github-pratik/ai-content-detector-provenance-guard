import os
import uuid
from flask import Flask, request, jsonify, render_template, redirect, url_for
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from dotenv import load_dotenv

from database import (
    db_init, 
    db_insert_submission, 
    db_submit_appeal, 
    db_resolve_appeal, 
    db_get_logs, 
    db_get_metrics
)
from pipeline import run_pipeline

load_dotenv()

app = Flask(__name__)

# Configure Flask-Limiter with in-memory storage
limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri="memory://",
)

# Initialize database schema on startup
db_init()

@app.errorhandler(429)
def ratelimit_handler(e):
    """Custom JSON error handler for rate limit violations."""
    return jsonify({
        "error": "ratelimit_exceeded",
        "message": f"Rate limit exceeded: {e.description}"
    }), 429

@app.route("/submit", methods=["POST"])
@limiter.limit("10 per minute; 100 per day")
def submit():
    """
    Submits a piece of text for classification.
    Exposes a rate limit of 10 requests/minute and 100/day.
    """
    if not request.is_json:
        return jsonify({"error": "invalid_format", "message": "Request body must be JSON"}), 400
        
    data = request.get_json()
    text = data.get("text", "").strip()
    creator_id = data.get("creator_id", "").strip()
    
    if not text:
        return jsonify({"error": "missing_field", "message": "Field 'text' is required and cannot be empty"}), 400
    if not creator_id:
        return jsonify({"error": "missing_field", "message": "Field 'creator_id' is required"}), 400

    # Run the multi-signal detection ensemble pipeline
    combined_score, attribution, label_text, details = run_pipeline(text)
    
    # Generate unique UUID content_id
    content_id = str(uuid.uuid4())
    
    # Store submission in the SQLite database
    db_insert_submission(
        content_id=content_id,
        creator_id=creator_id,
        text=text,
        llm_score=details["llm_score"],
        ttr_score=details["ttr_score"],
        variance_score=details["variance_score"],
        combined_score=combined_score,
        attribution=attribution,
        label_text=label_text
    )
    
    return jsonify({
        "content_id": content_id,
        "attribution": attribution,
        "confidence": combined_score,
        "label": label_text,
        "status": "classified",
        "details": details  # Includes individual signal scores for complete context
    }), 200

@app.route("/appeal", methods=["POST"])
@limiter.limit("5 per minute")
def appeal():
    """
    Submits an appeal to contest a classification result.
    """
    if not request.is_json:
        return jsonify({"error": "invalid_format", "message": "Request body must be JSON"}), 400
        
    data = request.get_json()
    content_id = data.get("content_id", "").strip()
    creator_reasoning = data.get("creator_reasoning", "").strip()
    
    if not content_id:
        return jsonify({"error": "missing_field", "message": "Field 'content_id' is required"}), 400
    if not creator_reasoning:
        return jsonify({"error": "missing_field", "message": "Field 'creator_reasoning' is required and cannot be empty"}), 400
        
    try:
        db_submit_appeal(content_id, creator_reasoning)
        return jsonify({
            "status": "success",
            "message": "Appeal received successfully. Content status updated to under review.",
            "content_id": content_id
        }), 200
    except ValueError as e:
        return jsonify({"error": "not_found", "message": str(e)}), 404
    except Exception as e:
        return jsonify({"error": "server_error", "message": str(e)}), 500

@app.route("/appeal/resolve", methods=["POST"])
def resolve_appeal():
    """
    Internal endpoint to resolve an appeal (Approve / Reject).
    Updates status in database to resolved_approved or resolved_rejected.
    """
    if not request.is_json:
        # Check if form submission from dashboard
        content_id = request.form.get("content_id")
        action = request.form.get("action")
        if content_id and action:
            db_resolve_appeal(content_id, action)
            return redirect(url_for("dashboard"))
        return jsonify({"error": "invalid_format", "message": "Request must be JSON or Form"}), 400
        
    data = request.get_json()
    content_id = data.get("content_id", "").strip()
    action = data.get("action", "").strip() # 'approve' or 'reject'
    
    if not content_id:
        return jsonify({"error": "missing_field", "message": "Field 'content_id' is required"}), 400
    if action not in ["approve", "reject"]:
        return jsonify({"error": "invalid_field", "message": "Action must be either 'approve' or 'reject'"}), 400
        
    try:
        db_resolve_appeal(content_id, action)
        return jsonify({
            "status": "success",
            "message": f"Appeal has been resolved with action: {action}.",
            "content_id": content_id
        }), 200
    except Exception as e:
        return jsonify({"error": "server_error", "message": str(e)}), 500

@app.route("/log", methods=["GET"])
def get_log():
    """
    Retrieves the complete history of audit logs.
    """
    logs = db_get_logs()
    return jsonify({"entries": logs}), 200

@app.route("/dashboard", methods=["GET"])
def dashboard():
    """
    Renders a premium visual admin dashboard of classification metrics,
    system usage, and the review queue.
    """
    metrics = db_get_metrics()
    return render_template("dashboard.html", metrics=metrics)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5003))
    app.run(host="0.0.0.0", port=port, debug=True)
