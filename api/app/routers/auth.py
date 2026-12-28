from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_session_token, verify_google_token
from app.db.models import User
from app.db.session import get_db

router = APIRouter(prefix="/auth", tags=["auth"])


class GoogleLoginIn(BaseModel):
    # The body the browser sends: {"id_token": "..."}
    id_token: str


class TokenOut(BaseModel):
    # The body we return: {"access_token": "...", "token_type": "bearer"}
    access_token: str
    token_type: str = "bearer"


@router.post("/google", response_model=TokenOut)
def login_with_google(body: GoogleLoginIn, db: Session = Depends(get_db)) -> TokenOut:
    try:
        info = verify_google_token(body.id_token)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Google sign-in failed")

    # Reject addresses Google hasn't verified, because anyone can type an email into an account.
    if not info.get("email_verified") or not info.get("email"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Google account email is not verified")

    # The "sub" is Google's permanent ID for this person. Look the user up by it.
    user = db.scalar(select(User).where(User.google_sub == info["sub"]))
    if user is None:
        # First sign-in: create the account. Everyone starts as a student with no batch.
        # Trainers and admins are promoted by an administrator, never by the sign-in itself.
        user = User(
            google_sub=info["sub"],
            email=info["email"],
            name=(info.get("name") or "Google user")[:100],
            role="student",
            batch_id=None,
        )
        db.add(user)
        db.commit()
        db.refresh(user)  # reload the row so user.id has its database value

    return TokenOut(access_token=create_session_token(user.id))