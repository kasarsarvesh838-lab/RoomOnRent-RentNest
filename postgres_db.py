import os
import sqlite3

import psycopg


class PostgresRow:
    def __init__(self, columns, values):
        self._values = tuple(values)
        self._by_name = dict(zip(columns, values))

    def __getitem__(self, key):
        if isinstance(key, int):
            return self._values[key]
        return self._by_name[key]


class PostgresCursor:
    def __init__(self, cursor):
        self._cursor = cursor
        self._columns = (
            [column.name for column in cursor.description]
            if cursor.description
            else []
        )

    def fetchone(self):
        row = self._cursor.fetchone()
        return PostgresRow(self._columns, row) if row is not None else None

    def fetchall(self):
        return [
            PostgresRow(self._columns, row)
            for row in self._cursor.fetchall()
        ]


class PostgresConnection:
    def __init__(self, connection):
        self._connection = connection

    def execute(self, query, parameters=()):
        cursor = self._connection.cursor()
        try:
            cursor.execute(query.replace("?", "%s"), parameters)
        except psycopg.IntegrityError as error:
            cursor.close()
            raise sqlite3.IntegrityError(str(error)) from error
        return PostgresCursor(cursor)

    def commit(self):
        self._connection.commit()

    def __enter__(self):
        return self

    def __exit__(self, error_type, error, traceback):
        try:
            if error_type is None:
                self._connection.commit()
            else:
                self._connection.rollback()
        finally:
            self._connection.close()


def connect_postgres():
    return PostgresConnection(
        psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=10)
    )


def init_postgres_db():
    admin_username = os.environ.get("ADMIN_USERNAME", "").strip()
    admin_password = os.environ.get("ADMIN_PASSWORD", "")
    if not admin_username or not admin_password:
        raise RuntimeError(
            "Set ADMIN_USERNAME and ADMIN_PASSWORD in the Vercel project environment."
        )

    schema = (
        """
        CREATE TABLE IF NOT EXISTS users (
            id BIGSERIAL PRIMARY KEY,
            username TEXT NOT NULL UNIQUE,
            password TEXT NOT NULL,
            role TEXT CHECK(role IN ('Student','Admin','Govt Employee','Owner','User')) NOT NULL,
            email TEXT DEFAULT '',
            phone TEXT DEFAULT '',
            upi_id TEXT DEFAULT ''
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS rooms (
            id BIGSERIAL PRIMARY KEY,
            title TEXT NOT NULL,
            description TEXT,
            rent INTEGER,
            address TEXT,
            image_filename TEXT,
            owner_id BIGINT REFERENCES users(id),
            availability TEXT DEFAULT 'Available',
            amenities TEXT DEFAULT ''
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS bookings (
            id BIGSERIAL PRIMARY KEY,
            room_id BIGINT REFERENCES rooms(id),
            user_id BIGINT REFERENCES users(id),
            full_name TEXT NOT NULL,
            contact_email TEXT NOT NULL,
            contact_phone TEXT NOT NULL,
            preferred_time TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            status TEXT DEFAULT 'New'
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS images (
            id BIGSERIAL PRIMARY KEY,
            filename TEXT NOT NULL,
            caption TEXT,
            room_id BIGINT REFERENCES rooms(id),
            approved SMALLINT DEFAULT 0
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS owner_tokens (
            id BIGSERIAL PRIMARY KEY,
            token TEXT NOT NULL UNIQUE,
            expiry TIMESTAMP NOT NULL,
            is_used SMALLINT DEFAULT 0
        )
        """,
    )

    with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=10) as con:
        with con.cursor() as cursor:
            for statement in schema:
                cursor.execute(statement)

            from werkzeug.security import generate_password_hash

            cursor.execute(
                """
                INSERT INTO users (username, password, role, email, phone)
                VALUES (%s, %s, 'Admin', 'admin@example.com', '9999999999')
                ON CONFLICT (username) DO NOTHING
                """,
                (admin_username, generate_password_hash(admin_password)),
            )
