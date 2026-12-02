from sqlalchemy.orm import Session
from fastapi import HTTPException, status, Response, Depends
from ..models import sandwiches as model
from sqlalchemy.exc import SQLAlchemyError
from typing import Optional

#Used to filter items by if they are low calorie or not, if they are below the threshold they are considered low calorie
Low_Calorie_Threshold = 500

def create(db: Session, request):
    new_item = model.Sandwich(
        sandwich_name=request.sandwich_name,
        price=request.price,
        calories=request.calories,
        ingredients=request.ingredients,
        
    )

    try:
        db.add(new_item)
        db.commit()
        db.refresh(new_item)
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return new_item

def read_all(db: Session, calorie_type: Optional[str] = None):
    try:
        query = db.query(model.Sandwich)
        if calorie_type == "low calorie":
            query = query.filter(model.Sandwich.calories < Low_Calorie_Threshold)
        elif calorie_type == "non low calorie":
            query = query.filter(model.Sandwich.calories >= Low_Calorie_Threshold)
        elif calorie_type is not None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid calorie_type. Use 'low calorie' or 'non low calorie'.",
            )
        result = query.all()
    except HTTPException:
        raise
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return result

def read_one(db: Session, sandwich_id):
    try:
        item = db.query(model.Sandwich).filter(model.Sandwich.id == sandwich_id).first()
        if not item:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Id not found!")
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return item


def update(db: Session, sandwich_id, request):
    try:
        item = db.query(model.Sandwich).filter(model.Sandwich.id == sandwich_id)
        if not item.first():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Id not found!")
        update_data = request.dict(exclude_unset=True)
        item.update(update_data, synchronize_session=False)
        db.commit()
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return item.first()


def delete(db: Session, sandwich_id):
    try:
        item = db.query(model.Sandwich).filter(model.Sandwich.id == sandwich_id)
        if not item.first():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Id not found!")
        item.delete(synchronize_session=False)
        db.commit()
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
