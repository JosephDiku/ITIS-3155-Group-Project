from datetime import datetime
from typing import Optional, Literal
from pydantic import BaseModel
from .order_details import OrderDetail, OrderDetailCreate



class OrderBase(BaseModel):
    customer_name: str
    customer_id: Optional[int] = None
    description: Optional[str] = None
    payment_info_id: Optional[int] = None
    promo_id: Optional[int] = None
    order_status: Literal["received", "ready", "delivered"] = "received"
    

class OrderCreate(BaseModel):
    customer_id: Optional[int] = None
    customer_name: Optional[str] = None
    description: Optional[str] = None
    payment_info_id: Optional[int] = None
    payment_type: Literal["cash", "card"] = "card"
    promo_id: Optional[int] = None
    order_type: Literal["pickup", "delivery"] = "pickup"
    order_details: list[OrderDetailCreate]



class OrderUpdate(BaseModel):
    customer_name: Optional[str] = None
    customer_id: Optional[int] = None
    description: Optional[str] = None
    payment_info_id: Optional[int] = None
    promo_id: Optional[int] = None
    order_status: Literal["received", "ready", "delivered"] = "received"


class Order(OrderBase):
    id: int
    order_date: Optional[datetime] = None
    payment_info_id: Optional[int] = None
    payment_type: str
    promo_id: Optional[int] = None
    order_status: Literal["received", "ready", "delivered"] = "received"
    order_details: list[OrderDetail] = []
    order_type: Literal["pickup", "delivery"] = "pickup"

    class ConfigDict:
        from_attributes = True

class OrderDates(BaseModel):
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    track_revenue: Optional[bool] = False