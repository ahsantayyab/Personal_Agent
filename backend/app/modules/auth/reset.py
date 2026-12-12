"""Forgot the password? Run on the Alexa computer (from the backend folder):

    .venv/Scripts/python.exe -m app.modules.auth.reset

Removes the password and logs out every device. Tasks, memories and chats stay.
The next time Alexa is opened it asks for a new password.
"""

from app.core.config import get_settings
from app.db.migrate import run_migrations
from app.db.session import create_db_engine, create_session_factory
from app.modules.auth.service import reset_owner


def main() -> None:
    settings = get_settings()
    run_migrations(settings.database_url)
    engine = create_db_engine(settings.database_url)
    with create_session_factory(engine)() as db:
        reset_owner(db)
        db.commit()
    engine.dispose()
    print("Password removed. Open Alexa and choose a new one.")


if __name__ == "__main__":
    main()
