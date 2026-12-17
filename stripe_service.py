"""
Stripe payment service for handling checkout sessions.
"""

import stripe
from typing import List, Optional
from config import STRIPE_SECRET_KEY, STRIPE_PUBLISHABLE_KEY, APP_URL, CURRENCY

# Initialize Stripe with secret key
stripe.api_key = STRIPE_SECRET_KEY


def create_checkout_session(
    items: List[dict],
    customer_email: str,
    success_url: str,
    cancel_url: str,
    metadata: Optional[dict] = None
) -> dict:
    try:
        # Build line items for Stripe
        line_items = []
        for item in items:
            line_item = {
                "price_data": {
                    "currency": CURRENCY,
                    "unit_amount": int(float(item.get("price", 0)) * 100),  # Stripe uses cents
                    "product_data": {
                        "name": item.get("name", "Product"),
                        "description": f"Qty: {item.get('quantity', 1)}",
                    },
                },
                "quantity": item.get("quantity", 1),
            }
            
            # Add image if available AND it's a publicly accessible URL
            # Stripe requires images to be publicly accessible, so skip localhost URLs
            if item.get("image"):
                image_url = item.get("image")
                # Make sure it's a full URL
                if not image_url.startswith("http"):
                    image_url = f"{APP_URL}/static/{image_url}"
                
                # Only add images if they're publicly accessible (not localhost)
                # Stripe cannot validate localhost URLs
                if not any(local in image_url for local in ["localhost", "127.0.0.1", "0.0.0.0"]):
                    if image_url.startswith("http") and len(image_url) > 10:
                        line_item["price_data"]["product_data"]["images"] = [image_url]
            
            # Add size/color to description if present
            extras = []
            if item.get("selectedSize"):
                extras.append(f"Size: {item.get('selectedSize')}")
            if item.get("selectedColor"):
                extras.append(f"Color: {item.get('selectedColor')}")
            if extras:
                line_item["price_data"]["product_data"]["description"] = " | ".join(extras)
            
            line_items.append(line_item)
        
        # Add shipping as a line item
        line_items.append({
            "price_data": {
                "currency": CURRENCY,
                "unit_amount": 1000,  # $10.00 shipping
                "product_data": {
                    "name": "Shipping",
                    "description": "Standard shipping",
                },
            },
            "quantity": 1,
        })
        
        # Create Checkout Session
        session = stripe.checkout.Session.create(
            payment_method_types=["card"],
            line_items=line_items,
            mode="payment",
            customer_email=customer_email,
            success_url=success_url,
            cancel_url=cancel_url,
            metadata=metadata or {},
            billing_address_collection="required",
            shipping_address_collection={
                "allowed_countries": ["US", "CA", "GB", "AU"],
            },
        )
        
        return {
            "success": True,
            "session_id": session.id,
            "checkout_url": session.url
        }
        
    except stripe.error.StripeError as e:
        print(f"Stripe error: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        }
    except Exception as e:
        print(f"Error creating checkout session: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        }


def retrieve_checkout_session(session_id: str) -> dict:
    try:
        session = stripe.checkout.Session.retrieve(
            session_id,
            expand=["line_items", "customer_details", "payment_intent"]
        )
        
        return {
            "success": True,
            "session": {
                "id": session.id,
                "payment_status": session.payment_status,
                "status": session.status,
                "customer_email": session.customer_details.email if session.customer_details else None,
                "customer_name": session.customer_details.name if session.customer_details else None,
                "amount_total": session.amount_total / 100 if session.amount_total else 0,  # Convert from cents
                "currency": session.currency,
                "metadata": session.metadata,
                "line_items": session.line_items.data if session.line_items else [],
            }
        }
        
    except stripe.error.StripeError as e:
        print(f"Stripe error: {str(e)}")
        return {
            "success": False,
            "error": str(e)
        }


def get_publishable_key() -> str:
    """Return the Stripe publishable key for frontend use."""
    return STRIPE_PUBLISHABLE_KEY


def verify_webhook_signature(payload: bytes, signature: str, webhook_secret: str) -> dict:
    try:
        event = stripe.Webhook.construct_event(
            payload, signature, webhook_secret
        )
        return {"success": True, "event": event}
    except ValueError as e:
        return {"success": False, "error": "Invalid payload"}
    except stripe.error.SignatureVerificationError as e:
        return {"success": False, "error": "Invalid signature"}