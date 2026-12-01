from typing import Optional, Literal
from pydantic import BaseModel



class CustomerBase(BaseModel):
    customer_name: Optional[str] = None
    customer_email: Optional[str] = None
    customer_phone: Optional[str] = None
    customer_address: Optional[str] = None


class CustomerCreate(CustomerBase):
    account_type: Literal["guest", "user"]


class CustomerUpdate(BaseModel):
    customer_name: Optional[str] = None
    customer_email: Optional[str] = None
    customer_phone: Optional[str] = None
    customer_address: Optional[str] = None


class Customer(BaseModel):
    id: Optional[int] = None
    account_type: str
    customer_name: Optional[str] = None
    customer_email: Optional[str] = None
    customer_phone: Optional[str] = None
    customer_address: Optional[str] = None

    class ConfigDict:
        from_attributes = True