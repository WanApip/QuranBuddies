import os
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv

# Locate the main QuranBuddies project directory
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Load database configuration
load_dotenv(PROJECT_ROOT / ".env")


def get_db_connection():
    """
    Create and return a MySQL database connection.
    """

    connection = mysql.connector.connect(
        host=os.getenv("DB_HOST", "127.0.0.1"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER"),
        password=os.getenv("DB_PASSWORD"),
        database=os.getenv("DB_NAME"),
        connection_timeout=5,
        charset="utf8mb4"
    )

    return connection
