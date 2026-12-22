"""Consumer servisinin HTTP şemaları ve ORM → cevap dönüşümü."""

from pydantic import BaseModel

from consumer_service.models import Consumer


class ConsumerOut(BaseModel):
    id: str
    name: str
    email: str
    active: bool

    @classmethod
    def from_model(cls, profile: Consumer) -> "ConsumerOut":
        return cls(id=profile.id, name=profile.name, email=profile.email, active=profile.active)
