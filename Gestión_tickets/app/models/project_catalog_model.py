from sqlalchemy import (
    Column,
    Unicode,
    CheckConstraint,
    PrimaryKeyConstraint,
)

from app.database.database import Base


class ProjectCatalog(Base):

    __tablename__ = "project_catalog"

    Cliente = Column(
        Unicode(200),
        primary_key=True,
        nullable=False
    )

    Tipo_Cliente = Column(
        Unicode(30),
        nullable=False
    )

    TipoPAM = Column(
        Unicode(20),
        nullable=False
    )

    TipoVPN = Column(
        Unicode(30),
        nullable=False
    )

    TipoMotor = Column(
        Unicode(100),
        nullable=True
    )

    __table_args__ = (

        PrimaryKeyConstraint(
            "Cliente",
            name="PK_project_catalog"
        ),

        CheckConstraint(
            "Tipo_Cliente IN "
            "(N'Admitido', N'Excluido', N'Sin Alcance')",
            name="CK_project_catalog_tipo_cliente"
        ),

        CheckConstraint(
            "TipoPAM IN (N'Con PAM', N'Sin PAM')",
            name="CK_project_catalog_pam"
        ),

        CheckConstraint(
            "TipoVPN IN "
            "(N'VPN Estándar', N'VPN Exclusiva')",
            name="CK_project_catalog_vpn"
        ),

        {"schema": "dbo"}
    )