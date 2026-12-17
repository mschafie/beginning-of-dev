import json
import uuid
import shutil
import os
import base64
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from fastapi import (
    FastAPI, HTTPException, Request, status, 
    Form, UploadFile, File, Response, Depends, Security
)
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.openapi.utils import get_openapi
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from auth import (
    create_admin, delete_admin, get_admin, verify_password, load_admins,
    create_user, get_user, verify_user, verify_user_cookie, create_user_auth_token,
    verify_admin_cookie, create_admin_auth_token, get_user_stats, delete_user,
    load_users, save_users
)
from models import (
    AdminCreate, AdminResponse, Product, ProductCreate, ProductUpdate,
    Purchase, PurchaseCreate, UserCreate, UserLogin
)

# Import Stripe and Email services
from stripe_service import (
    create_checkout_session,
    retrieve_checkout_session,
    get_publishable_key
)
from email_service import (
    send_order_confirmation,
    send_welcome_email
)
from config import APP_URL

# ============= SECURITY SETUP =============
security = HTTPBasic()

def verify_admin_access(credentials: HTTPBasicCredentials = Depends(security)):
    """Verify admin credentials for sensitive endpoints"""
    admin = get_admin(credentials.username)
    if not admin:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid admin credentials",
            headers={"WWW-Authenticate": "Basic"}
        )
    
    if not verify_password(credentials.password, admin["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid admin credentials",
            headers={"WWW-Authenticate": "Basic"}
        )
    
    return credentials.username

def verify_admin_cookie_access(request: Request):
    """Verify admin via cookie for web endpoints"""
    if not is_admin_authenticated(request):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Admin authentication required"
        )
    return get_current_admin(request)

# ============= CUSTOM OPENAPI CONFIGURATION =============

def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    
    openapi_schema = get_openapi(
        title="Huckberry E-commerce API",
        version="2.2.0",  # Updated version
        description="Complete e-commerce platform with admin panel and customer features",
        routes=app.routes,
    )
    
    # Define tags for better organization
    openapi_schema["tags"] = [
        {
            "name": "Frontend Pages",
            "description": "Customer-facing HTML pages for the store"
        },
        {
            "name": "Customer API",
            "description": "APIs for customer interactions (search, products, purchases)"
        },
        {
            "name": "Admin Panel",
            "description": "Admin features integrated in main site"
        },
        {
            "name": "User Authentication",
            "description": "User registration and login with extended profile"
        },
        {
            "name": "Product Management",
            "description": "Product CRUD operations (Admin only)"
        },
        {
            "name": "Category Management",
            "description": "Product category management (Admin only)"
        },
        {
            "name": "Order Management",
            "description": "Purchase/order management (Admin only)"
        },
        {
            "name": "Product Variants",
            "description": "Product size/color variant management"
        },
        {
            "name": "User Management",
            "description": "User account management (Admin only)"
        },
        {
            "name": "Admin Management",
            "description": "Admin user management (Super Admin only)"
        }
    ]
    
    app.openapi_schema = openapi_schema
    return app.openapi_schema

# ============= INITIALIZE APP =============

app = FastAPI(
    title="Huckberry E-commerce",
    version="2.2.0",  # Updated version
)

app.openapi = custom_openapi

app.mount("/static", StaticFiles(directory="public"), name="static")
templates = Jinja2Templates(directory="templates")

# ============= CUSTOM ERROR HANDLERS =============

@app.exception_handler(404)
async def not_found_handler(request: Request, exc: HTTPException):
    """Custom 404 error page"""
    user_context = get_user_context(request) if 'get_user_context' in dir() else {"user_email": None, "user_first_name": ""}
    
    # Check if it's an API request
    if request.url.path.startswith("/api/"):
        return JSONResponse(
            status_code=404,
            content={"detail": "Not Found", "path": str(request.url.path)}
        )
    
    # Return HTML error page for web requests
    return templates.TemplateResponse("public/404.html", {
        "request": request,
        "user_email": user_context.get("user_email") if isinstance(user_context, dict) else None,
        "user_first_name": user_context.get("user_first_name") if isinstance(user_context, dict) else ""
    }, status_code=404)

@app.exception_handler(500)
async def internal_error_handler(request: Request, exc: Exception):
    """Custom 500 error page"""
    # Check if it's an API request
    if request.url.path.startswith("/api/"):
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal Server Error"}
        )
    
    return templates.TemplateResponse("public/error.html", {
        "request": request,
        "error_code": 500,
        "error_message": "Internal Server Error",
        "user_email": None,
        "user_first_name": ""
    }, status_code=500)

PRODUCTS_FILE = Path("data/products.json")
CATEGORIES_FILE = Path("data/categories.json")
PURCHASES_FILE = Path("data/purchases.json")

# ============= DATA LOADING FUNCTIONS =============

def load_products() -> dict:
    """Load products from JSON file"""
    if not PRODUCTS_FILE.exists(): 
        return {}
    
    try:
        with open(PRODUCTS_FILE, "r", encoding="utf-8") as f: 
            products = json.load(f)
    except:
        products = {}
    
    if isinstance(products, list):
        products = {f"prod_{i}": prod for i, prod in enumerate(products)}
    elif not isinstance(products, dict):
        products = {}
    
    return products

def save_products(products: dict) -> None:
    """Save products to JSON file"""
    with open(PRODUCTS_FILE, "w", encoding="utf-8") as f: 
        json.dump(products, f, indent=2, ensure_ascii=False)

