"""Restaurant workflows: restaurant/menu management and cached reads.

Reads are cache-aside (cache.py), so read functions return the schema objects the cache
holds. Writes publish the event in the same transaction and delete the affected cache keys
after the commit.
"""

import logging
from typing import Any

from fd_common.messaging import publish_event
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from restaurant_service.cache import LIST_KEY, Cache, detail_key
from restaurant_service.models import MenuItem, Restaurant
from restaurant_service.schemas import MenuIn, RestaurantCreate, RestaurantDetail, RestaurantSummary

EVENTS_TOPIC = "restaurant.events"
logger = logging.getLogger("restaurant")


class ServiceError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFound(ServiceError):
    pass


class Conflict(ServiceError):
    pass


class Forbidden(ServiceError):
    pass


class Invalid(ServiceError):
    pass


def _menu_payload(r: Restaurant) -> list[dict[str, Any]]:
    """Money is sent in events as a decimal string ("125.50"), avoiding float errors."""
    return [{"id": m.id, "name": m.name, "price": str(m.price)} for m in r.sorted_menu()]


# --- reads (public) ---


async def list_restaurants(session: AsyncSession, cache: Cache) -> list[RestaurantSummary]:
    cached = await cache.get_json(LIST_KEY)
    if cached is not None:
        return [RestaurantSummary.model_validate(item) for item in cached]
    rows = (await session.scalars(select(Restaurant).order_by(Restaurant.name))).all()
    result = [RestaurantSummary.from_model(r) for r in rows]
    await cache.set_json(LIST_KEY, [r.model_dump(mode="json") for r in result])
    return result


async def get_restaurant(
    session: AsyncSession, cache: Cache, restaurant_id: str
) -> RestaurantDetail:
    key = detail_key(restaurant_id)
    cached = await cache.get_json(key)
    if cached is not None:
        return RestaurantDetail.model_validate(cached)
    restaurant = await session.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise NotFound("Restoran bulunamadı.")
    result = RestaurantDetail.from_model(restaurant)
    await cache.set_json(key, result.model_dump(mode="json"))
    return result


async def my_restaurant(session: AsyncSession, owner_id: str) -> Restaurant:
    restaurant = await session.scalar(
        select(Restaurant).where(Restaurant.owner_user_id == owner_id)
    )
    if restaurant is None:
        raise NotFound("Henüz restoranınız yok.")
    return restaurant


# --- writes (owner) ---


async def create_restaurant(
    session: AsyncSession, cache: Cache, owner_id: str, data: RestaurantCreate
) -> Restaurant:
    """Creates the restaurant with its first menu; `RestaurantCreated` is published in the same
    transaction.
    """
    exists = await session.scalar(select(Restaurant.id).where(Restaurant.owner_user_id == owner_id))
    if exists:
        raise Conflict("Zaten bir restoranınız var.")
    restaurant = Restaurant(
        owner_user_id=owner_id,
        name=data.name,
        address=data.address,
        minimum_order_amount=data.minimum_order_amount,
        menu=[MenuItem(name=i.name, price=i.price) for i in data.menu],
    )
    session.add(restaurant)
    try:
        # Two concurrent requests from the same user: the unique constraint (owner_user_id) fails on
        # flush or on commit, so both must be inside the try.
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
        raise Conflict("Zaten bir restoranınız var.") from exc
    await cache.invalidate(LIST_KEY)
    logger.info("restaurant created", extra={"restaurant_id": restaurant.id})
    return restaurant


async def revise_menu(
    session: AsyncSession, cache: Cache, owner_id: str, restaurant_id: str, data: MenuIn
) -> Restaurant:
    """Replaces the whole menu: items with an id are updated, without an id added, missing ones
    deleted.

    `MenuRevised` carries the full menu, so the menu copy in Order is replaced in one step.
    """
    restaurant = await session.get(Restaurant, restaurant_id, with_for_update=True)
    if restaurant is None:
        raise NotFound("Restoran bulunamadı.")
    if restaurant.owner_user_id != owner_id:
        raise Forbidden("Bu restoranın sahibi değilsiniz.")

    current = {m.id: m for m in restaurant.menu}
    unknown = [i.id for i in data.menu if i.id and i.id not in current]
    if unknown:
        raise Invalid(f"Menüde olmayan ürün id'leri: {unknown}")
    new_menu: list[MenuItem] = []
    for item in data.menu:
        if item.id:
            existing = current[item.id]
            existing.name, existing.price = item.name, item.price
            new_menu.append(existing)
        else:
            new_menu.append(MenuItem(name=item.name, price=item.price))
    restaurant.menu = new_menu  # items missing from the list are removed by delete-orphan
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
    return restaurant
