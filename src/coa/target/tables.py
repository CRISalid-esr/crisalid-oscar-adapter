"""SQLAlchemy Core tables of the target model, on one `MetaData`."""

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    MetaData,
    SmallInteger,
    Table,
    Text,
)

COA = "coa"
"""Schema of the published target model, the only schema CDB reads."""

COA_INTERNAL = "coa_internal"
"""Schema of COA's internal tables, outside the contract."""

metadata = MetaData()

coa_meta = Table(
    "coa_meta",
    metadata,
    Column("id", SmallInteger, primary_key=True, autoincrement=False),
    Column("model_version", Text, nullable=False),
    Column("migrated_at", DateTime(timezone=True), nullable=False),
    CheckConstraint("id = 1", name="coa_meta_single_row"),
    schema=COA,
)
