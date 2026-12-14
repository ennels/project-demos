'''Creates DB if necessary & holds server connection settings/functions'''

import os
import numpy as np
import pymysql
import pymysql.cursors
from dotenv import load_dotenv

load_dotenv()

# Default values are included in case .env doesn't have em
DB_CONFIG = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": os.getenv("DB_PORT", "3306"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "ElijahWalker_230FinalDB"),
}
TABLE = os.getenv("DB_TABLE", "rag_files")

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
EXPECTED_DIM = int(os.getenv("EMBED_DIM", "768"))


def get_connection(cfg: dict, using_db: bool = True) -> pymysql.connections.Connection:
    """Open a new connection. cfg keys: host, port, user, password, database."""
    return pymysql.connect(
        # The binary prefix line is solely due to Mac-specific crashes I had.
        binary_prefix=True,
        host=cfg["host"],
        port=int(cfg.get("port", 3306)),
        user=cfg["user"],
        password=cfg["password"],
        # made the below statement conditional because user might connect
        # WITHOUT a MariaDB database, in which case we need to set one up.
        database=cfg["database"] if using_db else None,
        autocommit=True,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )


def setup_db():
    '''Sets the database up correctly if needed'''
    conn = get_connection(DB_CONFIG, using_db=False)
    with conn.cursor() as cur:
        cur.execute(f'CREATE DATABASE IF NOT EXISTS {DB_CONFIG["database"]}')
        cur.execute(f'USE {DB_CONFIG["database"]}')
        cur.execute(f'CREATE TABLE IF NOT EXISTS {TABLE} ('
                    f'id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,'
                    f'source_file VARCHAR(255) NOT NULL,'
                    f'chunk_text TEXT NOT NULL,'
                    f'embedding VECTOR({EXPECTED_DIM}) NOT NULL,'
                    f'VECTOR INDEX (embedding) M=8 DISTANCE=cosine'
                    f');')
    conn.close()


def insert_chunks(source_file, chunks, vectors):
    '''Insert chunks to database table'''
    conn = get_connection(DB_CONFIG, using_db=True)
    with conn.cursor() as cur:
        cur.executemany(
            f"INSERT INTO {TABLE} (source_file, chunk_text, embedding) "
            f"VALUES (%s, %s, %s)",
            # we have to convert the code from the Final Prep slides to a
            # float32 array here because Python lists don't have .tobytes()
            [(source_file, chunk, np.array(vec, dtype=np.float32).tobytes()) for chunk, vec in zip(chunks, vectors)]
        )
    conn.close()


def search_chunks(query_vector, k):
    '''Search chunks in the database'''
    conn = get_connection(DB_CONFIG, using_db=True)
    with conn.cursor() as cur:
        cur.execute(
            f"""
            SELECT source_file, chunk_text, VEC_DISTANCE_COSINE(embedding, %s) AS distance
            FROM {TABLE}
            ORDER BY distance
            LIMIT %s
            """,
            (np.array(query_vector, dtype=np.float32).tobytes(), k)
            )
        rows = cur.fetchall()
    conn.close()
    return rows


def clear_table():
    '''Clear from table'''
    conn = get_connection(DB_CONFIG)
    with conn.cursor() as cur:
        cur.execute(f'DELETE FROM {TABLE}')
    conn.close()


if __name__ == "__main__":
    setup_db()
