"""HTTP endpoints of Restaurant: restaurant and menu management, cached reads."""

from typing import Annotated, NoReturn

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fd_common import get_session
from fd_common.security import CurrentUser, Role, require_roles
from sqlalchemy.ext.asyncio import AsyncSession

from restaurant_service import service
from restaurant_service.cache import Cache
from restaurant_service.schemas import MenuIn, RestaurantCreate, RestaurantDetail, RestaurantSummary

router = APIRouter(tags=["restaurants"])
SessionDep = Annotated[AsyncSession, Depends(get_session)]
OwnerDep = Annotated[CurrentUser, Depends(require_roles(Role.RESTAURANT))]


def get_cache(request: Request) -> Cache:
    return request.app.state.cache


CacheDep = Annotated[Cache, Depends(get_cache)]

_STATUS: dict[type[service.ServiceError], int] = {
    service.NotFound: status.HTTP_404_NOT_FOUND,
    service.Conflict: status.HTTP_409_CONFLICT,
    service.Forbidden: status.HTTP_403_FORBIDDEN,
    service.Invalid: status.HTTP_422_UNPROCESSABLE_CONTENT,
}


def _to_http(exc: service.ServiceError) -> NoReturn:
    raise HTTPException(_STATUS[type(exc)], exc.message) from exc


@router.get("")
async def list_restaurants(session: SessionDep, cache: CacheDep) -> list[RestaurantSummary]:
    return await service.list_restaurants(session, cache)


@router.get("/mine")
async def my_restaurant(user: OwnerDep, session: SessionDep) -> RestaurantDetail:
    try:
        return RestaurantDetail.from_model(await service.my_restaurant(session, user.id))
    except service.ServiceError as exc:
        _to_http(exc)


@router.get("/{restaurant_id}")
async def get_restaurant(
    restaurant_id: str, session: SessionDep, cache: CacheDep
) -> RestaurantDetail:
    try:
        return await service.get_restaurant(session, cache, restaurant_id)
    except service.ServiceError as exc:
        _to_http(exc)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_restaurant(
    body: RestaurantCreate, user: OwnerDep, session: SessionDep, cache: CacheDep
) -> RestaurantDetail:
    """Creates the restaurant with its first menu; `RestaurantCreated` is published in the same
    transaction.
    """
    try:
        restaurant = await service.create_restaurant(session, cache, user.id, body)
    except service.ServiceError as exc:
        _to_http(exc)
    return RestaurantDetail.from_model(restaurant)


@router.put("/{restaurant_id}/menu")
async def revise_menu(
    restaurant_id: str, body: MenuIn, user: OwnerDep, session: SessionDep, cache: CacheDep
) -> RestaurantDetail:
    """Replaces the whole menu (items with an id are updated, without an id added, missing ones
    deleted).
    """
    try:
        restaurant = await service.revise_menu(session, cache, user.id, restaurant_id, body)
    except service.ServiceError as exc:
        _to_http(exc)
    return RestaurantDetail.from_model(restaurant)
