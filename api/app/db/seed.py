from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db.models import Batch, Question, User

# The same rule as the CHECK constraint in models.py. Checking here gives a clearer message.
ALLOWED_DIFFICULTIES = {"easy", "medium", "hard"}

# Sample questions for development. Trainers should review every answer key before a real pilot.
SAMPLE_QUESTIONS = [
    {
        "topic": "Arrays",
        "difficulty": "easy",
        "stem": "What is the time complexity of reading an array element by its index?",
        "options": ["O(1)", "O(n)", "O(log n)", "O(n^2)"],
        "correct_option": 0,
        "explanation": "Array elements sit side by side in memory, so any index can be located directly.",
    },
    {
        "topic": "Arrays",
        "difficulty": "medium",
        "stem": "Which sorting algorithm takes O(n) time on an array that is already sorted?",
        "options": ["Merge sort", "Insertion sort", "Heap sort", "Selection sort"],
        "correct_option": 1,
        "explanation": "On sorted input, each element needs only one comparison, so the total work is proportional to n.",
    },
    {
        "topic": "Arrays",
        "difficulty": "hard",
        "stem": "What is the average-case time complexity of quicksort?",
        "options": ["O(n)", "O(n log n)", "O(n^2)", "O(log n)"],
        "correct_option": 1,
        "explanation": "Quicksort splits the array around a pivot about log n times, doing roughly n work at each level.",
    },
    {
        "topic": "DBMS",
        "difficulty": "easy",
        "stem": "What does a PRIMARY KEY guarantee for a column?",
        "options": [
            "Values are unique and never NULL",
            "Values can repeat but are never NULL",
            "Values are unique but may be NULL",
            "Values are stored in sorted order",
        ],
        "correct_option": 0,
        "explanation": "A primary key uniquely identifies each row, so its values cannot repeat or be empty.",
    },
    {
        "topic": "DBMS",
        "difficulty": "medium",
        "stem": "Which normal form removes partial dependencies on part of a composite key?",
        "options": ["1NF", "2NF", "3NF", "BCNF"],
        "correct_option": 1,
        "explanation": "Second normal form requires every non-key column to depend on the whole key, not just part of it.",
    },
    {
        "topic": "Operating Systems",
        "difficulty": "easy",
        "stem": "Which description best matches a deadlock?",
        "options": [
            "Two or more processes wait forever for resources that each other holds",
            "A process uses more memory than the system has",
            "The CPU has no processes to run",
            "A process finishes before its deadline",
        ],
        "correct_option": 0,
        "explanation": "In a deadlock, each process waits for a resource held by another, so none of them can continue.",
    },
    {
        "topic": "Operating Systems",
        "difficulty": "medium",
        "stem": "What does a process control block (PCB) store?",
        "options": [
            "The state, registers and other details the OS keeps about one process",
            "The source code of the program",
            "The contents of the hard disk",
            "The user's login password",
        ],
        "correct_option": 0,
        "explanation": "The operating system uses the PCB to save and restore a process when the CPU switches between processes.",
    },
    {
        "topic": "Computer Networks",
        "difficulty": "easy",
        "stem": "Which OSI layer is responsible for routing packets between networks?",
        "options": ["Transport", "Network", "Data link", "Session"],
        "correct_option": 1,
        "explanation": "The network layer (layer 3) chooses the path that packets take across networks.",
    },
    {
        "topic": "Computer Networks",
        "difficulty": "easy",
        "stem": "Which protocol converts a domain name such as example.com into an IP address?",
        "options": ["HTTP", "DNS", "FTP", "SMTP"],
        "correct_option": 1,
        "explanation": "DNS, the Domain Name System, works like the internet's address book.",
    },
    {
        "topic": "OOP",
        "difficulty": "easy",
        "stem": "What does encapsulation mean in object-oriented programming?",
        "options": [
            "Bundling data with the methods that act on it and hiding internal details",
            "Creating many objects from one class",
            "Reusing code from a parent class",
            "Running several threads at once",
        ],
        "correct_option": 0,
        "explanation": "Encapsulation protects an object's data by letting code reach it only through the object's own methods.",
    },
    {
        "topic": "Aptitude",
        "difficulty": "easy",
        "stem": "A pen costs 20 rupees. A 10% discount is applied. What is the final price?",
        "options": ["16 rupees", "18 rupees", "19 rupees", "22 rupees"],
        "correct_option": 1,
        "explanation": "10% of 20 is 2, so the price after the discount is 20 - 2 = 18.",
    },
    {
        "topic": "Aptitude",
        "difficulty": "easy",
        "stem": "What is 15% of 200?",
        "options": ["25", "30", "35", "40"],
        "correct_option": 1,
        "explanation": "10% of 200 is 20 and 5% is 10, so 15% is 30.",
    },
]


def validate_question(item: dict) -> None:
    # Raises an error that names the question, so the problem is easy to find.
    stem = item.get("stem") or "(no stem)"
    options = item.get("options")

    if not item.get("topic") or not item.get("stem"):
        raise ValueError(f"Topic and stem are required: {stem}")
    if item.get("difficulty") not in ALLOWED_DIFFICULTIES:
        raise ValueError(f"Difficulty must be easy, medium or hard: {stem}")
    if not isinstance(options, list) or len(options) < 2:
        raise ValueError(f"A question needs at least 2 options: {stem}")
    if any(not isinstance(option, str) or not option.strip() for option in options):
        raise ValueError(f"Every option must be non-empty text: {stem}")
    if len(set(options)) != len(options):
        raise ValueError(f"Two options are identical: {stem}")
    correct = item.get("correct_option")
    if not isinstance(correct, int) or not 0 <= correct < len(options):
        raise ValueError(f"correct_option must be a position in options: {stem}")


def get_or_create_batch(session: Session, *, name: str, year: int) -> Batch:
    batch = session.scalar(select(Batch).where(Batch.name == name))
    if batch is None:
        batch = Batch(name=name, year=year)
        session.add(batch)
        session.flush()  # gives the new batch an id without ending the transaction
    return batch


def get_or_create_user(
    session: Session,
    *,
    google_sub: str,
    email: str,
    name: str,
    role: str,
    batch: Batch | None = None,
) -> User:
    user = session.scalar(select(User).where(User.google_sub == google_sub))
    if user is None:
        user = User(
            google_sub=google_sub,
            email=email,
            name=name,
            role=role,
            batch_id=batch.id if batch is not None else None,
        )
        session.add(user)
        session.flush()
    return user


def seed() -> None:
    # Check every question first. If one is wrong, nothing is written.
    for item in SAMPLE_QUESTIONS:
        validate_question(item)

    engine = create_engine(settings.database_url)

    # One transaction: everything below is saved together, or none of it is.
    with Session(engine) as session, session.begin():
        batch = get_or_create_batch(session, name="CSE-AIDS 2027", year=2027)
        trainer = get_or_create_user(
            session,
            google_sub="dev-trainer-001",
            email="trainer@example.com",
            name="Dev Trainer",
            role="trainer",
        )
        get_or_create_user(
            session,
            google_sub="dev-student-001",
            email="student@example.com",
            name="Dev Student",
            role="student",
            batch=batch,
        )

        added = 0
        skipped = 0
        for item in SAMPLE_QUESTIONS:
            existing_id = session.scalar(select(Question.id).where(Question.stem == item["stem"]))
            if existing_id is not None:
                skipped += 1
                continue
            session.add(Question(created_by=trainer.id, **item))
            added += 1

    print(f"Added {added} questions. Skipped {skipped} that were already there.")


if __name__ == "__main__":
    seed()