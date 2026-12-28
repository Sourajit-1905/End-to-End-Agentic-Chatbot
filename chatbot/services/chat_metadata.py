import sqlite3
import time
import uuid

from chatbot.config import DATABASE_PATH


def db_query(query, params=(), fetch=None):
    connection = sqlite3.connect(
        str(DATABASE_PATH),
        timeout=30,
    )

    try:
        cursor = connection.execute(query, params)

        if fetch == "one": result = cursor.fetchone()

        elif fetch == "all": result = cursor.fetchall()

        else: result = None

        connection.commit()

        return result

    finally:
        connection.close()


def initialize_metadata_db():
    """Create the chat metadata table if it doesn't exist."""

    db_query("""
        CREATE TABLE IF NOT EXISTS chat_metadata (
            thread_id TEXT PRIMARY KEY,
            chat_name TEXT NOT NULL,
            created_at REAL NOT NULL,
            last_accessed REAL NOT NULL
        )
    """)


def get_chat_threads():
    return db_query("""
        SELECT thread_id, chat_name
        FROM chat_metadata
        ORDER BY last_accessed DESC, created_at DESC
    """, fetch="all")


def next_chat_name():

    count = db_query(
        "SELECT COUNT(*) FROM chat_metadata",
        fetch="one",
    )[0]

    number = count + 1

    while db_query(
        "SELECT 1 FROM chat_metadata WHERE chat_name = ?",
        (f"Chat {number}",),
        fetch="one",
    ):

        number += 1

    return f"Chat {number}"


def generate_thread_id():
    """Generate a unique thread ID."""

    return str(uuid.uuid4())


def create_chat(thread_id):

    existing = db_query(
        "SELECT 1 FROM chat_metadata WHERE thread_id = ?",
        (thread_id,),
        fetch="one",
    )

    if existing:
        return

    now = time.time()

    db_query("""
        INSERT INTO chat_metadata
        (thread_id, chat_name, created_at, last_accessed)
        VALUES (?, ?, ?, ?)
    """, (
        thread_id,
        next_chat_name(),
        now,
        now,
    ))


def touch_chat(thread_id):
    """Update the recently accessed timestamp."""

    db_query("""
        UPDATE chat_metadata
        SET last_accessed = ?
        WHERE thread_id = ?
    """, (
        time.time(),
        thread_id,
    ))


def rename_chat(thread_id, new_name):

    db_query("""
        UPDATE chat_metadata
        SET chat_name = ?
        WHERE thread_id = ?
    """, (
        new_name,
        thread_id,
    ))


def sync_existing_threads(thread_ids):
    """
    Import conversations saved in LangGraph
    but missing from the chat metadata table.
    """

    existing_ids = {
        row[0]
        for row in db_query(
            "SELECT thread_id FROM chat_metadata",
            fetch="all",
        )
    }

    now = time.time()

    for index, thread_id in enumerate(thread_ids):

        if thread_id not in existing_ids:

            chat_time = now - index

            db_query("""
                INSERT INTO chat_metadata
                (thread_id, chat_name, created_at, last_accessed)
                VALUES (?, ?, ?, ?)
            """, (
                thread_id,
                next_chat_name(),
                chat_time,
                chat_time,
            ))

            existing_ids.add(thread_id)


def delete_chat_metadata(thread_id):
    """
    Delete chat metadata for a given thread.
    """

    db_query(
        "DELETE FROM chat_metadata WHERE thread_id = ?",
        (thread_id,),
    )
