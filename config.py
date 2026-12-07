
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Folder Paths
UPLOADS_DIR = os.path.join(BASE_DIR, "uploads")
RESULTS_DIR = os.path.join(BASE_DIR, "results")
REPORTS_DIR = os.path.join(BASE_DIR, "reports")
DB_DIR = os.path.join(BASE_DIR, "database")


def get_data_dir():
    """Get user data directory for SmartFind AI, creating it if needed."""
    if sys.platform == "win32":
        data_dir = os.path.join(
            os.environ.get("APPDATA", ""), "SmartFindAI"
        )
    else:
        data_dir = os.path.join(
            os.path.expanduser("~"), ".smartfind"
        )

    os.makedirs(data_dir, exist_ok=True)
    return data_dir


# Authentication Configuration
ALLOWED_EMAIL_DOMAIN = ""
ROLL_MIN = 100
ROLL_MAX = 200

# AI Detection & Tracking
PERSON_CONF = 0.30
TRACKER_CONFIG = "bytetrack.yaml"

# Face Matching Threshold
FACE_MATCH_THRESHOLD = 0.15

# Blur Detection
BLUR_THRESHOLD = 100.0

# Image Enhancement
ENABLE_SHARPEN = False

# Auto-create necessary empty folders
for folder in [UPLOADS_DIR, RESULTS_DIR, REPORTS_DIR, DB_DIR]:
    os.makedirs(folder, exist_ok=True)
