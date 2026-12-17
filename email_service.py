"""
Email service via Mailtrap.
"""

import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import List, Optional
from datetime import datetime

from config import (
    MAILTRAP_HOST,
    MAILTRAP_PORT,
    MAILTRAP_USERNAME,
    MAILTRAP_PASSWORD,
    MAILTRAP_SENDER_EMAIL,
    MAILTRAP_SENDER_NAME,
    APP_NAME
)


def send_email(
    to_email: str,
    subject: str,
    html_content: str,
    plain_content: Optional[str] = None
) -> bool:
    """
    Send an email using Mailtrap SMTP.
    
    Returns:
        True if email sent successfully, False otherwise
    """
    try:
        # Create message
        message = MIMEMultipart("alternative")
        message["Subject"] = subject
        message["From"] = f"{MAILTRAP_SENDER_NAME} <{MAILTRAP_SENDER_EMAIL}>"
        message["To"] = to_email
        
        # Add plain text version
        if plain_content:
            part1 = MIMEText(plain_content, "plain")
            message.attach(part1)
        
        # Add HTML version
        part2 = MIMEText(html_content, "html")
        message.attach(part2)
        
        # Connect to Mailtrap and send
        with smtplib.SMTP(MAILTRAP_HOST, MAILTRAP_PORT) as server:
            server.starttls()
            server.login(MAILTRAP_USERNAME, MAILTRAP_PASSWORD)
            server.sendmail(MAILTRAP_SENDER_EMAIL, to_email, message.as_string())
        
        print(f"✓ Email sent successfully to {to_email}")
        return True
        
    except Exception as e:
        print(f"✗ Failed to send email to {to_email}: {str(e)}")
        return False


def send_order_confirmation(
    to_email: str,
    order_id: str,
    items: List[dict],
    total_amount: float,
    customer_name: str = "Valued Customer"
) -> bool:
    """
    Send order confirmation email after successful payment.
    """
    
    # Build items HTML
    items_html = ""
    for item in items:
        items_html += f"""
        <tr>
            <td style="padding: 12px; border-bottom: 1px solid #eee;">
                {item.get('name', 'Product')}
                {f"<br><small style='color: #666;'>Size: {item.get('size', 'N/A')} | Color: {item.get('color', 'N/A')}</small>" if item.get('size') or item.get('color') else ""}
            </td>
            <td style="padding: 12px; border-bottom: 1px solid #eee; text-align: center;">{item.get('quantity', 1)}</td>
            <td style="padding: 12px; border-bottom: 1px solid #eee; text-align: right;">${item.get('price', 0):.2f}</td>
        </tr>
        """
    
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
    </head>
    <body style="margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif; background-color: #f5f5f5;">
        <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
            
            <!-- Header -->
            <div style="background-color: #0f1115; padding: 30px; text-align: center; border-radius: 8px 8px 0 0;">
                <h1 style="color: #D4A373; margin: 0; font-size: 28px;">{APP_NAME}</h1>
            </div>
            
            <!-- Content -->
            <div style="background-color: #ffffff; padding: 40px; border-radius: 0 0 8px 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1);">
                
                <h2 style="color: #333; margin-top: 0;">Thank you for your order!</h2>
                
                <p style="color: #666; line-height: 1.6;">
                    Hi {customer_name},<br><br>
                    We've received your order and it's being processed. You'll receive another email when your order ships.
                </p>
                
                <!-- Order Details Box -->
                <div style="background-color: #f9f9f9; padding: 20px; border-radius: 6px; margin: 25px 0;">
                    <p style="margin: 0 0 5px 0; color: #333;"><strong>Order Number:</strong> {order_id}</p>
                    <p style="margin: 0; color: #666;"><strong>Order Date:</strong> {datetime.now().strftime('%B %d, %Y')}</p>
                </div>
                
                <!-- Items Table -->
                <h3 style="color: #333; border-bottom: 2px solid #D4A373; padding-bottom: 10px;">Order Summary</h3>
                <table style="width: 100%; border-collapse: collapse;">
                    <thead>
                        <tr style="background-color: #f5f5f5;">
                            <th style="padding: 12px; text-align: left; color: #333;">Item</th>
                            <th style="padding: 12px; text-align: center; color: #333;">Qty</th>
                            <th style="padding: 12px; text-align: right; color: #333;">Price</th>
                        </tr>
                    </thead>
                    <tbody>
                        {items_html}
                    </tbody>
                    <tfoot>
                        <tr>
                            <td colspan="2" style="padding: 15px 12px; text-align: right; font-weight: bold; color: #333;">Total:</td>
                            <td style="padding: 15px 12px; text-align: right; font-weight: bold; color: #D4A373; font-size: 18px;">${total_amount:.2f}</td>
                        </tr>
                    </tfoot>
                </table>
                
                <!-- CTA Button -->
                <div style="text-align: center; margin: 30px 0;">
                    <a href="http://127.0.0.1:8000/account" 
                       style="display: inline-block; background-color: #D4A373; color: #0f1115; padding: 14px 30px; text-decoration: none; border-radius: 6px; font-weight: bold;">
                        View Order Status
                    </a>
                </div>
                
                <p style="color: #999; font-size: 14px; line-height: 1.6;">
                    If you have any questions about your order, please contact our support team.
                </p>
            </div>
            
            <!-- Footer -->
            <div style="text-align: center; padding: 20px; color: #999; font-size: 12px;">
                <p style="margin: 0;">© {datetime.now().year} {APP_NAME}. All rights reserved.</p>
                <p style="margin: 10px 0 0 0;">This is a test email from Mailtrap sandbox.</p>
            </div>
        </div>
    </body>
    </html>
    """
    
    plain_content = f"""
    Thank you for your order!
    
    Hi {customer_name},
    
    We've received your order and it's being processed.
    
    Order Number: {order_id}
    Order Date: {datetime.now().strftime('%B %d, %Y')}
    Total: ${total_amount:.2f}
    
    You can view your order status at: http://127.0.0.1:8000/account
    
    Thank you for shopping with {APP_NAME}!
    """
    
    return send_email(
        to_email=to_email,
        subject=f"Order Confirmation - {order_id}",
        html_content=html_content,
        plain_content=plain_content
    )


def send_welcome_email(to_email: str, first_name: str = "") -> bool:
    """
    Send welcome email when a new user registers.
    """
    
    greeting = f"Hi {first_name}," if first_name else "Hi there,"
    
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1.0">
    </head>
    <body style="margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif; background-color: #f5f5f5;">
        <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
            
            <!-- Header -->
            <div style="background-color: #0f1115; padding: 30px; text-align: center; border-radius: 8px 8px 0 0;">
                <h1 style="color: #D4A373; margin: 0; font-size: 28px;">{APP_NAME}</h1>
            </div>
            
            <!-- Content -->
            <div style="background-color: #ffffff; padding: 40px; border-radius: 0 0 8px 8px; box-shadow: 0 2px 8px rgba(0,0,0,0.1);">
                
                <h2 style="color: #333; margin-top: 0;">Welcome to {APP_NAME}! 🎉</h2>
                
                <p style="color: #666; line-height: 1.6;">
                    {greeting}<br><br>
                    Thanks for creating an account with us. You're now part of our community of outdoor enthusiasts and adventure seekers.
                </p>
                
                <p style="color: #666; line-height: 1.6;">
                    With your account, you can:
                </p>
                
                <ul style="color: #666; line-height: 1.8;">
                    <li>Track your orders in real-time</li>
                    <li>Save items to your wishlist</li>
                    <li>Get exclusive member discounts</li>
                    <li>Faster checkout experience</li>
                </ul>
                
                <!-- CTA Button -->
                <div style="text-align: center; margin: 30px 0;">
                    <a href="http://127.0.0.1:8000/category" 
                       style="display: inline-block; background-color: #D4A373; color: #0f1115; padding: 14px 30px; text-decoration: none; border-radius: 6px; font-weight: bold;">
                        Start Shopping
                    </a>
                </div>
                
                <p style="color: #999; font-size: 14px; line-height: 1.6;">
                    Happy exploring!<br>
                    The {APP_NAME} Team
                </p>
            </div>
            
            <!-- Footer -->
            <div style="text-align: center; padding: 20px; color: #999; font-size: 12px;">
                <p style="margin: 0;">© {datetime.now().year} {APP_NAME}. All rights reserved.</p>
            </div>
        </div>
    </body>
    </html>
    """
    
    plain_content = f"""
    Welcome to {APP_NAME}!
    
    {greeting}
    
    Thanks for creating an account with us. You're now part of our community!
    
    With your account, you can:
    - Track your orders in real-time
    - Save items to your wishlist
    - Get exclusive member discounts
    - Faster checkout experience
    
    Start shopping: http://127.0.0.1:8000/category
    
    Happy exploring!
    The {APP_NAME} Team
    """
    
    return send_email(
        to_email=to_email,
        subject=f"Welcome to {APP_NAME}! 🎉",
        html_content=html_content,
        plain_content=plain_content
    )


