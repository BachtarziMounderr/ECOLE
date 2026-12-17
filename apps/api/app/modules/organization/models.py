"""School organisation: memberships, classes, groups, enrollments, teacher permissions,
invitation codes. Composite foreign keys (school_id, id) guarantee by constraint that a row
never references a resource of another school (DEC-030)."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.model_base import Base, Timestamps, UUIDPk, pg_enum


class MembershipStatus(enum.StrEnum):
    ACTIVE = "active"
    LEFT = "left"
    SUSPENDED = "suspended"


class JoinedVia(enum.StrEnum):
    ADMIN_CREATED = "admin_created"
    CSV_IMPORT = "csv_import"
    INVITATION_CODE = "invitation_code"
    TEACHER_CREATED = "teacher_created"


class TeacherPermission(enum.StrEnum):
    STUDENTS_CREATE = "students.create"
    STUDENTS_IMPORT_CSV = "students.import_csv"
    STUDENTS_INVITE = "students.invite"
    CONTENT_PUBLISH_SCHOOL = "content.publish_school"


class ClassStatus(enum.StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class EnrollmentStatus(enum.StrEnum):
    ACTIVE = "active"
    LEFT = "left"


class SchoolMembership(UUIDPk, Base):
    __tablename__ = "school_memberships"
    __table_args__ = (UniqueConstraint("school_id", "user_id"),)

    school_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("schools.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[MembershipStatus] = mapped_column(
        pg_enum(MembershipStatus, "membership_status"), default=MembershipStatus.ACTIVE
    )
    joined_via: Mapped[JoinedVia] = mapped_column(pg_enum(JoinedVia, "joined_via"))
    invitation_code_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("invitation_codes.id", use_alter=True, name="fk_memberships_invitation")
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    joined_at: Mapped[datetime] = mapped_column(server_default=func.now())
    left_at: Mapped[datetime | None]
    student_number: Mapped[str | None] = mapped_column(String(50))
    guardian_consent_attested_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    guardian_consent_attested_at: Mapped[datetime | None]


class TeacherPermissionGrant(Base):
    __tablename__ = "teacher_permissions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["school_id", "teacher_id"], ["users.school_id", "users.id"], ondelete="CASCADE"
        ),
    )

    school_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("schools.id", ondelete="CASCADE"))
    teacher_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    permission: Mapped[TeacherPermission] = mapped_column(
        pg_enum(TeacherPermission, "teacher_permission"), primary_key=True
    )
    granted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    granted_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SchoolClass(UUIDPk, Timestamps, Base):
    __tablename__ = "classes"
    __table_args__ = (UniqueConstraint("school_id", "id", name="uq_classes_school_id_id"),)

    school_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("schools.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    language_code: Mapped[str] = mapped_column(ForeignKey("languages.code"))
    cefr_level: Mapped[str] = mapped_column(ForeignKey("cefr_levels.code"))
    description: Mapped[str | None] = mapped_column(String(1000))
    academic_year: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[ClassStatus] = mapped_column(
        pg_enum(ClassStatus, "class_status"), default=ClassStatus.ACTIVE
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class ClassTeacher(Base):
    __tablename__ = "class_teachers"
    __table_args__ = (
        ForeignKeyConstraint(
            ["school_id", "class_id"], ["classes.school_id", "classes.id"], ondelete="CASCADE"
        ),
        ForeignKeyConstraint(
            ["school_id", "teacher_id"], ["users.school_id", "users.id"], ondelete="CASCADE"
        ),
        Index("ix_class_teachers_teacher", "teacher_id"),
    )

    school_id: Mapped[uuid.UUID]
    class_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    teacher_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    assigned_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    assigned_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ClassGroup(UUIDPk, Base):
    __tablename__ = "groups"
    __table_args__ = (
        ForeignKeyConstraint(
            ["school_id", "class_id"], ["classes.school_id", "classes.id"], ondelete="CASCADE"
        ),
        UniqueConstraint("school_id", "id", name="uq_groups_school_id_id"),
        UniqueConstraint("class_id", "name", name="uq_groups_class_name"),
    )

    school_id: Mapped[uuid.UUID]
    class_id: Mapped[uuid.UUID] = mapped_column(index=True)
    name: Mapped[str] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ClassEnrollment(UUIDPk, Base):
    __tablename__ = "class_enrollments"
    __table_args__ = (
        ForeignKeyConstraint(
            ["school_id", "class_id"], ["classes.school_id", "classes.id"], ondelete="CASCADE"
        ),
        UniqueConstraint("class_id", "user_id"),
        Index(
            "ix_class_enrollments_active_user",
            "user_id",
            postgresql_where="status = 'active'",
        ),
    )

    school_id: Mapped[uuid.UUID]
    class_id: Mapped[uuid.UUID]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    status: Mapped[EnrollmentStatus] = mapped_column(
        pg_enum(EnrollmentStatus, "enrollment_status"), default=EnrollmentStatus.ACTIVE
    )
    enrolled_via: Mapped[JoinedVia] = mapped_column(pg_enum(JoinedVia, "joined_via"))
    enrolled_at: Mapped[datetime] = mapped_column(server_default=func.now())
    left_at: Mapped[datetime | None]


class GroupMember(Base):
    __tablename__ = "group_members"
    __table_args__ = (
        ForeignKeyConstraint(
            ["school_id", "group_id"], ["groups.school_id", "groups.id"], ondelete="CASCADE"
        ),
    )

    school_id: Mapped[uuid.UUID]
    group_id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )


class InvitationCode(UUIDPk, Base):
    __tablename__ = "invitation_codes"
    __table_args__ = (
        ForeignKeyConstraint(["school_id", "class_id"], ["classes.school_id", "classes.id"]),
        ForeignKeyConstraint(["school_id", "group_id"], ["groups.school_id", "groups.id"]),
        CheckConstraint("use_count <= max_uses", name="uses_within_limit"),
        CheckConstraint("max_uses BETWEEN 1 AND 500", name="max_uses_range"),
    )

    school_id: Mapped[uuid.UUID] = mapped_column(index=True)
    class_id: Mapped[uuid.UUID]
    group_id: Mapped[uuid.UUID | None]
    code: Mapped[str] = mapped_column(String(32), unique=True)
    expires_at: Mapped[datetime]
    max_uses: Mapped[int]
    use_count: Mapped[int] = mapped_column(default=0)
    is_active: Mapped[bool] = mapped_column(default=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    deactivated_at: Mapped[datetime | None]
    replaced_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("invitation_codes.id"))


class InvitationCodeUse(UUIDPk, Base):
    __tablename__ = "invitation_code_uses"

    school_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("schools.id", ondelete="CASCADE"))
    invitation_code_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("invitation_codes.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    used_at: Mapped[datetime] = mapped_column(server_default=func.now())
    ip_hash: Mapped[str | None] = mapped_column(String(64))
