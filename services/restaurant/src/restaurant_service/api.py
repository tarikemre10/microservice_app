"""Restaurant servisinin HTTP uçları: restoran ve menü yönetimi, cache'li okumalar."""

import logging
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fd_common import get_session
from fd_common.messaging import publish_event
from fd_common.security import CurrentUser, Role, require_roles
from pydantic import AfterValidator, BaseModel, Field, StringConstraints, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from restaurant_service.cache import LIST_KEY, Cache, detail_key
from restaurant_service.models import MenuItem, Restaurant

EVENTS_TOPIC = "restaurant.events"
logger = logging.getLogger("restaurant")
router = APIRouter(tags=["restaurants"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
OwnerDep = Annotated[CurrentUser, Depends(require_roles(Role.RESTAURANT))]

CENTS = Decimal("0.01")
# En fazla 2 ondalık; "25" → "25.00" olarak saklanır ve döner.
Money = Annotated[
    Decimal, Field(max_digits=10, decimal_places=2), AfterValidator(lambda v: v.quantize(CENTS))
]
# Baştaki/sondaki boşluklar kırpılır; yalnızca boşluktan oluşan ad 422 alır.
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
Address = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


def get_cache(request: Request) -> Cache:
    return request.app.state.cache


CacheDep = Annotated[Cache, Depends(get_cache)]


# --------------------------------------------------------------------------- şemalar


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


class RestaurantDetail(RestaurantSummary):
    menu: list[MenuItemOut]


def _summary(r: Restaurant) -> RestaurantSummary:
    return RestaurantSummary(
        id=r.id, name=r.name, address=r.address, minimum_order_amount=r.minimum_order_amount
    )


def _sorted_menu(r: Restaurant) -> list[MenuItem]:
    # Oluşturma/düzenleme sonrası bellekteki liste ekleme sırasındadır; çıktı hep isme göre.
    return sorted(r.menu, key=lambda m: (m.name.casefold(), m.id))


def _detail(r: Restaurant) -> RestaurantDetail:
    menu = [MenuItemOut(id=m.id, name=m.name, price=m.price) for m in _sorted_menu(r)]
    return RestaurantDetail(**_summary(r).model_dump(), menu=menu)


def _menu_payload(r: Restaurant) -> list[dict[str, Any]]:
    """Event'lerde para ondalık metin olarak taşınır ("125.50"): float hatası olmaz."""
    return [{"id": m.id, "name": m.name, "price": str(m.price)} for m in _sorted_menu(r)]


# --------------------------------------------------------------------------- okuma (herkes)


@router.get("")
async def list_restaurants(session: SessionDep, cache: CacheDep) -> list[RestaurantSummary]:
    cached = await cache.get_json(LIST_KEY)
    if cached is not None:
        return [RestaurantSummary.model_validate(item) for item in cached]
    rows = (await session.scalars(select(Restaurant).order_by(Restaurant.name))).all()
    result = [_summary(r) for r in rows]
    await cache.set_json(LIST_KEY, [r.model_dump(mode="json") for r in result])
    return result


@router.get("/mine")
async def my_restaurant(user: OwnerDep, session: SessionDep) -> RestaurantDetail:
    restaurant = await session.scalar(select(Restaurant).where(Restaurant.owner_user_id == user.id))
    if restaurant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Henüz restoranınız yok.")
    return _detail(restaurant)


@router.get("/{restaurant_id}")
async def get_restaurant(
    restaurant_id: str, session: SessionDep, cache: CacheDep
) -> RestaurantDetail:
    key = detail_key(restaurant_id)
    cached = await cache.get_json(key)
    if cached is not None:
        return RestaurantDetail.model_validate(cached)
    restaurant = await session.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Restoran bulunamadı.")
    result = _detail(restaurant)
    await cache.set_json(key, result.model_dump(mode="json"))
    return result


# --------------------------------------------------------------------------- yazma (sahibi)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_restaurant(
    body: RestaurantCreate, user: OwnerDep, session: SessionDep, cache: CacheDep
) -> RestaurantDetail:
    """Restoranı ilk menüsüyle oluşturur; aynı transaction'da `RestaurantCreated` yayınlanır."""
    exists = await session.scalar(select(Restaurant.id).where(Restaurant.owner_user_id == user.id))
    if exists:
        raise HTTPException(status.HTTP_409_CONFLICT, "Zaten bir restoranınız var.")
    restaurant = Restaurant(
        owner_user_id=user.id,
        name=body.name,
        address=body.address,
        minimum_order_amount=body.minimum_order_amount,
        menu=[MenuItem(name=i.name, price=i.price) for i in body.menu],
    )
    session.add(restaurant)
    try:
        # Aynı kullanıcının eşzamanlı iki isteği: unique kısıtı (owner_user_id) flush'ta ya da
        # commit'te yakalanır; ikisi de try içinde olmalı, yoksa 500 olur.
        await session.flush()
        publish_event(
            session,
            EVENTS_TOPIC,
            "RestaurantCreated",
            {
                "restaurantId": restaurant.id,
                "ownerUserId": restaurant.owner_user_id,
                "name": restaurant.name,
                "address": restaurant.address,
                "minimumOrderAmount": str(restaurant.minimum_order_amount),
                "menu": _menu_payload(restaurant),
            },
            key=restaurant.id,
        )
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Zaten bir restoranınız var.") from exc
    await cache.invalidate(LIST_KEY)
    logger.info("restaurant created", extra={"restaurant_id": restaurant.id})
    return _detail(restaurant)


@router.put("/{restaurant_id}/menu")
async def revise_menu(
    restaurant_id: str, body: MenuIn, user: OwnerDep, session: SessionDep, cache: CacheDep
) -> RestaurantDetail:
    """Menüyü tamamen değiştirir: id'li ürün güncellenir, id'siz eklenir, listede olmayan silinir.

    `MenuRevised` tam menüyü taşır; Order'daki menü kopyası tek adımda değiştirilir.
    """
    restaurant = await session.get(Restaurant, restaurant_id, with_for_update=True)
    if restaurant is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Restoran bulunamadı.")
    if restaurant.owner_user_id != user.id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Bu restoranın sahibi değilsiniz.")

    current = {m.id: m for m in restaurant.menu}
    unknown = [i.id for i in body.menu if i.id and i.id not in current]
    if unknown:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"Menüde olmayan ürün id'leri: {unknown}"
        )
    new_menu: list[MenuItem] = []
    for item in body.menu:
        if item.id:
            existing = current[item.id]
            existing.name, existing.price = item.name, item.price
            new_menu.append(existing)
        else:
            new_menu.append(MenuItem(name=item.name, price=item.price))
    restaurant.menu = new_menu  # listede olmayanlar delete-orphan ile silinir
    await session.flush()
    publish_event(
        session,
        EVENTS_TOPIC,
        "MenuRevised",
        {"restaurantId": restaurant.id, "menu": _menu_payload(restaurant)},
        key=restaurant.id,
    )
    await session.commit()
    await cache.invalidate(detail_key(restaurant.id))
    logger.info("menu revised", extra={"restaurant_id": restaurant.id})
    return _detail(restaurant)
