"""
Admin analytics dashboard API endpoints.
Requires admin authentication (uses @admin_required decorator).
"""

import os
import logging
from functools import wraps
from flask import request, jsonify, session

from routes.auth import admin_required

def register_reporter_routes(app):
    """Register admin analytics dashboard API endpoints."""
    
    @app.route('/api/admin/analytics/overview', methods=['GET'])
    @admin_required
    def api_admin_analytics_overview():
        """Return overview KPIs for the analytics dashboard."""
        from methods.analytics_reporter import get_overview_kpis
        
        days = min(int(request.args.get('days', 30)), 365)
        result = get_overview_kpis(days=days)
        return jsonify(result), 200 if result.get('success') else 500
    
    @app.route('/api/admin/analytics/trending-files', methods=['GET'])
    @admin_required
    def api_admin_trending_files():
        """Return most viewed files."""
        from methods.analytics_reporter import get_trending_files
        
        days = min(int(request.args.get('days', 30)), 365)
        limit = min(int(request.args.get('limit', 20)), 100)
        result = get_trending_files(days=days, limit=limit)
        return jsonify(result), 200 if result.get('success') else 500
    
    @app.route('/api/admin/analytics/demographics', methods=['GET'])
    @admin_required
    def api_admin_demographics():
        """Return user demographics breakdown."""
        from methods.analytics_reporter import get_user_demographics
        
        days = min(int(request.args.get('days', 30)), 365)
        result = get_user_demographics(days=days)
        return jsonify(result), 200 if result.get('success') else 500
    
    @app.route('/api/admin/analytics/usage-patterns', methods=['GET'])
    @admin_required
    def api_admin_usage_patterns():
        """Return hourly/daily usage patterns."""
        from methods.analytics_reporter import get_usage_patterns
        
        days = min(int(request.args.get('days', 30)), 365)
        result = get_usage_patterns(days=days)
        return jsonify(result), 200 if result.get('success') else 500
    
    @app.route('/api/admin/analytics/traffic-sources', methods=['GET'])
    @admin_required
    def api_admin_traffic_sources():
        """Return top referrer URLs."""
        from methods.analytics_reporter import get_traffic_sources
        
        days = min(int(request.args.get('days', 30)), 365)
        limit = min(int(request.args.get('limit', 15)), 50)
        result = get_traffic_sources(days=days, limit=limit)
        return jsonify(result), 200 if result.get('success') else 500
    
    @app.route('/api/admin/analytics/devices', methods=['GET'])
    @admin_required
    def api_admin_devices():
        """Return device type distribution."""
        from methods.analytics_reporter import get_device_breakdown
        
        days = min(int(request.args.get('days', 30)), 365)
        result = get_device_breakdown(days=days)
        return jsonify(result), 200 if result.get('success') else 500
    
    @app.route('/api/admin/analytics/recent-activity', methods=['GET'])
    @admin_required
    def api_admin_recent_activity():
        """Return recent file view activity feed."""
        from methods.analytics_reporter import get_recent_activity
        
        limit = min(int(request.args.get('limit', 50)), 200)
        result = get_recent_activity(limit=limit)
        return jsonify(result), 200 if result.get('success') else 500

    @app.route('/api/admin/analytics/waiting-screen-views', methods=['GET'])
    @admin_required
    def api_admin_waiting_screen_views():
        """Return users, files, and timestamps for file waiting-screen visits."""
        from services.admin_service import get_waiting_screen_activity

        days = min(max(request.args.get('days', 30, type=int), 1), 90)
        limit = min(max(request.args.get('limit', 100, type=int), 1), 200)
        page = max(1, request.args.get('page', 1, type=int))
        result = get_waiting_screen_activity(days=days, limit=limit, page=page)
        return jsonify(result), 200 if result.get('success') else 500
    
    @app.route('/api/admin/analytics/trending-subjects', methods=['GET'])
    @admin_required
    def api_admin_trending_subjects():
        """Return most viewed subjects."""
        from methods.analytics_reporter import get_trending_subjects
        
        days = min(int(request.args.get('days', 30)), 365)
        limit = min(int(request.args.get('limit', 15)), 50)
        result = get_trending_subjects(days=days, limit=limit)
        return jsonify(result), 200 if result.get('success') else 500
    
    @app.route('/api/admin/analytics/errors', methods=['GET'])
    @admin_required
    def api_admin_errors():
        """Return recent errors."""
        from methods.analytics_reporter import get_error_summary
        
        days = min(int(request.args.get('days', 7)), 30)
        limit = min(int(request.args.get('limit', 20)), 100)
        result = get_error_summary(days=days, limit=limit)
        return jsonify(result), 200 if result.get('success') else 500
    
    @app.route('/api/admin/analytics/daily-views', methods=['GET'])
    @admin_required
    def api_admin_daily_views():
        """Return daily view counts for chart."""
        from methods.analytics_reporter import get_daily_views
        
        days = min(int(request.args.get('days', 30)), 365)
        result = get_daily_views(days=days)
        return jsonify(result), 200 if result.get('success') else 500

    @app.route('/api/admin/analytics/sentiment', methods=['GET'])
    @admin_required
    def api_admin_sentiment_analytics():
        """Return real-time content sentiment, likes, dislikes, and unmet demand."""
        from methods.analytics_reporter import get_content_sentiment_analysis
        
        days = min(int(request.args.get('days', 30)), 365)
        limit = min(int(request.args.get('limit', 20)), 100)
        result = get_content_sentiment_analysis(days=days, limit=limit)
        return jsonify(result), 200 if result.get('success') else 500
