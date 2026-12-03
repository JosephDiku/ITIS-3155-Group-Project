from sqlalchemy.orm import Session
from sqlalchemy import DATETIME, func
from fastapi import HTTPException, status, Response, Depends
from ..models import orders as model
from ..models import customers as customer_model
from ..models import order_details as detail_model
from ..models import sandwiches as sandwich_model
from ..models import payment_info as payment_model
from ..models import recipes as recipes_model
from .. models import resources as resource_model
from sqlalchemy.exc import SQLAlchemyError


def create(db: Session, request):
    try:
        customer = None
        customer_name = request.customer_name

        if request.customer_id is not None:
            customer = db.query(customer_model.Customer).filter(
                customer_model.Customer.id == request.customer_id).first()
            if not customer:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Customer not found!")
            customer_name = customer.customer_name
        elif request.payment_info_id is not None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Guests payment methods are not saved")

        if request.payment_info_id is not None:
            saved = db.query(payment_model.PaymentInfo).filter(payment_model.PaymentInfo.id == request.payment_info_id,
                                                               payment_model.PaymentInfo.customer_id == customer.id).first()
            if not saved:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Payment method not found!")

        new_order = model.Order(
            customer_name=customer_name or "Guest",
            customer_id=request.customer_id,
            description=request.description,
            payment_info_id=request.payment_info_id,
            payment_type=request.payment_type,
            order_type=request.order_type,
            order_status="received",
            promo_id=request.promo_id
        )

        db.add(new_order)
        db.flush()

        for order in request.order_details:
            recipes = db.query(recipes_model.Recipe).filter(recipes_model.Recipe.sandwich_id == order.sandwich_id).all()
            if not recipes:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe not found!")
            for recipe in recipes:
                resource = db.query(resource_model.Resource).filter(resource_model.Resource.id == recipe.resource_id).first()
                if not resource:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found!")
                amount = recipe.amount * order.amount
                if amount > resource.amount:
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Not enough {resource.item} to fulfil order!")
                resource.amount -= amount

            new_detail = detail_model.OrderDetail(
                order_id=new_order.id,
                sandwich_id=order.sandwich_id,
                amount=order.amount
            )
            db.add(new_detail)

        db.commit()
        db.refresh(new_order)

    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return new_order


def read_all(db: Session):
    try:
        result = db.query(model.Order).all()
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return result


def read_one(db: Session, order_id):
    try:
        order = db.query(model.Order).filter(model.Order.id == order_id).first()
        if not order:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Id not found!")
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return order


def update(db: Session, order_id, request):
    try:
        order = db.query(model.Order).filter(model.Order.id == order_id)
        if not order.first():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Id not found!")
        update_data = request.dict(exclude_unset=True)
        order.update(update_data, synchronize_session=False)
        db.commit()
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return order.first()


def delete(db: Session, order_id):
    try:
        order = db.query(model.Order).filter(model.Order.id == order_id)
        if not order.first():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Id not found!")
        order.delete(synchronize_session=False)
        db.commit()
    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def update_status(db: Session, order_id, new_status):
    try:
        order = db.query(model.Order).filter(model.Order.id == order_id).first()
        if not order:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Id not found!"
            )
        order.order_status = new_status
        db.commit()
        db.refresh(order)
        return order
    except SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


def read_between_dates(db: Session, request):
    start_date = request.start_date
    end_date = request.end_date
    track_revenue = request.track_revenue
    revenue = 0
    if start_date.__gt__(end_date):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Start date cannot be greater than end date")
    try:
        result = db.query(model.Order).filter(model.Order.order_date.__ge__(start_date), model.Order.order_date.__le__(end_date)).all()
        if track_revenue:
            for order in result:
                try:
                    current_details = db.query(detail_model.OrderDetail).filter(detail_model.OrderDetail.order_id == order.id)
                    current_sandwich = db.query(sandwich_model.Sandwich).filter(sandwich_model.Sandwich.id == current_details[0].sandwich_id)
                except SQLAlchemyError as e:
                    raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(e))
                revenue += current_details[0].amount * current_sandwich[0].price

    except SQLAlchemyError as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
    return result, revenue
