from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app.db.models import User
from app.routers.deps import get_current_user

router = APIRouter(tags=["me"])


class MeOut(BaseModel):
    # Only the fields the frontend needs. Notice there is no google_sub and no password.
    model_config = ConfigDict(from_attributes=True)  # lets Pydantic read fields from a User object

    id: int
    email: str
    name: str
    role: str
    batch_id: int | None


@router.get("/me", response_model=MeOut)
def read_me(user: User = Depends(get_current_user)) -> MeOut:
    return MeOut.model_validate(user)