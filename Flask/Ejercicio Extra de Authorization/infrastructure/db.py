from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker


class Base(DeclarativeBase):
    pass

def create_db_engine(database_url: str) -> Engine:
    engine = create_engine(
        database_url,
        pool_pre_ping = True,
        echo=True
    )

    return engine

def create_session_factory(engine: Engine):
    return sessionmaker(
        bind=engine, 
        expire_on_commit=False
        )

    
        
    