"""Request counters for the /admin command. Message texts are never stored."""
import logging
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

logger = logging.getLogger(__name__)

DB_PATH = os.getenv('STATS_DB', os.path.join('data', 'stats.db'))
OUTCOMES = {
    'found': 'Найдено',
    'not_found': 'Не найдено',
    'not_address': 'Не только адрес',
    'limit': 'Лимит исчерпан',
    'error': 'Ошибка',
}


def _connect():
    os.makedirs(os.path.dirname(DB_PATH) or '.', exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=2)
    db.execute("CREATE TABLE IF NOT EXISTS requests "
               "(at TEXT NOT NULL, user_id INTEGER NOT NULL, lang TEXT NOT NULL, outcome TEXT NOT NULL)")
    return db


def _stamp(moment):
    return moment.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')


def record(user_id, lang, outcome):
    """Count one request. A failure here must never cost the user their answer."""
    try:
        with closing(_connect()) as db, db:
            db.execute("INSERT INTO requests VALUES (?, ?, ?, ?)",
                       (_stamp(datetime.now(timezone.utc)), user_id, lang, outcome))
    except (sqlite3.Error, OSError) as e:
        logger.warning("Request not counted: %s", e)


def _breakdown(rows, names=None):
    return ", ".join(f"{(names or {}).get(key, key)}: {count}" for key, count in rows)


def report(user_id=None):
    """Text for the admin: everyone, or a single user."""
    where, args = ("WHERE user_id = ?", (user_id,)) if user_id is not None else ("WHERE 1", ())
    now = datetime.now(timezone.utc)
    with closing(_connect()) as db:
        total, users, found, first, last = db.execute(
            f"SELECT COUNT(*), COUNT(DISTINCT user_id), SUM(outcome = 'found'), MIN(at), MAX(at) FROM requests {where}",
            args).fetchone()
        title = f"📊 Пользователь {user_id}" if user_id is not None else "📊 Статистика бота"
        if not total:
            return f"{title}\n\nЗапросов пока нет."
        lines = [title, "", f"Запросов: {total}"]
        if user_id is None:
            lines.append(f"Пользователей: {users}")
        lines += [f"Успешных: {found / total:.0%}", ""]
        for name, days in (("24 часа", 1), ("7 дней", 7), ("30 дней", 30)):
            count, active = db.execute(
                f"SELECT COUNT(*), COUNT(DISTINCT user_id) FROM requests {where} AND at >= ?",
                (*args, _stamp(now - timedelta(days=days)))).fetchone()
            lines.append(f"За {name}: {count}" + (f" (пользователей: {active})" if user_id is None else ""))
        outcomes, langs = (db.execute(
            f"SELECT {column}, COUNT(*) FROM requests {where} GROUP BY {column} ORDER BY 2 DESC", args).fetchall()
            for column in ('outcome', 'lang'))
        lines += ["", f"Итоги: {_breakdown(outcomes, OUTCOMES)}", f"Языки: {_breakdown(langs)}"]
        if user_id is None:
            top = db.execute("SELECT user_id, COUNT(*) FROM requests GROUP BY user_id ORDER BY 2 DESC LIMIT 5").fetchall()
            lines += ["", "Самые активные:"] + [f"{uid}: {count}" for uid, count in top]
            lines += ["", "Один пользователь: /admin <ID>"]
        lines += ["", f"Первый запрос: {first} UTC", f"Последний: {last} UTC"]
    return "\n".join(lines)
