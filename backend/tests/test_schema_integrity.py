from datetime import datetime, timezone

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.srs import SrsProgress
from app.models.user import User
from app.models.vocabulary import Vocabulary, VocabularyForm


def test_schema_constraints_and_vocabulary_forms_allow_variants(db_session: Session) -> None:
    user = User(email="schema@example.com", password_hash=hash_password("Password123!"))
    db_session.add(user)
    db_session.flush()

    vocab = Vocabulary(user_id=user.id, word="learn", part_of_speech="verb")
    db_session.add(vocab)
    db_session.flush()

    # Decision E.4/E.5: multiple forms of same form_type (e.g., learned & learnt) allowed
    db_session.add_all(
        [
            VocabularyForm(vocabulary_id=vocab.id, form_type="V2", form_value="learned"),
            VocabularyForm(vocabulary_id=vocab.id, form_type="V2", form_value="learnt"),
        ]
    )
    db_session.commit()

    # Decision SM-2: minimum EF >= 1.30 enforced at DB constraint level
    bad_srs = SrsProgress(
        user_id=user.id,
        vocabulary_id=vocab.id,
        repetition=0,
        easiness_factor=1.10,
        interval_days=1,
        next_review_at=datetime.now(timezone.utc),
    )
    db_session.add(bad_srs)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