def load_categories() -> list:
    """Load categories from JSON file"""
    if not CATEGORIES_FILE.exists():
        default_categories = [
            {"id": "cat_1", "name": "Hiking", "slug": "hiking", "description": "Hiking gear"},
            {"id": "cat_2", "name": "Camping", "slug": "camping", "description": "Camping essentials"},
            {"id": "cat_3", "name": "Jackets", "slug": "jackets", "description": "Outerwear"},
            {"id": "cat_4", "name": "Tops", "slug": "tops", "description": "Shirts and tops"},
            {"id": "cat_5", "name": "Bottoms", "slug": "bottoms", "description": "Pants and shorts"},
        ]
        save_categories(default_categories)
        return default_categories
    
    try:
        with open(CATEGORIES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except:
        save_categories([])
        return []
    
    if isinstance(data, dict):
        return list(data.values())
    elif isinstance(data, list):
        return data
    else:
        return []

def save_categories(categories: list) -> None:
    """Save categories to JSON file"""
    with open(CATEGORIES_FILE, "w", encoding="utf-8") as f:
        json.dump(categories, f, indent=2, ensure_ascii=False)

def load_purchases() -> list:
    """Load purchases from JSON file - simple and safe"""
    if not PURCHASES_FILE.exists():
        return []
    
    try:
        with open(PURCHASES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            # Ensure we always return a list
            return data if isinstance(data, list) else []
    except (json.JSONDecodeError, FileNotFoundError):
        # If file is corrupted or missing, reset it
        save_purchases([])
        return []
    except Exception:
        # Any other error, return empty list
        return []

def save_purchases(purchases: list) -> None:
    """Save purchases to JSON file - simple and safe"""
    # Ensure we're saving a list
    if not isinstance(purchases, list):
        purchases = []
    
    # Ensure data directory exists
    PURCHASES_FILE.parent.mkdir(exist_ok=True)
    
    with open(PURCHASES_FILE, "w", encoding="utf-8") as f:
        json.dump(purchases, f, indent=2)

# ============= AUTHENTICATION FUNCTIONS =============

def is_admin_authenticated(request: Request) -> bool:
    """Check if user is authenticated as admin via cookie"""
    admin_auth = request.cookies.get("admin_auth")
    if admin_auth:
        result = verify_admin_cookie(admin_auth)
        return result is not None
    return False

def get_current_admin(request: Request) -> Optional[str]:
    """Get current admin username if authenticated"""
    admin_auth = request.cookies.get("admin_auth")
    if admin_auth:
        result = verify_admin_cookie(admin_auth)
        if result:
            return result[0]  # Returns (username, password) tuple
    return None

def is_user_authenticated(request: Request) -> bool:
    """Check if user is authenticated via cookie"""
    user_auth = request.cookies.get("user_auth")
    if user_auth:
        return verify_user_cookie(user_auth) is not None
    return False

def get_current_user(request: Request) -> Optional[str]:
    """Get current user email if authenticated"""
    user_auth = request.cookies.get("user_auth")
    if user_auth:
        return verify_user_cookie(user_auth)
    return None

def get_user_context(request: Request) -> dict:
    """Get user context for all pages"""
    user_email = get_current_user(request)
    user_first_name = ""
    
    if user_email:
        user_data = get_user(user_email)
        if user_data:
            user_first_name = user_data.get("first_name", "")
    
    return {
        "user_email": user_email,
        "user_first_name": user_first_name
    }

# ============= FRONTEND ROUTES =============

@app.get("/", 
         response_class=HTMLResponse,
         tags=["Frontend Pages"],
         summary="Home page",
         description="Main landing page with featured products")
async def home_page(request: Request):
    all_products = load_products()
    featured_products = [p for p in all_products.values() if p.get("featured", False)]
    
    user_context = get_user_context(request)
    
    return templates.TemplateResponse("public/home.html", {
        "request": request,
        "products": featured_products,
        **user_context
    })

@app.get("/category", 
         response_class=HTMLResponse,
         tags=["Frontend Pages"],
         summary="Category/shop page",
         description="Product listing page with filtering by category")
async def category_page(request: Request, category: str = None, q: str = None):
    products_list = list(load_products().values())
    categories_list = load_categories()
    
    user_context = get_user_context(request)
    
    return templates.TemplateResponse("public/category.html", {
        "request": request, 
        "products": products_list,
        "categories": categories_list,
        "current_category": category, 
        "current_query": q,
        **user_context
    })

@app.get("/product/{product_id}", 
         response_class=HTMLResponse,
         tags=["Frontend Pages"],
         summary="Product details page",
         description="Detailed product view with variants and add to cart")
async def product_details_page(request: Request, product_id: str):
    product = load_products().get(product_id)
    if not product: 
        raise HTTPException(404, "Product not found")
    
    user_context = get_user_context(request)
    
    return templates.TemplateResponse("public/product_details.html", {
        "request": request, 
        "product": product,
        **user_context
    })

@app.get("/cart", 
         response_class=HTMLResponse,
         tags=["Frontend Pages"],
         summary="Shopping cart page")
async def cart_page(request: Request):
    user_context = get_user_context(request)
    return templates.TemplateResponse("public/cart.html", {
        "request": request,
        **user_context
    })

@app.get("/checkout", 
         response_class=HTMLResponse,
         tags=["Frontend Pages"],
         summary="Checkout page")
async def checkout_page(request: Request):
    # Check if user is logged in
    user_email = get_current_user(request)
    
    if not user_email:
        # Redirect to login with return URL
        return RedirectResponse(f"/account?redirect=/checkout&message=Please login to checkout", status_code=303)
    
    user_context = get_user_context(request)
    return templates.TemplateResponse("public/checkout.html", {
        "request": request,
        **user_context
    })

# ============= USER AUTHENTICATION ROUTES =============

@app.get("/account", 
         response_class=HTMLResponse,
         tags=["User Authentication"],
         summary="Customer account page")
async def account_page(request: Request):
    # Check if admin is logged in - redirect to admin panel
    if is_admin_authenticated(request):
        return RedirectResponse("/admin-panel", status_code=303)
    
    # Check if user is logged in
    user_email = get_current_user(request)
    
    if user_email:
        # Load user data
        user_data = get_user(user_email)
        
        if not user_data:
            # User doesn't exist in database, clear cookie and redirect
            response = RedirectResponse("/account", status_code=303)
            response.delete_cookie(key="user_auth")
            return response
        
        # Get user stats
        stats = get_user_stats(user_email)
        
        return templates.TemplateResponse("public/accounts.html", {
            "request": request,
            "user_email": user_email,
            "user_first_name": user_data.get("first_name", ""),
            "user_last_name": user_data.get("last_name", ""),
            "total_orders": stats.get("total_orders", 0),
            "wishlist_count": stats.get("wishlist_count", 0),
            "member_since": stats.get("member_since", "Recently"),
            "is_authenticated": True
        })
    else:
        # User is not logged in, show login/register form
        return templates.TemplateResponse("public/accounts.html", {
            "request": request,
            "user_email": None,
            "is_authenticated": False
        })

@app.post("/account/register",
          tags=["User Authentication"],
          summary="Register new user with extended profile")
async def register_user(
    request: Request,
    email: str = Form(None),
    password: str = Form(None),
    first_name: str = Form(None),
    last_name: str = Form(None),
    newsletter: bool = Form(False)
):
    try:
        # First, try to get form data from request
        form_data = await request.form()
        
        # If form_data is empty, try to parse as JSON
        if not form_data:
            try:
                body = await request.json()
                email = body.get("email") or email
                password = body.get("password") or password
                first_name = body.get("first_name") or first_name or ""
                last_name = body.get("last_name") or last_name or ""
                newsletter = body.get("newsletter") or newsletter or False
            except json.JSONDecodeError:
                # Empty body - throw error
                return templates.TemplateResponse("public/accounts.html", {
                    "request": request,
                    "error": "No data provided",
                    "is_authenticated": False
                }, status_code=400)
        else:
            # Get from form data
            email = form_data.get("email") or email
            password = form_data.get("password") or password
            first_name = form_data.get("first_name") or first_name or ""
            last_name = form_data.get("last_name") or last_name or ""
            newsletter = form_data.get("newsletter") == "on" or newsletter
        
        # Validate required fields
        if not email or not password:
            return templates.TemplateResponse("public/accounts.html", {
                "request": request,
                "error": "Email and password are required",
                "is_authenticated": False
            }, status_code=400)
        
        # Check password length
        if len(password) < 6:
            return templates.TemplateResponse("public/accounts.html", {
                "request": request,
                "error": "Password must be at least 6 characters",
                "is_authenticated": False
            }, status_code=400)
        
        # Create user with extended info
        create_user(email, password, first_name, last_name)
        
        # Send welcome email
        send_welcome_email(to_email=email, first_name=first_name)
        
        # Update preferences if newsletter was checked
        if newsletter:
            from auth import update_user_preferences
            update_user_preferences(email, {"newsletter": True})
        
        # Create auth token and set cookie
        auth_token = create_user_auth_token(email, password)
        
        redirect_response = RedirectResponse("/account", status_code=303)
        redirect_response.set_cookie(
            key="user_auth",
            value=auth_token,
            httponly=True,
            max_age=30*24*60*60,  # 30 days
            secure=False
        )
        return redirect_response
    except ValueError as e:
        # Handle duplicate email or other validation errors
        return templates.TemplateResponse("public/accounts.html", {
            "request": request,
            "error": str(e),
            "is_authenticated": False
        }, status_code=400)
    except Exception as e:
        # Log the error for debugging
        print(f"Registration error: {str(e)}")
        return templates.TemplateResponse("public/accounts.html", {
            "request": request,
            "error": "Registration failed. Please try again.",
            "is_authenticated": False
        }, status_code=500)

@app.post("/account/login",
          tags=["User Authentication"],
          summary="Login user")
async def login_user(
    request: Request,
    email: str = Form(None),
    password: str = Form(None)
):
    try:
        # First, try to get form data from request
        form_data = await request.form()
        
        # If form_data is empty, try to parse as JSON
        if not form_data:
            try:
                body = await request.json()
                email = body.get("email") or email
                password = body.get("password") or password
            except json.JSONDecodeError:
                # Empty body - throw error
                return templates.TemplateResponse("public/accounts.html", {
                    "request": request,
                    "error": "No data provided",
                    "is_authenticated": False
                }, status_code=400)
        else:
            # Get from form data
            email = form_data.get("email") or email
            password = form_data.get("password") or password
        
        # Validate required fields
        if not email or not password:
            return templates.TemplateResponse("public/accounts.html", {
                "request": request,
                "error": "Email and password are required",
                "is_authenticated": False
            }, status_code=400)
        
        # Verify user credentials
        if verify_user(email, password):
            # Update user's last login
            user_data = get_user(email)
            if user_data:
                from auth import update_user_profile
                update_user_profile(email, last_login=datetime.now().isoformat())
            
            # Create auth token and set cookie
            auth_token = create_user_auth_token(email, password)
            
            redirect_response = RedirectResponse("/account", status_code=303)
            redirect_response.set_cookie(
                key="user_auth",
                value=auth_token,
                httponly=True,
                max_age=30*24*60*60,  # 30 days
                secure=False
            )
            return redirect_response
        else:
            return templates.TemplateResponse("public/accounts.html", {
                "request": request,
                "error": "Invalid email or password",
                "is_authenticated": False
            }, status_code=401)
    except Exception as e:
        # Log the error for debugging
        print(f"Login error: {str(e)}")
        return templates.TemplateResponse("public/accounts.html", {
            "request": request,
            "error": "Login failed. Please try again.",
            "is_authenticated": False
        }, status_code=500)

@app.post("/account/logout",
          tags=["User Authentication"],
          summary="Logout user")
@app.get("/account/logout",
          tags=["User Authentication"],
          summary="Logout user via GET")
async def logout_user(request: Request):
    """Handle user logout via POST or GET - redirects to page that clears cart"""
    redirect_response = RedirectResponse("/logout-complete", status_code=303)
    redirect_response.delete_cookie(key="user_auth")
    redirect_response.delete_cookie(key="admin_auth")  # Clear both cookies
    return redirect_response

@app.get("/logout-complete",
         response_class=HTMLResponse,
         tags=["User Authentication"],
         summary="Logout completion page that clears cart")
async def logout_complete_page(request: Request):
    """Page that clears localStorage cart and redirects to home"""
    return HTMLResponse(content="""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Logging out...</title>
        <style>
            body {
                background: #0f1115;
                color: white;
                font-family: system-ui, sans-serif;
                display: flex;
                justify-content: center;
                align-items: center;
                height: 100vh;
                margin: 0;
            }
            .logout-message {
                text-align: center;
            }
            .spinner {
                border: 3px solid #333;
                border-top: 3px solid #D4A373;
                border-radius: 50%;
                width: 40px;
                height: 40px;
                animation: spin 1s linear infinite;
                margin: 0 auto 20px;
            }
            @keyframes spin {
                0% { transform: rotate(0deg); }
                100% { transform: rotate(360deg); }
            }
        </style>
    </head>
    <body>
        <div class="logout-message">
            <div class="spinner"></div>
            <p>Logging you out...</p>
        </div>
        <script>
            // Clear cart from localStorage
            localStorage.removeItem('cart');
            
            // Redirect to home page after brief delay
            setTimeout(function() {
                window.location.href = '/';
            }, 500);
        </script>
    </body>
    </html>
    """)

@app.get("/api/check-auth",
         tags=["User Authentication"],
         summary="Check if user is authenticated")
async def check_auth(request: Request):
    """Simple endpoint to check if user is authenticated (not admin)"""
    # Check if admin - admins are not regular users
    if is_admin_authenticated(request):
        return JSONResponse(
            status_code=401,
            content={"authenticated": False, "is_admin": True}
        )
    
    user_email = get_current_user(request)
    if user_email:
        user_data = get_user(user_email)
        return {
            "authenticated": True, 
            "email": user_email,
            "first_name": user_data.get("first_name", "") if user_data else ""
        }
    return JSONResponse(
        status_code=401,
        content={"authenticated": False}
    )

# ============= INTEGRATED ADMIN PANEL ROUTES =============

@app.get("/admin-panel", 
         response_class=HTMLResponse,
         tags=["Admin Panel"],
         summary="Integrated admin panel in main site")
async def admin_panel_page(request: Request):
    # Check if user wants to log in
    login_attempt = request.query_params.get("admin_login")
    
    if login_attempt == "true":
        # Show login form
        return templates.TemplateResponse("public/admin_login.html", {
            "request": request
        })
    
    # Check if already authenticated
    if is_admin_authenticated(request):
        # Load admin data
        products = load_products()
        purchases = load_purchases()
        categories = load_categories()
        admins_data = load_admins()
        admins_list = [{"username": username} for username in admins_data.keys()]
        users_data = load_users()
        users_list = [{"email": email, "first_name": data.get("first_name", "")} 
                     for email, data in users_data.items()]
        
        total_revenue = sum(p.get("total_amount", 0) for p in purchases)
        
        stats = {
            "total_products": len(products),
            "total_orders": len(purchases),
            "total_revenue": f"{total_revenue:.2f}",
            "total_users": len(users_data)
        }
        
        recent_orders = sorted(purchases, key=lambda x: x.get("timestamp", ""), reverse=True)[:10]
        
        return templates.TemplateResponse("public/admin_panel.html", {
            "request": request,
            "stats": stats,
            "recent_orders": recent_orders,
            "products": list(products.values()),
            "categories": categories,
            "admins": admins_list,
            "users": users_list,
            "orders": purchases,
            "current_admin": get_current_admin(request)
        })
    
    # Not authenticated, redirect to login
    return RedirectResponse("/admin-panel?admin_login=true", status_code=303)

@app.post("/admin-panel/login", 
          tags=["Admin Panel"],
          summary="Admin login from main site")
async def admin_panel_login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...)
):
    """Handle admin login from integrated panel"""
    # If already logged in as admin, redirect to admin panel
    if is_admin_authenticated(request):
        return RedirectResponse(url="/admin-panel", status_code=303)
    
    try:
        # Check if admin exists
        admin = get_admin(username)
        
        if not admin:
            return templates.TemplateResponse("public/admin_login.html", {
                "request": request,
                "error": "Invalid username or password",
                "username": username
            }, status_code=401)
        
        # Verify password
        if not verify_password(password, admin["password_hash"]):
            return templates.TemplateResponse("public/admin_login.html", {
                "request": request,
                "error": "Invalid username or password",
                "username": username
            }, status_code=401)
        
        # Login successful - create auth token
        auth_token = create_admin_auth_token(username, password)
        
        # Create redirect response
        response = RedirectResponse(url="/admin-panel", status_code=303)
        response.set_cookie(
            key="admin_auth",
            value=auth_token,
            httponly=True,
            max_age=8*60*60,  # 8 hours
            secure=False,
            samesite="lax"
        )
        
        return response
        
    except Exception as e:
        return templates.TemplateResponse("public/admin_login.html", {
            "request": request,
            "error": "An error occurred during login. Please try again.",
            "username": username
        }, status_code=500)

