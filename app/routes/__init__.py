"""Blueprint exports."""

from app.routes.analysis import analysis_bp
from app.routes.auth import auth_bp
from app.routes.dashboard import dashboard_bp
from app.routes.main import main_bp
from app.routes.resume import resume_bp
from app.routes.taxonomy import taxonomy_bp
from app.routes.tracker import tracker_bp

__all__ = [
    "main_bp",
    "auth_bp",
    "dashboard_bp",
    "resume_bp",
    "analysis_bp",
    "tracker_bp",
    "taxonomy_bp",
]
