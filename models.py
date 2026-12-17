from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, validator


# Admin Models
class AdminCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=6)

class AdminResponse(BaseModel):
    username: str
    created_at: Optional[str] = None

class AdminLogin(BaseModel):
    username: str = Field(..., min_length=1)
    password: str = Field(..., min_length=1)

# Product Variant Model for Sizes/Colors
class ProductVariant(BaseModel):
    size: str
    color: str
    stock: int = Field(..., ge=0)
    sku: Optional[str] = None

# Product Models
class ProductCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    price: float = Field(..., gt=0)
    description: str = Field(default="")
    stock: int = Field(default=0, ge=0)
    categories: List[str] = Field(default_factory=list)
    main_image: str = Field(default="placeholder.jpg")
    additional_images: List[str] = Field(default_factory=list)
    featured: bool = Field(default=False)
    available_sizes: List[str] = Field(default_factory=lambda: ["S", "M", "L", "XL"])
    available_colors: List[str] = Field(default_factory=lambda: ["Forest Green", "Black", "Navy Blue"])
    variants: List[ProductVariant] = Field(default_factory=list)

class ProductUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=200)
    price: Optional[float] = Field(None, gt=0)
    description: Optional[str] = None
    stock: Optional[int] = Field(None, ge=0)
    categories: Optional[List[str]] = None
    main_image: Optional[str] = None
    additional_images: Optional[List[str]] = None
    featured: Optional[bool] = None
    available_sizes: Optional[List[str]] = None
    available_colors: Optional[List[str]] = None
    variants: Optional[List[ProductVariant]] = None

class Product(BaseModel):
    id: str
    name: str
    price: float
    description: str
    stock: int
    categories: List[str]
    main_image: str
    additional_images: List[str]
    featured: bool
    available_sizes: List[str]
    available_colors: List[str]
    variants: List[ProductVariant]
    created_at: str

# Purchase Models
class PurchaseItem(BaseModel):
    product_id: str
    quantity: int = Field(..., gt=0)
    selected_size: Optional[str] = None
    selected_color: Optional[str] = None

class PurchaseCreate(BaseModel):
    customer_id: str = Field(..., min_length=1)
    items: List[PurchaseItem] = Field(..., min_items=1)

class Purchase(BaseModel):
    purchase_id: str
    customer_id: str
    items: List[PurchaseItem]
    timestamp: str
    total_amount: float
    status: str = "pending"

class CustomerPurchaseHistory(BaseModel):
    customer_id: str
    purchases: List[Purchase]
    total_purchases: int

# Category Models
class Category(BaseModel):
    id: str
    name: str
    slug: str
    description: Optional[str] = None
    created_at: str

class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = None

class CategoryUpdate(BaseModel):
    name: Optional[str] = Field(None, min_length=1, max_length=100)
    description: Optional[str] = None

# Order Status Model
class OrderStatusUpdate(BaseModel):
    status: str = Field(..., pattern="^(pending|processing|shipped|delivered|cancelled)$")

# NEW: Models for integrated admin panel
class AdminAuthCookie(BaseModel):
    admin_auth: str

class AdminPanelStats(BaseModel):
    total_products: int
    total_orders: int
    total_revenue: str

class FileUpload(BaseModel):
    filename: str
    content_type: str
    size: int

    @validator('content_type')
    def validate_image_type(cls, v):
        allowed_types = ['image/jpeg', 'image/png', 'image/webp', 'image/jpg']
        if v not in allowed_types:
            raise ValueError(f'File type {v} not allowed. Allowed types: {allowed_types}')
        return v

    @validator('size')
    def validate_file_size(cls, v):
        max_size = 10 * 1024 * 1024  # 10MB
        if v > max_size:
            raise ValueError(f'File size {v} exceeds maximum size {max_size}')
        return v
    
class UserCreate(BaseModel):
    email: str = Field(..., pattern=r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
    password: str = Field(..., min_length=6)

class UserLogin(BaseModel):
    email: str = Field(..., pattern=r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")
    password: str = Field(..., min_length=1)

class UserResponse(BaseModel):
    email: str
    created_at: str
    order_history: List[str] = []

class UserAuthCookie(BaseModel):
    user_auth: str    