@app.post("/admin-panel/logout", 
          tags=["Admin Panel"],
          summary="Admin logout from main site")
async def admin_panel_logout(request: Request, response: Response):
    redirect_response = RedirectResponse("/", status_code=303)
    redirect_response.delete_cookie(key="admin_auth")
    return redirect_response

@app.post("/admin-panel/update-order-status")
async def update_order_status_simple(
    request: Request,
    order_id: str = Form(...),
    status: str = Form(...)
):
    # Check if admin is logged in via cookie
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    # Update the order status
    purchases = load_purchases()
    for purchase in purchases:
        if purchase.get("purchase_id") == order_id:
            purchase["status"] = status
            break
    
    save_purchases(purchases)
    return RedirectResponse(url="/admin-panel#orders", status_code=303)

# ============= ADMIN PRODUCT MANAGEMENT =============

@app.post("/admin-panel/products/create", 
          tags=["Product Management"],
          summary="Create product from admin panel")
async def create_product_admin_panel(
    request: Request,
    name: str = Form(...),
    price: float = Form(...),
    description: str = Form(...),
    stock: int = Form(...),
    categories: str = Form(...),
    featured: bool = Form(False),
    available_sizes: str = Form("S,M,L,XL"),
    available_colors: str = Form("Forest Green,Black,Navy Blue"),
    main_image: UploadFile = File(...),
    additional_images: List[UploadFile] = File([]),
    variant_size: List[str] = Form([]),
    variant_color: List[str] = Form([]),
    variant_stock: List[str] = Form([])
):
    # Check admin authentication
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    # Save main image
    if main_image.filename:
        image_filename = f"{uuid.uuid4().hex[:8]}_{main_image.filename}"
    else:
        image_filename = f"{uuid.uuid4().hex[:8]}_product.jpg"
    
    image_path = Path("public") / image_filename
    with open(image_path, "wb") as buffer:
        shutil.copyfileobj(main_image.file, buffer)
    
    # Save additional images
    additional_filenames = []
    for img in additional_images:
        if img.filename:
            additional_filename = f"{uuid.uuid4().hex[:8]}_{img.filename}"
            additional_path = Path("public") / additional_filename
            with open(additional_path, "wb") as buffer:
                shutil.copyfileobj(img.file, buffer)
            additional_filenames.append(additional_filename)
    
    # Process sizes and colors
    sizes_list = [s.strip() for s in available_sizes.split(",") if s.strip()]
    colors_list = [c.strip() for c in available_colors.split(",") if c.strip()]
    
    # Process variants
    variants = []
    for i in range(len(variant_size)):
        if i < len(variant_color) and i < len(variant_stock):
            try:
                stock_val = int(variant_stock[i]) if variant_stock[i] else 0
            except:
                stock_val = 0
                
            variants.append({
                "size": variant_size[i],
                "color": variant_color[i],
                "stock": stock_val,
                "sku": f"{uuid.uuid4().hex[:8]}"
            })
    
    # Create product
    products = load_products()
    product_id = f"prod_{uuid.uuid4().hex[:8]}"
    
    new_product = {
        "id": product_id,
        "name": name,
        "price": float(price),
        "description": description,
        "stock": int(stock),
        "categories": [c.strip() for c in categories.split(",")],
        "main_image": image_filename,
        "additional_images": additional_filenames,
        "featured": featured,
        "available_sizes": sizes_list if sizes_list else ["S", "M", "L", "XL"],
        "available_colors": colors_list if colors_list else ["Forest Green", "Black", "Navy Blue"],
        "variants": variants,
        "created_at": datetime.now().isoformat()
    }
    
    products[product_id] = new_product
    save_products(products)
    
    return RedirectResponse("/admin-panel", status_code=303)

