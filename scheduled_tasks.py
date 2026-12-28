"""
Scheduled Tasks Module
Background task scheduler for periodic jobs like upload notifications.
Uses APScheduler to run tasks at regular intervals.
"""

import logging
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
import atexit

logging.basicConfig(level=logging.INFO)

# Global scheduler instance and cross-process leader lock
scheduler = None
_SCHEDULER_LOCK_FH = None


def _acquire_scheduler_lock() -> bool:
    """Ensure only one OS process per host runs the APScheduler instance."""
    global _SCHEDULER_LOCK_FH
    if _SCHEDULER_LOCK_FH is not None:
        return True
    import os
    import tempfile
    lock_path = os.path.join(tempfile.gettempdir(), 'abhihub_scheduler.lock')
    try:
        fh = open(lock_path, 'a+')
        if os.name == 'nt':
            import msvcrt
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        _SCHEDULER_LOCK_FH = fh
        return True
    except Exception:
        try:
            fh.close()
        except Exception:
            pass
        return False


def _release_scheduler_lock() -> None:
    global _SCHEDULER_LOCK_FH
    if _SCHEDULER_LOCK_FH is None:
        return
    import os
    try:
        if os.name == 'nt':
            import msvcrt
            _SCHEDULER_LOCK_FH.seek(0)
            msvcrt.locking(_SCHEDULER_LOCK_FH.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(_SCHEDULER_LOCK_FH.fileno(), fcntl.LOCK_UN)
    except Exception:
        pass
    try:
        _SCHEDULER_LOCK_FH.close()
    except Exception:
        pass
    _SCHEDULER_LOCK_FH = None


def init_scheduler(app=None):
    """
    Initialize the background scheduler for periodic tasks.
    
    Args:
        app: Flask app instance (optional, for logging context)
    
    Returns:
        BackgroundScheduler instance
    """
    global scheduler
    import os
    if (app and getattr(app, 'debug', False) and os.environ.get('WERKZEUG_RUN_MAIN') != 'true') or (os.environ.get('FLASK_DEBUG') == '1' and os.environ.get('WERKZEUG_RUN_MAIN') != 'true'):
        logging.info('Skipping scheduler initialization in Werkzeug monitor process')
        return None
    if os.environ.get('DISABLE_BACKGROUND_SCHEDULER', '').lower() in ('true', '1', 'yes'):
        logging.info('Background scheduler explicitly disabled by environment variable')
        return None
    if os.environ.get('ENABLE_SCHEDULER', 'true').lower() in ('false', '0', 'no'):
        logging.info('Background scheduler disabled (ENABLE_SCHEDULER=false)')
        return None
    
    if scheduler is not None:
        logging.warning("Scheduler already initialized")
        return scheduler

    if not _acquire_scheduler_lock():
        logging.info("Skipping scheduler initialization: another worker already holds the scheduler lock")
        return None
    
    logging.info("Initializing background task scheduler...")
    
    # Create scheduler
    scheduler = BackgroundScheduler(daemon=True)
    
    # Add jobs
    setup_jobs(scheduler)
    
    # Start the scheduler
    scheduler.start()
    logging.info("✅ Background scheduler started successfully")
    
    # Shut down the scheduler when app exits
    atexit.register(lambda: shutdown_scheduler())
    
    return scheduler


def setup_jobs(scheduler):
    """
    Set up essential low-frequency reconciliation & maintenance jobs.
    High-frequency polling jobs (search_indexer, upload_notifications, search_trie_rebuilder,
    auto_unblock_users, auto_expire_promotions) have been migrated to event-driven execution.
    """
    from methods.analytics_analyzer import analyze_search_metrics

    # Job 1: Outbox reconciler for failed/retryable events after worker restarts (every 15 minutes)
    def _reconcile_outbox():
        try:
            from methods.event_queue import consume_outbox_batch
            stats = consume_outbox_batch(limit=50)
            if stats.get('processed', 0) > 0:
                logging.info(f"[OUTBOX] Reconciled batch: {stats}")
        except Exception as e:
            logging.error(f"[OUTBOX] Reconciler error: {e}")

    scheduler.add_job(
        func=_reconcile_outbox,
        trigger=IntervalTrigger(minutes=15),
        id='outbox_reconciler',
        name='Reconcile pending/failed outbox events',
        replace_existing=True
    )
    logging.info("📅 Scheduled job: Outbox Reconciler (every 15 minutes)")

    def _run_due_followups():
        try:
            from services.followup_service import process_due_followups
            stats = process_due_followups(limit=50)
            if stats.get('sent', 0) > 0 or stats.get('completed', 0) > 0:
                logging.info(f"[FOLLOWUP] Processed due follow-ups: {stats}")
        except Exception as e:
            logging.error(f"[FOLLOWUP] Dispatcher error: {e}")

    def _run_followup_reconciliation():
        try:
            from services.followup_service import reconcile_pending_tasks
            stats = reconcile_pending_tasks(limit=200)
            if stats.get('completed', 0) > 0 or stats.get('expired', 0) > 0:
                logging.info(f"[FOLLOWUP] Reconciled pending tasks: {stats}")
        except Exception as e:
            logging.error(f"[FOLLOWUP] Reconciliation error: {e}")

    scheduler.add_job(
        func=_run_due_followups,
        trigger=IntervalTrigger(minutes=5),
        id='followup_dispatcher',
        name='Process due pending-work follow-ups',
        replace_existing=True
    )
    scheduler.add_job(
        func=_run_followup_reconciliation,
        trigger=IntervalTrigger(hours=12),
        id='followup_reconciler',
        name='Reconcile completed or expired pending tasks',
        replace_existing=True
    )
    logging.info("📅 Scheduled jobs: Follow-Up Dispatcher (5m) & Reconciler (12h)")

    def _run_usage_nudges():
        try:
            from services.notification_nudges import run_usage_nudges
            stats = run_usage_nudges()
            if stats.get('streaks', 0) > 0 or stats.get('comebacks', 0) > 0:
                logging.info(f"[NOTIF_NUDGES] Dispatched: {stats}")
        except Exception as e:
            logging.error(f"[NOTIF_NUDGES] Scheduler error: {e}")

    scheduler.add_job(
        func=_run_usage_nudges,
        trigger=IntervalTrigger(hours=6),
        id='notification_usage_nudges',
        name='Usage-based study streaks and comeback nudges',
        replace_existing=True
    )
    logging.info("📅 Scheduled job: Usage Nudges (every 6 hours)")

    # Job 2: Analytics Analyzer every 24 hours
    scheduler.add_job(
        func=analyze_search_metrics,
        trigger=IntervalTrigger(hours=24),
        id='analytics_analyzer',
        name='Search Analytics Analyzer',
        replace_existing=True
    )
    logging.info("📅 Scheduled job: Analytics Analyzer (every 24 hours)")

    # Job 3: Nightly rolling-score recalculation (AbhiHub Score, CCR, access level)
    def _recalc_scores():
        from methods.scoring_engine import recalculate_user_scores
        result = recalculate_user_scores()
        logging.info(f"[SCORING] nightly score recalc: {result}")

    scheduler.add_job(
        func=_recalc_scores,
        trigger=IntervalTrigger(hours=24),
        id='score_recalculator',
        name='Nightly user score recalculation',
        replace_existing=True
    )
    logging.info("📅 Scheduled job: Score Recalculator (every 24 hours)")

    # Job 4: Reconcile 30-day mature wallet earnings + auto-payout trigger
    def _reconcile_wallets():
        try:
            from methods.wallet_service import unlock_eligible_entries
            unlocked = unlock_eligible_entries()
            logging.info(f"[WALLET] Daily unlock completed: {unlocked} entries matured")
        except Exception as e:
            logging.error(f"[WALLET] Daily unlock error: {e}")
            return

        # After unlock: trigger auto-payout for any creator now eligible (balance >= ₹10, KYC verified)
        try:
            from methods.payment_engine import engine
            from methods.supabase_helper import init_supabase_admin
            db = init_supabase_admin()
            if db:
                rows = db.table('creator_wallets') \
                    .select('user_id, withdrawable_balance') \
                    .gte('withdrawable_balance', 10.0) \
                    .execute()
                creator_ids = [r['user_id'] for r in (rows.data or []) if r.get('withdrawable_balance', 0) >= 10.0]
                triggered = 0
                for cid in creator_ids:
                    if engine.auto_request_payout(cid):
                        triggered += 1
                logging.info(f"[WALLET] Auto-payout triggered for {triggered}/{len(creator_ids)} eligible creators")
        except Exception as e:
            logging.error(f"[WALLET] Auto-payout trigger error: {e}")

    scheduler.add_job(
        func=_reconcile_wallets,
        trigger=IntervalTrigger(hours=24),
        id='wallet_unlock_reconciler',
        name='Daily wallet 30-day maturity unlock',
        replace_existing=True
    )
    logging.info("📅 Scheduled job: Wallet Maturity Unlocker (every 24 hours)")

    # Job 5: Hourly Tarika model catalog sync
    def _sync_model_catalog():
        try:
            import asyncio
            from services.catalog_sync import sync_all
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                count = loop.run_until_complete(sync_all())
                logging.info(f"[CATALOG] Model catalog sync completed: {count} verified models")
            finally:
                loop.close()
        except Exception as e:
            logging.error(f"[CATALOG] Model catalog sync error: {e}")

    scheduler.add_job(
        func=_sync_model_catalog,
        trigger=IntervalTrigger(hours=1),
        id='tarika_catalog_sync',
        name='Tarika AI model catalog sync',
        replace_existing=True
    )
    logging.info("📅 Scheduled job: Tarika Catalog Sync (every 1 hour)")

    # Job 6: Purge user activity events older than 90 days (daily)
    def _run_purge_activity_events():
        try:
            from services.admin_service import purge_old_user_activity_events
            purged = purge_old_user_activity_events(days=90)
            if purged > 0:
                logging.info(f"[ADMIN_SCHEDULER] Purged {purged} user activity events older than 90 days.")
        except Exception as e:
            logging.error(f"[ADMIN_SCHEDULER] Purge activity events error: {e}")

    scheduler.add_job(
        func=_run_purge_activity_events,
        trigger=IntervalTrigger(hours=24),
        id='purge_user_activity_events_90d',
        name='Purge user activity events older than 90 days',
        replace_existing=True
    )
    logging.info("📅 Scheduled job: Purge old user activity events (daily)")

    # Job 7: Exam countdown reminders at 14, 7, and 3 days (daily)
    def _run_exam_countdown_reminders():
        try:
            from services.recommendation_service import dispatch_exam_countdown_reminders
            res = dispatch_exam_countdown_reminders()
            logging.info(f"[EXAM_SCHEDULER] Exam countdown scan complete: {res.get('notifications_sent', 0)} notifications sent.")
        except Exception as e:
            logging.error(f"[EXAM_SCHEDULER] Exam reminder error: {e}")

    scheduler.add_job(
        func=_run_exam_countdown_reminders,
        trigger=IntervalTrigger(hours=24),
        id='exam_countdown_reminders_daily',
        name='Exam countdown reminders at 14, 7, and 3 days',
        replace_existing=True
    )
    logging.info("📅 Scheduled job: Exam countdown reminders (daily)")

    # Job 8: Recompute paid recommendations for recently active students (daily)
    def _run_paid_recommendations_nightly():
        try:
            from services.paid_recommender import recompute_active_users_paid_recommendations
            count = recompute_active_users_paid_recommendations(days=30)
            logging.info(f"[PAID_REC] Nightly recompute complete: {count} users updated.")
        except Exception as e:
            logging.error(f"[PAID_REC] Nightly recompute error: {e}")

    scheduler.add_job(
        func=_run_paid_recommendations_nightly,
        trigger=IntervalTrigger(hours=24),
        id='paid_recommendations_nightly',
        name='Recompute paid file recommendations for active students',
        replace_existing=True
    )
    logging.info("📅 Scheduled job: Paid recommendations recompute (daily)")


def shutdown_scheduler():
    """
    Gracefully shut down the scheduler.
    """
    global scheduler
    
    if scheduler is not None:
        logging.info("Shutting down background scheduler...")
        scheduler.shutdown()
        scheduler = None
        _release_scheduler_lock()
        logging.info("✅ Scheduler shut down successfully")


def get_scheduler():
    """
    Get the global scheduler instance.
    
    Returns:
        BackgroundScheduler instance or None
    """
    return scheduler


# CLI function for manual execution (can be called from Heroku Scheduler)
def run_upload_notifications_task():
    """
    Standalone function for running upload notifications.
    Can be called from Heroku Scheduler or Flask CLI.
    """
    from methods.upload_notifier import process_upload_notifications
    
    logging.info("Running upload notifications task (manual/scheduled execution)")
    result = process_upload_notifications()
    logging.info(f"Task complete: {result}")
    return result


if __name__ == '__main__':
    # For testing: run the task immediately
    run_upload_notifications_task()
