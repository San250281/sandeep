import logging
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
import redis
from sandeep.backend.config import settings

logger = logging.getLogger("database")

# Setup SQLAlchemy Connection with Fallback
db_url = settings.DATABASE_URL
is_sqlite = db_url.startswith("sqlite")

try:
    if "postgresql" in db_url:
        # Use connection pool sizes appropriate for Postgres
        engine = create_engine(db_url, pool_size=20, max_overflow=10, pool_pre_ping=True)
    else:
        engine = create_engine(db_url)
except Exception as e:
    logger.warning(f"Failed to initialize PostgreSQL engine: {e}. Falling back to SQLite.")
    db_url = "sqlite:///./reward_gaming.db"
    engine = create_engine(db_url, connect_args={"check_same_thread": False} if "sqlite" in db_url else {})

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Setup Redis Client with Fallback
try:
    redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True, socket_connect_timeout=2)
    redis_client.ping()
    logger.info("Connected to Redis successfully.")
except Exception as e:
    logger.warning(f"Failed to connect to Redis: {e}. Utilizing in-memory mock client.")
    # Simple Mock Redis Client for systems without local Redis running
    class MockRedis:
        def __init__(self):
            self.store = {}
        def get(self, key):
            return self.store.get(key)
        def set(self, key, value, ex=None):
            self.store[key] = str(value)
            return True
        def delete(self, key):
            self.store.pop(key, None)
            return True
        def ping(self):
            return True
        def incr(self, key, amount=1):
            val = int(self.store.get(key, 0)) + amount
            self.store[key] = str(val)
            return val
        def expire(self, key, time):
            return True
    redis_client = MockRedis()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