@app.post("/admin-panel/products/{product_id}/delete",
          tags=["Product Management"],
          summary="Delete product from admin panel")
async def delete_product_admin_panel(
    request: Request, 
    product_id: str
):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    products = load_products()
    if product_id in products:
        del products[product_id]
        save_products(products)
    
    return RedirectResponse("/admin-panel", status_code=303)

# ============= SECURE ADMIN API ENDPOINTS (HTTP Basic Auth) =============

@app.delete("/api/admin/products/{product_id}",
           tags=["Product Management"],
           summary="Delete product (Admin only)",
           description="Delete a product - Requires HTTP Basic Auth")
async def delete_product_api(
    product_id: str,
    admin_username: str = Depends(verify_admin_access)
):
    """Delete product via API - Admin only"""
    products = load_products()
    
    if product_id not in products:
        raise HTTPException(status_code=404, detail="Product not found")
    
    # Delete product images from filesystem
    product = products[product_id]
    
    # Delete main image
    if "main_image" in product and product["main_image"]:
        main_image_path = Path("public") / product["main_image"]
        if main_image_path.exists():
            main_image_path.unlink()
    
    # Delete additional images
    for image_filename in product.get("additional_images", []):
        image_path = Path("public") / image_filename
        if image_path.exists():
            image_path.unlink()
    
    # Delete product from data
    del products[product_id]
    save_products(products)
    
    return {"message": f"Product {product_id} deleted successfully", "admin": admin_username}

@app.put("/api/admin/products/{product_id}",
        tags=["Product Management"],
        summary="Update product details (Admin only)",
        description="Update product information - Requires HTTP Basic Auth")
async def update_product_api(
    product_id: str,
    product_update: ProductUpdate,
    admin_username: str = Depends(verify_admin_access)
):
    """Update product details via API - Admin only"""
    products = load_products()
    
    if product_id not in products:
        raise HTTPException(status_code=404, detail="Product not found")
    
    # Get existing product
    existing_product = products[product_id]
    
    # Update fields (only if provided)
    update_data = product_update.dict(exclude_unset=True)
    
    for field, value in update_data.items():
        if value is not None:
            existing_product[field] = value
    
    # Update timestamp
    existing_product["updated_at"] = datetime.now().isoformat()
    
    # Save updated product
    products[product_id] = existing_product
    save_products(products)
    
    return {
        "message": f"Product {product_id} updated successfully",
        "product": existing_product,
        "admin": admin_username
    }

@app.post("/api/admin/products/{product_id}/image",
         tags=["Product Management"],
         summary="Update product image (Admin only)",
         description="Upload new product image - Requires HTTP Basic Auth")
async def update_product_image(
    product_id: str,
    image: UploadFile = File(...),
    admin_username: str = Depends(verify_admin_access)
):
    """Update product main image - Admin only"""
    products = load_products()
    
    if product_id not in products:
        raise HTTPException(status_code=404, detail="Product not found")
    
    # Save new image
    image_filename = f"{uuid.uuid4().hex[:8]}_{image.filename}" if image.filename else f"{uuid.uuid4().hex[:8]}_product.jpg"
    image_path = Path("public") / image_filename
    
    with open(image_path, "wb") as buffer:
        shutil.copyfileobj(image.file, buffer)
    
    # Delete old image if exists
    product = products[product_id]
    if "main_image" in product and product["main_image"]:
        old_image_path = Path("public") / product["main_image"]
        if old_image_path.exists():
            old_image_path.unlink()
    
    # Update product with new image
    product["main_image"] = image_filename
    product["updated_at"] = datetime.now().isoformat()
    
    products[product_id] = product
    save_products(products)
    
    return {
        "message": f"Product image updated for {product_id}",
        "image_url": f"/static/{image_filename}",
        "admin": admin_username
    }

# ============= USER MANAGEMENT (Admin only) =============

@app.delete("/api/admin/users/{user_email}",
           tags=["User Management"],
           summary="Delete user account (Admin only)",
           description="Delete a user account - Requires HTTP Basic Auth")
