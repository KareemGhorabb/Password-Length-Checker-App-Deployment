"""Route handlers for retrieving aggregated password strength statistics."""

import logging
from datetime import timedelta

from flask import Blueprint, jsonify, request
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from database import get_session, get_today_utc
from models import DailyStrengthStat
from routes.auth import require_admin

logger = logging.getLogger(__name__)

statistics_bp = Blueprint("statistics", __name__, url_prefix="/api")


@statistics_bp.route("/stats", methods=["GET"])
@require_admin
def get_stats():
    """Return overall totals and daily statistics for the dashboard."""
    try:
        with get_session() as session:
            totals_row = session.execute(
                select(
                    func.coalesce(func.sum(DailyStrengthStat.weak_count), 0),
                    func.coalesce(func.sum(DailyStrengthStat.medium_count), 0),
                    func.coalesce(func.sum(DailyStrengthStat.strong_count), 0),
                )
            ).one()

            weak_total = int(totals_row[0])
            medium_total = int(totals_row[1])
            strong_total = int(totals_row[2])

            daily_rows = (
                session.execute(
                    select(DailyStrengthStat).order_by(
                        DailyStrengthStat.stat_date.desc()
                    )
                )
                .scalars()
                .all()
            )
            daily_records = [row.to_dict() for row in daily_rows]
    except SQLAlchemyError as exc:
        logger.error("Failed to query statistics: %s", type(exc).__name__)
        return jsonify({"error": "Database error while loading statistics."}), 500
    except RuntimeError as exc:
        logger.error("Configuration error while loading statistics: %s", exc)
        return jsonify({"error": "Server database configuration error."}), 500

    return jsonify(
        {
            "totals": {
                "total_checks": weak_total + medium_total + strong_total,
                "weak_count": weak_total,
                "medium_count": medium_total,
                "strong_count": strong_total,
            },
            "daily": daily_records,
        }
    )


@statistics_bp.route("/stats/daily", methods=["GET"])
@require_admin
def get_daily_stats():
    """Return daily statistics ordered chronologically for chart rendering.

    Optional query parameter:
        days (int): Number of recent days to include (1-365, default 30).
    """
    days_param = request.args.get("days", default="30")
    try:
        days = int(days_param)
    except ValueError:
        return jsonify({"error": "'days' query parameter must be an integer."}), 400

    if days < 1 or days > 365:
        return jsonify({"error": "'days' must be between 1 and 365."}), 400

    cutoff_date = get_today_utc() - timedelta(days=days - 1)

    try:
        with get_session() as session:
            rows = (
                session.execute(
                    select(DailyStrengthStat)
                    .where(DailyStrengthStat.stat_date >= cutoff_date)
                    .order_by(DailyStrengthStat.stat_date.asc())
                )
                .scalars()
                .all()
            )
            records = [row.to_dict() for row in rows]
    except SQLAlchemyError as exc:
        logger.error("Failed to query daily statistics: %s", type(exc).__name__)
        return jsonify({"error": "Database error while loading daily statistics."}), 500
    except RuntimeError as exc:
        logger.error("Configuration error while loading daily statistics: %s", exc)
        return jsonify({"error": "Server database configuration error."}), 500

    return jsonify(
        {
            "days": days,
            "labels": [record["stat_date"] for record in records],
            "series": {
                "weak": [record["weak_count"] for record in records],
                "medium": [record["medium_count"] for record in records],
                "strong": [record["strong_count"] for record in records],
                "total": [record["total_checks"] for record in records],
            },
            "records": records,
        }
    )
