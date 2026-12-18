import logging
import os
import sys

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from backend.database import SQLALCHEMY_DATABASE_URL
from backend.models import SubgraphDictionary

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("migrate_rank4")


def run_migration():
    engine = create_engine(SQLALCHEMY_DATABASE_URL)
    with Session(engine) as session:
        logger.info("Running Rank 4 Induction Migration...")
        # Update any shape with best_rank <= 4 to be marked as optimal
        updated_count = (
            session.query(SubgraphDictionary)
            .filter(
                SubgraphDictionary.best_rank <= 4,
                SubgraphDictionary.is_optimal.is_(False),
            )
            .update({"is_optimal": True})
        )

        session.commit()
        logger.info(f"Migration complete. {updated_count} shapes updated to optimal.")


if __name__ == "__main__":
    run_migration()