async def delete_user_api(
    user_email: str,
    admin_username: str = Depends(verify_admin_access)
):
    """Delete user account - Admin only"""
    try:
        # Check if user exists
        user_data = get_user(user_email)
        if not user_data:
            raise HTTPException(status_code=404, detail="User not found")
        
        # Delete user
        delete_user(user_email)
        
        return {
            "message": f"User {user_email} deleted successfully",
            "admin": admin_username
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete user: {str(e)}")

@app.get("/api/admin/users",
        tags=["User Management"],
        summary="Get all users (Admin only)",
        description="Get list of all registered users - Requires HTTP Basic Auth")
async def get_all_users(
    admin_username: str = Depends(verify_admin_access)
):
    """Get all users - Admin only"""
    users = load_users()
    
    # Return safe user data (without password hash)
    safe_users = []
    for email, user_data in users.items():
        safe_user = {
            "email": email,
            "first_name": user_data.get("first_name", ""),
            "last_name": user_data.get("last_name", ""),
            "created_at": user_data.get("created_at", ""),
            "last_login": user_data.get("last_login", ""),
            "total_orders": len(user_data.get("order_history", [])),
            "wishlist_count": len(user_data.get("wishlist", []))
        }
        safe_users.append(safe_user)
    
    return {
        "users": safe_users,
        "total": len(safe_users),
        "admin": admin_username
    }

# ============= ADMIN MANAGEMENT (Super Admin only) =============

@app.delete("/api/admin/admins/{username}",
           tags=["Admin Management"],
           summary="Delete admin account (Super Admin only)",
           description="Delete an admin account - Requires HTTP Basic Auth")
async def delete_admin_api(
    username: str,
    admin_username: str = Depends(verify_admin_access)
):
    """Delete admin account - Super Admin only"""
    # Prevent self-deletion
    if username == admin_username:
        raise HTTPException(status_code=400, detail="Cannot delete your own account")
    
    # Check if admin exists
    admin = get_admin(username)
    if not admin:
        raise HTTPException(status_code=404, detail="Admin not found")
    
    # Delete admin
    delete_admin(username)
    
    return {
        "message": f"Admin {username} deleted successfully",
        "deleted_by": admin_username
    }

@app.get("/api/admin/admins",
        tags=["Admin Management"],
        summary="Get all admins (Admin only)",
        description="Get list of all admin accounts - Requires HTTP Basic Auth")
async def get_all_admins(
    admin_username: str = Depends(verify_admin_access)
):
    """Get all admins - Admin only"""
    admins = load_admins()
    
    safe_admins = []
    for username, admin_data in admins.items():
        safe_admins.append({
            "username": username,
            "created_at": admin_data.get("created_at", ""),
            "last_login": admin_data.get("last_login", "")
        })
    
    return {
        "admins": safe_admins,
        "total": len(safe_admins),
        "current_admin": admin_username
    }

# ============= SECURE API: CATEGORY MANAGEMENT (HTTP Basic Auth) =============

@app.post("/api/admin/categories",
         tags=["Category Management"],
         summary="Create category (Admin only)",
         description="Create a new category - Requires HTTP Basic Auth")
async def create_category_api(
    name: str,
    description: str = None,
    admin_username: str = Depends(verify_admin_access)
):
    """Create a new category - Admin only"""
    categories = load_categories()
    category_id = f"cat_{uuid.uuid4().hex[:8]}"
    
    new_category = {
        "id": category_id,
        "name": name,
        "slug": name.lower().replace(" ", "-"),
        "description": description or "",
        "created_at": datetime.now().isoformat()
    }
    
    categories.append(new_category)
    save_categories(categories)
    
    return {
        "message": "Category created successfully",
        "category": new_category,
        "admin": admin_username
    }

@app.delete("/api/admin/categories/{category_id}",
           tags=["Category Management"],
           summary="Delete category (Admin only)",
           description="Delete a category - Requires HTTP Basic Auth")
async def delete_category_api(
    category_id: str,
    admin_username: str = Depends(verify_admin_access)
):
    """Delete a category - Admin only"""
    categories = load_categories()
    original_count = len(categories)
    categories = [cat for cat in categories if isinstance(cat, dict) and cat.get("id") != category_id]
    
    if len(categories) == original_count:
        raise HTTPException(status_code=404, detail="Category not found")
    
    save_categories(categories)
    
    return {
        "message": f"Category {category_id} deleted successfully",
        "admin": admin_username
    }

@app.get("/api/admin/categories",
        tags=["Category Management"],
        summary="Get all categories (Admin only)",
        description="Get list of all categories - Requires HTTP Basic Auth")
async def get_all_categories_api(
    admin_username: str = Depends(verify_admin_access)
):
    """Get all categories - Admin only"""
    categories = load_categories()
    
    return {
        "categories": categories,
        "total": len(categories),
        "admin": admin_username
    }

# ============= SECURE API: ORDER MANAGEMENT (HTTP Basic Auth) =============

@app.put("/api/admin/orders/{order_id}/status",
        tags=["Order Management"],
        summary="Update order status (Admin only)",
        description="Update order status - Requires HTTP Basic Auth")
async def update_order_status_api(
    order_id: str,
    status: str,
    admin_username: str = Depends(verify_admin_access)
):
    """Update order status - Admin only"""
    valid_statuses = ["pending", "processing", "shipped", "delivered", "cancelled"]
    if status not in valid_statuses:
        raise HTTPException(
            status_code=400, 
            detail=f"Invalid status. Must be one of: {', '.join(valid_statuses)}"
        )
    
    purchases = load_purchases()
    order_found = False
    
    for purchase in purchases:
        if purchase.get("purchase_id") == order_id:
            purchase["status"] = status
            purchase["status_updated_at"] = datetime.now().isoformat()
            purchase["status_updated_by"] = admin_username
            order_found = True
            break
    
    if not order_found:
        raise HTTPException(status_code=404, detail="Order not found")
    
    save_purchases(purchases)
    
    return {
        "message": f"Order {order_id} status updated to {status}",
        "order_id": order_id,
        "new_status": status,
        "admin": admin_username
    }

@app.get("/api/admin/orders",
        tags=["Order Management"],
        summary="Get all orders (Admin only)",
        description="Get list of all orders - Requires HTTP Basic Auth")
async def get_all_orders_api(
    admin_username: str = Depends(verify_admin_access),
    status: str = None,
    limit: int = 50
):
    """Get all orders - Admin only"""
    purchases = load_purchases()
    
    # Filter by status if provided
    if status:
        purchases = [p for p in purchases if p.get("status") == status]
    
    # Sort by timestamp (newest first)
    purchases = sorted(purchases, key=lambda x: x.get("timestamp", ""), reverse=True)
    
    # Limit results
    purchases = purchases[:limit]
    
    return {
        "orders": purchases,
        "total": len(purchases),
        "admin": admin_username
    }

@app.get("/api/admin/orders/{order_id}",
        tags=["Order Management"],
        summary="Get order details (Admin only)",
        description="Get details of a specific order - Requires HTTP Basic Auth")
async def get_order_details_api(
    order_id: str,
    admin_username: str = Depends(verify_admin_access)
):
    """Get order details - Admin only"""
    purchases = load_purchases()
    
    for purchase in purchases:
        if purchase.get("purchase_id") == order_id:
            return {
                "order": purchase,
                "admin": admin_username
            }
    
    raise HTTPException(status_code=404, detail="Order not found")

# ============= SECURE API: ADMIN MANAGEMENT (HTTP Basic Auth) =============

@app.post("/api/admin/admins",
         tags=["Admin Management"],
         summary="Create admin account (Admin only)",
         description="Create a new admin account - Requires HTTP Basic Auth")
async def create_admin_api(
    username: str,
    password: str,
    admin_username: str = Depends(verify_admin_access)
):
    """Create a new admin account - Admin only"""
    try:
        create_admin(username, password)
        return {
            "message": f"Admin {username} created successfully",
            "created_by": admin_username
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

# ============= SECURE API: PRODUCT MANAGEMENT (HTTP Basic Auth) =============

@app.post("/api/admin/products",
         tags=["Product Management"],
         summary="Create product (Admin only)",
         description="Create a new product - Requires HTTP Basic Auth")
async def create_product_api(
    name: str,
    price: float,
    description: str = "",
    stock: int = 0,
    categories: str = "",
    featured: bool = False,
    main_image: str = "placeholder.jpg",
    admin_username: str = Depends(verify_admin_access)
):
    """Create a new product - Admin only"""
    products = load_products()
    product_id = f"prod_{uuid.uuid4().hex[:8]}"
    
    new_product = {
        "id": product_id,
        "name": name,
        "price": float(price),
        "description": description,
        "stock": int(stock),
        "categories": [c.strip() for c in categories.split(",") if c.strip()],
        "main_image": main_image,
        "additional_images": [],
        "featured": featured,
        "available_sizes": ["S", "M", "L", "XL"],
        "available_colors": ["Forest Green", "Black", "Navy Blue"],
        "variants": [],
        "created_at": datetime.now().isoformat()
    }
    
    products[product_id] = new_product
    save_products(products)
    
    return {
        "message": "Product created successfully",
        "product": new_product,
        "admin": admin_username
    }

@app.get("/api/admin/products",
        tags=["Product Management"],
        summary="Get all products (Admin only)",
        description="Get list of all products with admin details - Requires HTTP Basic Auth")
async def get_all_products_admin_api(
    admin_username: str = Depends(verify_admin_access)
):
    """Get all products with admin details - Admin only"""
    products = load_products()
    
    return {
        "products": list(products.values()),
        "total": len(products),
        "admin": admin_username
    }

# ============= SECURE API: DASHBOARD STATS (HTTP Basic Auth) =============

@app.get("/api/admin/stats",
        tags=["Admin Panel"],
        summary="Get dashboard statistics (Admin only)",
        description="Get dashboard statistics - Requires HTTP Basic Auth")
async def get_admin_stats_api(
    admin_username: str = Depends(verify_admin_access)
):
    """Get dashboard statistics - Admin only"""
    products = load_products()
    purchases = load_purchases()
    users = load_users()
    admins = load_admins()
    
    total_revenue = sum(p.get("total_amount", 0) for p in purchases)
    pending_orders = len([p for p in purchases if p.get("status") == "pending"])
    
    return {
        "total_products": len(products),
        "total_orders": len(purchases),
        "total_revenue": round(total_revenue, 2),
        "total_users": len(users),
        "total_admins": len(admins),
        "pending_orders": pending_orders,
        "average_order_value": round(total_revenue / len(purchases), 2) if purchases else 0,
        "admin": admin_username
    }

# ============= ADMIN CATEGORY MANAGEMENT =============

@app.post("/admin-panel/categories/create",
          tags=["Category Management"],
          summary="Create category from admin panel")
async def create_category_admin_panel(
    request: Request,
    name: str = Form(...),
    description: str = Form(None)
):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    categories = load_categories()
    category_id = f"cat_{uuid.uuid4().hex[:8]}"
    
    new_category = {
        "id": category_id,
        "name": name,
        "slug": name.lower().replace(" ", "-"),
        "description": description or "",
        "created_at": datetime.now().isoformat()
    }
    
    categories.append(new_category)
    save_categories(categories)
    
    return RedirectResponse("/admin-panel", status_code=303)

@app.post("/admin-panel/categories/{category_id}/delete",
          tags=["Category Management"],
          summary="Delete category from admin panel")
async def delete_category_admin_panel(
    request: Request, 
    category_id: str
):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    categories = load_categories()
    categories = [cat for cat in categories if isinstance(cat, dict) and cat.get("id") != category_id]
    save_categories(categories)
    
    return RedirectResponse("/admin-panel", status_code=303)

# ============= ADMIN ORDER MANAGEMENT =============

@app.post("/admin-panel/orders/{order_id}/status",
          tags=["Order Management"],
          summary="Update order status from admin panel")
async def update_order_status_admin_panel(
    request: Request, 
    order_id: str, 
    status: str = Form(...)
):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    purchases = load_purchases()
    for purchase in purchases:
        if purchase.get("purchase_id") == order_id:
            purchase["status"] = status
            break
    
    save_purchases(purchases)
    return RedirectResponse("/admin-panel", status_code=303)

# ============= ADMIN USER MANAGEMENT =============

@app.post("/admin-panel/admins/create",
          tags=["Admin Panel"],
          summary="Create admin from admin panel")
async def create_admin_admin_panel(
    request: Request, 
    username: str = Form(...), 
    password: str = Form(...)
):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    try:
        create_admin(username, password)
        return RedirectResponse("/admin-panel", status_code=303)
    except ValueError:
        return RedirectResponse("/admin-panel", status_code=303)

@app.post("/admin-panel/admins/{username}/delete",
          tags=["Admin Panel"],
          summary="Delete admin from admin panel")
async def delete_admin_admin_panel(
    request: Request, 
    username: str
):
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    current_admin = get_current_admin(request)
    if current_admin == username:
        # Cannot delete yourself
        return RedirectResponse("/admin-panel", status_code=303)
    
    delete_admin(username)
    return RedirectResponse("/admin-panel", status_code=303)

# ============= WEB ADMIN USER MANAGEMENT =============

@app.post("/admin-panel/users/{user_email}/delete",
          tags=["User Management"],
          summary="Delete user from admin panel")
async def delete_user_admin_panel(
    request: Request, 
    user_email: str
):
    """Delete user from admin panel - requires admin authentication"""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    try:
        # Check if user exists
        user_data = get_user(user_email)
        if not user_data:
            return RedirectResponse("/admin-panel?error=User not found", status_code=303)
        
        # Delete user
        delete_user(user_email)
        
        return RedirectResponse("/admin-panel?message=User deleted successfully", status_code=303)
    except Exception as e:
        return RedirectResponse(f"/admin-panel?error={str(e)}", status_code=303)

@app.post("/admin-panel/products/{product_id}/update",
          tags=["Product Management"],
          summary="Update product from admin panel")
async def update_product_admin_panel(
    request: Request,
    product_id: str,
    name: str = Form(...),
    price: float = Form(...),
    description: str = Form(...),
    stock: int = Form(...),
    categories: str = Form(...),
    featured: bool = Form(False)
):
    """Update product details from admin panel"""
    if not is_admin_authenticated(request):
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    products = load_products()
    
    if product_id not in products:
        return RedirectResponse("/admin-panel?error=Product not found", status_code=303)
    
    # Update product
    product = products[product_id]
    product["name"] = name
    product["price"] = float(price)
    product["description"] = description
    product["stock"] = int(stock)
    product["categories"] = [c.strip() for c in categories.split(",")]
    product["featured"] = featured
    product["updated_at"] = datetime.now().isoformat()
    
    save_products(products)
    
    return RedirectResponse("/admin-panel?message=Product updated successfully", status_code=303)

# ============= CUSTOMER API ROUTES =============

@app.get("/api/search",
         tags=["Customer API"],
         summary="Search products",
         description="Live search for products by name or description")
async def search_products(q: str):
    products = load_products()
    query = q.lower()
    results = []
    
    for product in products.values():
        if query in product.get("name", "").lower() or query in product.get("description", "").lower():
            results.append({
                "id": product.get("id"),
                "name": product.get("name"),
                "price": product.get("price"),
                "image": product.get("main_image")
            })
    
    return results[:10]  # Limit to 10 results

# ============= PRODUCT VARIANTS API =============

@app.get("/api/products/{product_id}/variants",
         tags=["Product Variants"],
         summary="Get product variants",
         description="Get all size/color variants for a product")
async def get_product_variants(product_id: str):
    products = load_products()
    product = products.get(product_id)
    if not product:
        raise HTTPException(404, "Product not found")
    
    variants = product.get("variants", [])
    return variants

@app.get("/api/products/{product_id}/variant",
         tags=["Product Variants"],
         summary="Get specific variant",
         description="Get stock for a specific size/color combination")
async def get_specific_variant(product_id: str, size: str = None, color: str = None):
    products = load_products()
    product = products.get(product_id)
    if not product:
        raise HTTPException(404, "Product not found")
    
    variants = product.get("variants", [])
    
    if size and color:
        for variant in variants:
            if variant.get("size") == size and variant.get("color") == color:
                return variant
        
        # If variant not found but product has general stock
        if product.get("stock", 0) > 0:
            return {"size": size, "color": color, "stock": product.get("stock", 0)}
        else:
            return {"size": size, "color": color, "stock": 0}
    
    return variants

# ============= USER ORDERS API =============

@app.get("/api/my-orders",
         tags=["Customer API"],
         summary="Get current user's orders",
         description="Get orders for the currently logged in user")
async def get_my_orders(request: Request):
    """Get orders for the currently logged in user"""
    user_email = get_current_user(request)
    
    if not user_email:
        return JSONResponse(
            status_code=401,
            content={"error": "Not authenticated"}
        )
    
    purchases = load_purchases()
    my_orders = [p for p in purchases if p.get("customer_id") == user_email]
    return my_orders

# ============= PURCHASE API =============

@app.post("/purchases",
          tags=["Customer API"],
          summary="Create purchase",
          description="Create a new purchase/order from cart items")
async def create_purchase(purchase: PurchaseCreate, request: Request):
    # Verify user is authenticated
    user_email = get_current_user(request)
    if not user_email:
        raise HTTPException(status_code=401, detail="Please login to complete purchase")
    
    # Use authenticated email as customer_id
    purchase.customer_id = user_email
    
    products = load_products()
    purchases = load_purchases()
    
    total_amount = 0
    for item in purchase.items:
        product = products.get(item.product_id)
        if product:
            total_amount += product["price"] * item.quantity
    
    # Decrement stock for each item purchased
    for item in purchase.items:
        product = products.get(item.product_id)
        if product:
            # Check if item has variant (size/color) selection
            selected_size = getattr(item, 'selected_size', None)
            selected_color = getattr(item, 'selected_color', None)
            
            if selected_size and selected_color and product.get("variants"):
                # Update variant stock
                for variant in product.get("variants", []):
                    if variant.get("size") == selected_size and variant.get("color") == selected_color:
                        variant["stock"] = max(0, variant.get("stock", 0) - item.quantity)
                        break
            else:
                # Update general product stock
                product["stock"] = max(0, product.get("stock", 0) - item.quantity)
    
    # Save updated products with decremented stock
    save_products(products)
    
    new_purchase = {
        "purchase_id": f"pur_{uuid.uuid4().hex[:8]}",
        "customer_id": purchase.customer_id,
        "customer_email": user_email,
        "items": [item.dict() for item in purchase.items],
        "timestamp": datetime.now().isoformat(),
        "total_amount": total_amount,
        "status": "pending"
    }
    
    purchases.append(new_purchase)
    save_purchases(purchases)
    
    # If user is logged in, add purchase to their history
    if user_email:
        from auth import load_users, save_users
        users = load_users()
        if user_email in users:
            if "order_history" not in users[user_email]:
                users[user_email]["order_history"] = []
            users[user_email]["order_history"].append(new_purchase["purchase_id"])
            save_users(users)
    
    return {"message": "Purchase created", "purchase_id": new_purchase["purchase_id"]}

@app.get("/purchases/customer/{customer_id}",
         tags=["Customer API"],
         summary="Get customer purchases",
         description="Get purchase history for a customer")
async def get_customer_purchases(customer_id: str, request: Request):
    """Get purchase history for the currently authenticated customer"""
    # Verify the customer is logged in
    user_email = get_current_user(request)
    
    if not user_email:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    # Only return purchases for the logged-in user
    purchases = load_purchases()
    customer_purchases = [p for p in purchases if p.get("customer_id") == user_email]
    return customer_purchases

# ============= ORDER SUCCESS PAGE =============

@app.get("/order-success",
         response_class=HTMLResponse,
         tags=["Frontend Pages"],
         summary="Order success page")
async def order_success_page(request: Request, session_id: str = None, customer_email: str = None, amount_total: float = None):
    user_context = get_user_context(request)
    return templates.TemplateResponse("public/order_success.html", {
        "request": request,
        "session_id": session_id,
        "customer_email": customer_email,
        "amount_total": amount_total,
        **user_context
    })

# ============= STRIPE CHECKOUT ENDPOINTS =============

@app.post("/api/create-checkout-session",
          tags=["Customer API"],
          summary="Create Stripe checkout session")
async def api_create_checkout_session(request: Request):
    """
    Create a Stripe Checkout Session for payment processing.
    """
    user_email = get_current_user(request)
    
    if not user_email:
        return JSONResponse(
            status_code=401,
            content={"error": "Please login to checkout"}
        )
    
    try:
        body = await request.json()
        cart_items = body.get("items", [])
        
        if not cart_items:
            return JSONResponse(
                status_code=400,
                content={"error": "Cart is empty"}
            )
        
        # Get product details for each cart item
        products = load_products()
        enriched_items = []
        
        for item in cart_items:
            product = products.get(item.get("id"))
            if product:
                enriched_items.append({
                    "name": product.get("name", "Product"),
                    "price": product.get("price", 0),
                    "quantity": item.get("quantity", 1),
                    "image": product.get("main_image", ""),
                    "selectedSize": item.get("selectedSize"),
                    "selectedColor": item.get("selectedColor"),
                    "product_id": item.get("id")
                })
        
        if not enriched_items:
            return JSONResponse(
                status_code=400,
                content={"error": "No valid products in cart"}
            )
        
        # Calculate total for metadata
        subtotal = sum(item["price"] * item["quantity"] for item in enriched_items)
        
        # Create Stripe checkout session
        result = create_checkout_session(
            items=enriched_items,
            customer_email=user_email,
            success_url=f"{APP_URL}/checkout/success?session_id={{CHECKOUT_SESSION_ID}}",
            cancel_url=f"{APP_URL}/checkout/cancel",
            metadata={
                "customer_email": user_email,
                "subtotal": str(subtotal),
                "items_json": json.dumps([{
                    "product_id": item["product_id"],
                    "name": item["name"],
                    "quantity": item["quantity"],
                    "price": item["price"],
                    "size": item.get("selectedSize", ""),
                    "color": item.get("selectedColor", "")
                } for item in enriched_items])
            }
        )
        
        if result.get("success"):
            return {
                "success": True,
                "checkout_url": result["checkout_url"],
                "session_id": result["session_id"]
            }
        else:
            return JSONResponse(
                status_code=500,
                content={"error": result.get("error", "Failed to create checkout session")}
            )
            
    except json.JSONDecodeError:
        return JSONResponse(
            status_code=400,
            content={"error": "Invalid JSON body"}
        )
    except Exception as e:
        print(f"Checkout session error: {str(e)}")
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to create checkout session"}
        )


@app.get("/checkout/success",
         response_class=HTMLResponse,
         tags=["Frontend Pages"],
         summary="Stripe checkout success page")
async def stripe_checkout_success(request: Request, session_id: str):
    """
    Handle successful Stripe checkout.
    Retrieves session details, creates order, and sends confirmation email.
    """
    user_context = get_user_context(request)
    user_email = get_current_user(request)
    
    # Check if this session has already been processed
    purchases = load_purchases()
    existing_purchase = next((p for p in purchases if p.get("stripe_session_id") == session_id), None)
    
    if existing_purchase:
        # Session already processed, just show the success page with existing data
        return templates.TemplateResponse("public/order_success.html", {
            "request": request,
            "session_id": session_id,
            "purchase_id": existing_purchase.get("purchase_id"),
            "customer_email": existing_purchase.get("customer_email"),
            "customer_name": existing_purchase.get("customer_name", "Valued Customer"),
            "amount_total": existing_purchase.get("total_amount", 0),
            "order_items": existing_purchase.get("order_items", []),
            "payment_success": True,
            "already_processed": True,
            **user_context
        })
    
    # Retrieve session details from Stripe
    session_result = retrieve_checkout_session(session_id)
    
    if not session_result.get("success"):
        return templates.TemplateResponse("public/error.html", {
            "request": request,
            "error_code": 400,
            "error_message": "Could not verify payment",
            **user_context
        })
    
    session = session_result.get("session", {})
    
    # Check if payment was successful
    if session.get("payment_status") != "paid":
        return RedirectResponse("/checkout/cancel", status_code=303)
    
    # Get order details from metadata
    metadata = session.get("metadata", {})
    customer_email = session.get("customer_email") or metadata.get("customer_email") or user_email
    customer_name = session.get("customer_name") or "Valued Customer"
    amount_total = session.get("amount_total", 0)
    
    # Parse items from metadata
    try:
        items_json = metadata.get("items_json", "[]")
        order_items = json.loads(items_json)
    except:
        order_items = []
    
    # Create purchase record and decrement stock
    products = load_products()
    
    purchase_items = []
    for item in order_items:
        product_id = item.get("product_id")
        quantity = item.get("quantity", 1)
        selected_size = item.get("size")
        selected_color = item.get("color")
        
        purchase_items.append({
            "product_id": product_id,
            "quantity": quantity,
            "selected_size": selected_size,
            "selected_color": selected_color
        })
        
        # Decrement stock
        product = products.get(product_id)
        if product:
            # Check if item has variant (size/color) selection
            if selected_size and selected_color and product.get("variants"):
                # Update variant stock
                for variant in product.get("variants", []):
                    if variant.get("size") == selected_size and variant.get("color") == selected_color:
                        variant["stock"] = max(0, variant.get("stock", 0) - quantity)
                        break
            else:
                # Update general product stock
                product["stock"] = max(0, product.get("stock", 0) - quantity)
    
    # Save products with updated stock
    save_products(products)
    
    # Create new purchase record
    purchase_id = f"pur_{uuid.uuid4().hex[:8]}"
    new_purchase = {
        "purchase_id": purchase_id,
        "customer_id": customer_email,
        "customer_email": customer_email,
        "customer_name": customer_name,
        "items": purchase_items,
        "order_items": order_items,  # Store full order details for display
        "timestamp": datetime.now().isoformat(),
        "total_amount": amount_total,
        "status": "paid",
        "stripe_session_id": session_id,
        "payment_method": "stripe"
    }
    
    purchases.append(new_purchase)
    save_purchases(purchases)
    
    # Update user's order history if logged in
    if user_email:
        users = load_users()
        if user_email in users:
            if "order_history" not in users[user_email]:
                users[user_email]["order_history"] = []
            users[user_email]["order_history"].append(purchase_id)
            save_users(users)
    
    # Send order confirmation email
    email_items = []
    for item in order_items:
        email_items.append({
            "name": item.get("name", "Product"),
            "quantity": item.get("quantity", 1),
            "price": item.get("price", 0),
            "size": item.get("size"),
            "color": item.get("color")
        })
    
    send_order_confirmation(
        to_email=customer_email,
        order_id=purchase_id,
        items=email_items,
        total_amount=amount_total,
        customer_name=customer_name
    )
    
    # Render success page
    return templates.TemplateResponse("public/order_success.html", {
        "request": request,
        "session_id": session_id,
        "purchase_id": purchase_id,
        "customer_email": customer_email,
        "customer_name": customer_name,
        "amount_total": amount_total,
        "order_items": order_items,
        "payment_success": True,
        **user_context
    })


@app.get("/checkout/cancel",
         response_class=HTMLResponse,
         tags=["Frontend Pages"],
         summary="Stripe checkout cancelled page")
async def stripe_checkout_cancel(request: Request):
    """Handle cancelled Stripe checkout."""
    user_context = get_user_context(request)
    
    return templates.TemplateResponse("public/checkout_cancel.html", {
        "request": request,
        **user_context
    })


@app.get("/api/stripe-key",
         tags=["Customer API"],
         summary="Get Stripe publishable key")
async def get_stripe_publishable_key():
    """Return Stripe publishable key for frontend."""
    return {"publishable_key": get_publishable_key()}

# ============= USER PROFILE API =============

@app.get("/api/user/profile",
         tags=["User Authentication"],
         summary="Get current user profile")
async def get_user_profile(request: Request):
    """Get profile data for currently logged in user"""
    user_email = get_current_user(request)
    
    if not user_email:
        return JSONResponse(
            status_code=401,
            content={"error": "Not authenticated"}
        )
    
    user_data = get_user(user_email)
    if not user_data:
        return JSONResponse(
            status_code=404,
            content={"error": "User not found"}
        )
    
    # Return only safe fields
    safe_fields = ["email", "first_name", "last_name", "created_at", "last_login", "preferences"]
    profile = {field: user_data.get(field) for field in safe_fields if field in user_data}
    
    return profile

# ============= PASSWORD CHANGE ENDPOINTS =============

@app.post("/account/change-password",
          tags=["User Authentication"],
          summary="Change user password")
async def change_user_password(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...)
):
    """Change password for logged in user"""
    user_email = get_current_user(request)
    
    if not user_email:
        return JSONResponse(
            status_code=401,
            content={"success": False, "error": "Not authenticated"}
        )
    
    # Validate new password
    if len(new_password) < 6:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "New password must be at least 6 characters"}
        )
    
    if new_password != confirm_password:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "New passwords do not match"}
        )
    
    # Verify current password
    user_data = get_user(user_email)
    if not user_data or not verify_password(current_password, user_data["password_hash"]):
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Current password is incorrect"}
        )
    
    # Update password
    from auth import hash_password, save_users
    users = load_users()
    users[user_email]["password_hash"] = hash_password(new_password)
    save_users(users)
    
    return {"success": True, "message": "Password changed successfully"}

