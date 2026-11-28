from sqlalchemy.orm import Session
from fastapi import HTTPException, status, Response, Depends
from ..models import ratings as model
from ..models import sandwiches as sandwich_model
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import func


def create(db: Session, request):
    new_rating = model.Rating(
        customer_id=request.customer_id,
        sandwich_id=request.sandwich_id,
        review_text=request.review_text,
        score=request.score
    )

    try:
        db.add(new_rating)
        db.commit()
        db.refresh(new_rating)
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return new_rating

def read_all(db: Session):
    try:
        result = db.query(model.Rating).all()
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return result


def read_one(db: Session, rating_id):
    try:
        rating = db.query(model.Rating).filter(model.Rating.id == rating_id).first()
        if not rating:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Id not found!")
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return rating

def read_by_sandwich(db: Session, sandwich_id: int):
    try:
        sandwich = db.query(sandwich_model.Sandwich).filter(sandwich_model.Sandwich.id == sandwich_id).first()
        if not sandwich:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sandwich not found!")
        average = db.query(func.avg(model.Rating.score)).filter(model.Rating.sandwich_id == sandwich_id).scalar()
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return {
        "ratings": [
            {
                "id": rating.id,
                "customer_name": rating.customer.customer_name,
                "review_text": rating.review_text,
                "score": rating.score
            } for rating in sandwich.ratings
        ],
        "average rating": round(average, 2) if average is not None else None}



def update(db: Session, rating_id, request):
    try:
        rating = db.query(model.Rating).filter(model.Rating.id == rating_id)
        if not rating.first():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Id not found!")
        update_data = request.dict(exclude_unset=True)
        rating.update(update_data, synchronize_session=False)
        db.commit()
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return rating.first()


def delete(db: Session, rating_id):
    try:
        rating = db.query(model.Rating).filter(model.Rating.id == rating_id)
        if not rating.first():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Id not found!")
        rating.delete(synchronize_session=False)
        db.commit()
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