def send_payment_failed_email(to_email: str, order_id: str = None) -> bool:
    """
    Send email when payment fails.
    """
    
    html_content = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <meta charset="utf-8">
    </head>
    <body style="margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Arial, sans-serif; background-color: #f5f5f5;">
        <div style="max-width: 600px; margin: 0 auto; padding: 20px;">
            
            <div style="background-color: #0f1115; padding: 30px; text-align: center; border-radius: 8px 8px 0 0;">
                <h1 style="color: #D4A373; margin: 0; font-size: 28px;">{APP_NAME}</h1>
            </div>
            
            <div style="background-color: #ffffff; padding: 40px; border-radius: 0 0 8px 8px;">
                
                <h2 style="color: #e53e3e; margin-top: 0;">Payment Unsuccessful</h2>
                
                <p style="color: #666; line-height: 1.6;">
                    We were unable to process your payment. Your order has not been placed and your card has not been charged.
                </p>
                
                <p style="color: #666; line-height: 1.6;">
                    This could happen due to:
                </p>
                
                <ul style="color: #666; line-height: 1.8;">
                    <li>Insufficient funds</li>
                    <li>Incorrect card details</li>
                    <li>Card declined by issuer</li>
                    <li>Expired card</li>
                </ul>
                
                <p style="color: #666; line-height: 1.6;">
                    Please try again with a different payment method or contact your bank for more information.
                </p>
                
                <div style="text-align: center; margin: 30px 0;">
                    <a href="http://127.0.0.1:8000/cart" 
                       style="display: inline-block; background-color: #D4A373; color: #0f1115; padding: 14px 30px; text-decoration: none; border-radius: 6px; font-weight: bold;">
                        Return to Cart
                    </a>
                </div>
            </div>
            
            <div style="text-align: center; padding: 20px; color: #999; font-size: 12px;">
                <p style="margin: 0;">© {datetime.now().year} {APP_NAME}. All rights reserved.</p>
            </div>
        </div>
    </body>
    </html>
    """
    
    return send_email(
        to_email=to_email,
        subject=f"Payment Unsuccessful - {APP_NAME}",
        html_content=html_content
    )
