"""Initialize a dedicated PostgreSQL database and its private upload bucket for Vercel."""
import os

def main() -> None:
    from alembic import command
    from alembic.config import Config
    from botocore.exceptions import ClientError
    from sqlalchemy import select, text

    from app import content_pack
    from app.db import SessionLocal, engine
    from app.models import Unit, User
    from app.seed import ensure_placement_content
    from app.services.admin import create_user
    from app.services import object_storage

    if not object_storage.enabled() or engine.dialect.name != "postgresql":
        raise SystemExit("Vercel requires a dedicated PostgreSQL database and Neon Object Storage")
    if len(os.getenv("CRON_SECRET", "")) < 16:
        raise SystemExit("Configure CRON_SECRET with at least 16 characters")

    storage = object_storage.client()
    bucket = object_storage.BUCKET
    try:
        storage.head_bucket(Bucket=bucket)
    except ClientError as error:
        if error.response["Error"]["Code"] not in {"404", "NoSuchBucket", "NotFound"}:
            raise
        storage.create_bucket(Bucket=bucket)

    host = os.environ["VERCEL_PROJECT_PRODUCTION_URL"]
    storage.put_bucket_cors(Bucket=bucket, CORSConfiguration={"CORSRules": [{
        "AllowedOrigins": [f"https://{host}"],
        "AllowedMethods": ["GET", "HEAD", "POST"],
        "AllowedHeaders": ["*"],
        "ExposeHeaders": ["ETag"],
        "MaxAgeSeconds": 900,
    }]})

    with engine.begin() as connection:
        connection.execute(text("SELECT pg_advisory_xact_lock(54027702)"))
        command.upgrade(Config("alembic.ini"), "head")
        with SessionLocal() as db:
            ensure_placement_content(db)
            if db.scalar(select(Unit.id).where(Unit.grade > 0).limit(1)) is None:
                print(content_pack.ensure_content(db))
            email = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
            password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "")
            if email and password and db.scalar(select(User.id).where(User.email == email)) is None:
                if len(password) < 12 or len(password.encode("utf-8")) > 72:
                    raise SystemExit("The initial administrator password must be 12–72 bytes")
                _, error = create_user(db, email, "Quản trị", "admin", password)
                if error:
                    raise SystemExit(error)


if __name__ == "__main__" and os.getenv("VERCEL_ENV") == "production":
    main()