@app.post("/admin-panel/change-password",
          tags=["Admin Panel"],
          summary="Change admin password")
async def change_admin_password(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...)
):
    """Change password for logged in admin"""
    if not is_admin_authenticated(request):
        return JSONResponse(
            status_code=401,
            content={"success": False, "error": "Not authenticated"}
        )
    
    admin_username = get_current_admin(request)
    
    # Validate new password
    if len(new_password) < 6:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "New password must be at least 6 characters"}
        )
    
    if new_password != confirm_password:
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "New passwords do not match"}
        )
    
    # Verify current password
    admin_data = get_admin(admin_username)
    if not admin_data or not verify_password(current_password, admin_data["password_hash"]):
        return JSONResponse(
            status_code=400,
            content={"success": False, "error": "Current password is incorrect"}
        )
    
    # Update password
    from auth import hash_password, save_admins
    admins = load_admins()
    admins[admin_username]["password_hash"] = hash_password(new_password)
    save_admins(admins)
    
    # Create new auth token with new password
    new_auth_token = create_admin_auth_token(admin_username, new_password)
    
    response = JSONResponse(content={"success": True, "message": "Password changed successfully"})
    response.set_cookie(
        key="admin_auth",
        value=new_auth_token,
        httponly=True,
        max_age=8*60*60,
        secure=False,
        samesite="lax"
    )
    return response

# ============= STARTUP =============

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)