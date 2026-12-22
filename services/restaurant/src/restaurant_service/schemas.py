"""Restaurant servisinin HTTP şemaları (istek/cevap modelleri) ve ORM → cevap dönüşümü."""

from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, StringConstraints, field_validator

from restaurant_service.models import Restaurant

CENTS = Decimal("0.01")
# En fazla 2 ondalık; "25" → "25.00" olarak saklanır ve döner.
Money = Annotated[
    Decimal, Field(max_digits=10, decimal_places=2), AfterValidator(lambda v: v.quantize(CENTS))
]
# Baştaki/sondaki boşluklar kırpılır; yalnızca boşluktan oluşan ad 422 alır.
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Address = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class MenuItemIn(BaseModel):
    id: str | None = None  # varsa mevcut ürün güncellenir, yoksa yeni ürün eklenir
    name: Name
    price: Annotated[Money, Field(gt=0)]


def _check_menu(menu: list[MenuItemIn]) -> list[MenuItemIn]:
    names = [item.name.lower() for item in menu]
    if len(names) != len(set(names)):
        raise ValueError("Menüde aynı isimde iki ürün olamaz.")
    ids = [item.id for item in menu if item.id]
    if len(ids) != len(set(ids)):
        raise ValueError("Menüde aynı ürün id'si iki kez geçemez.")
    return menu


class MenuIn(BaseModel):
    menu: list[MenuItemIn] = Field(min_length=1)

    _validate_menu = field_validator("menu")(_check_menu)


class RestaurantCreate(MenuIn):
    name: Name
    address: Address
    minimum_order_amount: Annotated[Money, Field(ge=0)]


class MenuItemOut(BaseModel):
    id: str
    name: str
    price: Decimal


class RestaurantSummary(BaseModel):
    id: str
    name: str
    address: str
    minimum_order_amount: Decimal

    @classmethod
    def from_model(cls, r: Restaurant) -> "RestaurantSummary":
        return cls(
            id=r.id, name=r.name, address=r.address, minimum_order_amount=r.minimum_order_amount
        )


class RestaurantDetail(RestaurantSummary):
    menu: list[MenuItemOut]

    @classmethod
    def from_model(cls, r: Restaurant) -> "RestaurantDetail":
        menu = [MenuItemOut(id=m.id, name=m.name, price=m.price) for m in r.sorted_menu()]
        return cls(**RestaurantSummary.from_model(r).model_dump(), menu=menu)
