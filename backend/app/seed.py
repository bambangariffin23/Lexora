from app.core.database import SessionLocal
from app.services.system_seeder import seed_system_references


def main() -> None:
    with SessionLocal() as db:
        result = seed_system_references(db)
        print("System reference seeding complete:", result)


if __name__ == "__main__":
    main()
