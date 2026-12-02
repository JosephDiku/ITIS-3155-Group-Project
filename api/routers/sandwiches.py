from fastapi import APIRouter, Depends, FastAPI, status, Response, Query
from sqlalchemy.orm import Session
from typing import Literal, Optional
from ..controllers import sandwiches as controller
from ..schemas import sandwiches as schema
from ..dependencies.database import engine, get_db

router = APIRouter(
    tags=['sandwiches'],
    prefix="/sandwiches",
)


@router.post("/", response_model=schema.Sandwich)
def create(request: schema.SandwichCreate, db: Session = Depends(get_db)):
    return controller.create(db=db, request=request)


@router.get("/", response_model=list[schema.Sandwich])
def read_all(
    calorie_type: Optional[Literal["low calorie", "non low calorie"]] = Query(
        default=None,
        description="Filter sandwiches by 'low calorie' (under calorie threshold) or 'non low calorie' (at or above threshold).",
    ),
    db: Session = Depends(get_db),
):
    return controller.read_all(db, calorie_type=calorie_type)


@router.get("/{sandwich_id}", response_model=schema.Sandwich)
def read_one(sandwich_id: int, db: Session = Depends(get_db)):
    return controller.read_one(db, sandwich_id=sandwich_id)


@router.put("/{sandwich_id}", response_model=schema.Sandwich)
def update(sandwich_id: int, request: schema.SandwichUpdate, db: Session = Depends(get_db)):
    return controller.update(db=db, request=request, sandwich_id=sandwich_id)


@router.delete("/{sandwich_id}")
def delete(sandwich_id: int, db: Session = Depends(get_db)):
    return controller.delete(db=db, sandwich_id=sandwich_id)

