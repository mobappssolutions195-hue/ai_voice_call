
import os
import sys
from sqlalchemy import create_engine
from app.models.base import Base
import app.models
from app.core.config import settings

def init_db():
    print('Connecting to:', settings.DATABASE_URL)
    engine = create_engine(settings.DATABASE_URL)
    try:
        # Attempt to create vector extension if pgvector installed
        with engine.connect() as conn:
            try:
                conn.execute('CREATE EXTENSION IF NOT EXISTS vector;')
                conn.commit()
            except Exception as e:
                pass
        Base.metadata.create_all(bind=engine)
        print('All database tables created successfully!')
    except Exception as e:
        print('Failed to create tables:', e)

if __name__ == '__main__':
    init_db()
