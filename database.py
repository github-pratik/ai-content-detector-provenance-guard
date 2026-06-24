import os
import sqlite3
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(__file__), "provenance_guard.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def db_init():
    """Initializes the SQLite database and creates the submissions table if it doesn't exist."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS submissions (
            content_id TEXT PRIMARY KEY,
            creator_id TEXT NOT NULL,
            text TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            llm_score REAL,
            ttr_score REAL,
            variance_score REAL,
            combined_score REAL,
            attribution TEXT,
            label_text TEXT,
            status TEXT NOT NULL, -- 'classified', 'under_review', 'resolved_approved', 'resolved_rejected'
            appeal_reasoning TEXT,
            appeal_timestamp TEXT
        )
    """)
    conn.commit()
    conn.close()

def db_insert_submission(content_id, creator_id, text, llm_score, ttr_score, variance_score, combined_score, attribution, label_text):
    """Inserts a new classification record into the database."""
    conn = get_db_connection()
    cursor = conn.cursor()
    timestamp = datetime.utcnow().isoformat() + "Z"
    cursor.execute("""
        INSERT INTO submissions (
            content_id, creator_id, text, timestamp, llm_score, ttr_score, 
            variance_score, combined_score, attribution, label_text, status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'classified')
    """, (content_id, creator_id, text, timestamp, llm_score, ttr_score, variance_score, combined_score, attribution, label_text))
    conn.commit()
    conn.close()

def db_submit_appeal(content_id, creator_reasoning):
    """Updates the status and logs appeal details for a given submission content_id."""
    conn = get_db_connection()
    cursor = conn.cursor()
    # First, verify if the submission exists
    cursor.execute("SELECT content_id FROM submissions WHERE content_id = ?", (content_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        raise ValueError(f"Content ID '{content_id}' not found.")
        
    appeal_timestamp = datetime.utcnow().isoformat() + "Z"
    cursor.execute("""
        UPDATE submissions 
        SET status = 'under_review', 
            appeal_reasoning = ?, 
            appeal_timestamp = ?
        WHERE content_id = ?
    """, (creator_reasoning, appeal_timestamp, content_id))
    conn.commit()
    conn.close()

def db_resolve_appeal(content_id, action):
    """Resolves an appeal, updating status to resolved_approved or resolved_rejected."""
    conn = get_db_connection()
    cursor = conn.cursor()
    status = 'resolved_approved' if action == 'approve' else 'resolved_rejected'
    cursor.execute("""
        UPDATE submissions 
        SET status = ? 
        WHERE content_id = ?
    """, (status, content_id))
    conn.commit()
    conn.close()

def db_get_logs(limit=100):
    """Retrieves all submissions from the database (most recent first) formatted as a list of dicts."""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM submissions ORDER BY timestamp DESC LIMIT ?", (limit,))
    rows = cursor.fetchall()
    conn.close()
    
    logs = []
    for r in rows:
        logs.append({
            "content_id": r["content_id"],
            "creator_id": r["creator_id"],
            "text": r["text"],
            "timestamp": r["timestamp"],
            "llm_score": r["llm_score"],
            "ttr_score": r["ttr_score"],
            "variance_score": r["variance_score"],
            "combined_score": r["combined_score"],
            "attribution": r["attribution"],
            "label_text": r["label_text"],
            "status": r["status"],
            "appeal_reasoning": r["appeal_reasoning"],
            "appeal_timestamp": r["appeal_timestamp"]
        })
    return logs

def db_get_metrics():
    """Computes aggregated metrics for the dashboard."""
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Total submissions
    cursor.execute("SELECT COUNT(*) FROM submissions")
    total = cursor.fetchone()[0]
    
    if total == 0:
        conn.close()
        return {
            "total_submissions": 0,
            "appeal_rate": 0.0,
            "avg_confidence": 0.0,
            "count_ai": 0,
            "count_human": 0,
            "count_uncertain": 0,
            "recent_submissions": [],
            "active_appeals": []
        }
        
    # Appeal count
    cursor.execute("SELECT COUNT(*) FROM submissions WHERE status = 'under_review' OR status LIKE 'resolved_%'")
    appeals = cursor.fetchone()[0]
    appeal_rate = round((appeals / total) * 100, 1)
    
    # Average combined confidence (distance from uncertainty, or raw average score)
    # The confidence score itself is our combined score. Let's return the average combined score.
    cursor.execute("SELECT AVG(combined_score) FROM submissions")
    avg_confidence = round(cursor.fetchone()[0] or 0.0, 3)
    
    # Count by attribution categories
    cursor.execute("SELECT COUNT(*) FROM submissions WHERE attribution = 'likely_ai'")
    count_ai = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM submissions WHERE attribution = 'likely_human'")
    count_human = cursor.fetchone()[0]
    
    cursor.execute("SELECT COUNT(*) FROM submissions WHERE attribution = 'uncertain'")
    count_uncertain = cursor.fetchone()[0]
    
    # Recent submissions (limit 5)
    cursor.execute("SELECT * FROM submissions ORDER BY timestamp DESC LIMIT 5")
    recent_rows = cursor.fetchall()
    recent = []
    for r in recent_rows:
        recent.append(dict(r))
        
    # Active appeals under review (all of them)
    cursor.execute("SELECT * FROM submissions WHERE status = 'under_review' ORDER BY appeal_timestamp DESC")
    appeal_rows = cursor.fetchall()
    active_appeals = []
    for r in appeal_rows:
        active_appeals.append(dict(r))
        
    conn.close()
    
    return {
        "total_submissions": total,
        "appeal_rate": appeal_rate,
        "avg_confidence": avg_confidence,
        "count_ai": count_ai,
        "count_human": count_human,
        "count_uncertain": count_uncertain,
        "recent_submissions": recent,
        "active_appeals": active_appeals
    }
