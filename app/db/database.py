from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from app.core.config import settings

engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=False,
    pool_size=10,
    max_overflow=20,
    connect_args={"connect_timeout": 10},
    echo=False,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


# def get_db():
#     db = SessionLocal()
#     try:
#         yield db
#     finally:
#         db.close()
def get_db():
    import time

    start = time.time()
    db = SessionLocal()
    print("SessionLocal Creation:", time.time() - start)

    try:
        yield db
    finally:
        db.close()