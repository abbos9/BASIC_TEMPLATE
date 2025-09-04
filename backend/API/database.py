from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker

from config import settings

DB_URL = f'postgresql+psycopg2://{settings.DB_USER}:{settings.DB_PASS}@localhost:{settings.DB_PORT}/{settings.DB_NAME}'

engine = create_engine(url=DB_URL, echo=True)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()