from fastapi import FastAPI, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, EmailStr
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.backends import default_backend
from datetime import datetime
import secrets
import os
from typing import Optional
from config import PRIVATE_KEY_PATH, PUBLIC_KEY_PATH, TERMINAL, MERCH_NAME, MERCH_URL, DESC, COUNTRY, MERCH_GMT, BACKREF, PAYMENT_GATEWAY_URL

PRIVATE_KEY_PATH = os.path.join(os.getcwd(), "merchant_name_private_key.pem")
PUBLIC_KEY_PATH = os.path.join(os.getcwd(), "spublic_key.pem")
TERMINAL = "17205200"
MERCH_NAME = "bakvista.com"
MERCH_URL = "http://162.55.61.229"
DESC = "Test"
COUNTRY = "AZ"
MERCH_GMT = "+4"
BACKREF = "http://162.55.61.229/callback"
PAYMENT_GATEWAY_URL = "https://testmpi.3dsecure.az/cgi-bin/cgi_link"

app = FastAPI()

# Configuration
class PaymentConfig:
    TERMINAL = TERMINAL
    MERCH_NAME = MERCH_NAME
    MERCH_URL = MERCH_URL
    DESC = DESC
    COUNTRY = COUNTRY
    MERCH_GMT = MERCH_GMT
    BACKREF = BACKREF
    PAYMENT_GATEWAY_URL = PAYMENT_GATEWAY_URL

config = PaymentConfig()

# Request Models
class PaymentRequest(BaseModel):
    amount: str
    currency: str = "AZN"
    email: EmailStr
    name: str
    lang: str = "AZ"  # AZ, EN, or RU
    trtype: str = "1"  # 1=auth+capture, 0=auth only
    m_info: Optional[str] = None

# Helper Functions
def load_private_key():
    """Load RSA private key from file"""
    with open(config.PRIVATE_KEY_PATH, 'rb') as key_file:
        private_key = serialization.load_pem_private_key(
            key_file.read(),
            password=None,
            backend=default_backend()
        )
    return private_key

def generate_signature(data: str, private_key) -> str:
    """Generate RSA-SHA256 signature"""
    signature = private_key.sign(
        data.encode('utf-8'),
        padding.PKCS1v15(),
        hashes.SHA256()
    )
    return signature.hex()

def create_mac_string(fields: dict) -> str:
    """Create MAC string for signing according to Azericard specs"""
    mac_parts = []
    required_fields = ['AMOUNT', 'CURRENCY', 'TERMINAL', 'TRTYPE', 'TIMESTAMP', 'NONCE', 'MERCH_URL']
    
    for field in required_fields:
        value = fields[field]
        mac_parts.append(f"{len(value)}{value}")
    
    return ''.join(mac_parts)

def generate_order_id() -> str:
    """Generate unique order ID (YmdHis format)"""
    return datetime.utcnow().strftime("%Y%m%d%H%M%S")

def generate_timestamp() -> str:
    """Generate timestamp in YmdHis format"""
    return datetime.utcnow().strftime("%Y%m%d%H%M%S")

def generate_nonce() -> str:
    """Generate random 16-character nonce"""
    return secrets.token_hex(8)

# Routes
@app.post("/payment/create")
async def create_payment(payment_req: PaymentRequest):
    """
    Create a payment request and return HTML form for auto-submission
    """
    try:
        # Generate dynamic fields
        order_id = generate_order_id()
        timestamp = generate_timestamp()
        nonce = generate_nonce()
        
        # Prepare payment fields
        payment_fields = {
            'AMOUNT': payment_req.amount,
            'CURRENCY': payment_req.currency,
            'ORDER': order_id,
            'DESC': config.DESC,
            'MERCH_NAME': config.MERCH_NAME,
            'MERCH_URL': config.MERCH_URL,
            'TERMINAL': config.TERMINAL,
            'EMAIL': payment_req.email,
            'TRTYPE': payment_req.trtype,
            'COUNTRY': config.COUNTRY,
            'MERCH_GMT': config.MERCH_GMT,
            'TIMESTAMP': timestamp,
            'NONCE': nonce,
            'BACKREF': config.BACKREF,
            'LANG': payment_req.lang,
            'NAME': payment_req.name,
        }
        
        # Add M_INFO if provided
        if payment_req.m_info:
            payment_fields['M_INFO'] = payment_req.m_info
        
        # Create MAC string for signing
        mac_string = create_mac_string(payment_fields)
        
        # Generate signature
        private_key = load_private_key()
        p_sign = generate_signature(mac_string, private_key)
        payment_fields['P_SIGN'] = p_sign
        
        # Generate HTML form for auto-submission
        html_form = generate_payment_form(payment_fields)
        
        return HTMLResponse(content=html_form)
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Payment creation failed: {str(e)}")

def generate_payment_form(fields: dict) -> str:
    """Generate HTML form that auto-submits to payment gateway"""
    hidden_inputs = "\n".join([
        f'    <input type="hidden" name="{key}" value="{value}">'
        for key, value in fields.items()
    ])
    
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Processing Payment...</title>
        <style>
            body {{
                font-family: Arial, sans-serif;
                display: flex;
                justify-content: center;
                align-items: center;
                height: 100vh;
                margin: 0;
                background-color: #f0f0f0;
            }}
            .loader {{
                text-align: center;
            }}
        </style>
    </head>
    <body>
        <div class="loader">
            <h2>Redirecting to payment gateway...</h2>
            <p>Please wait...</p>
        </div>
        <form id="paymentForm" action="{config.PAYMENT_GATEWAY_URL}" method="POST">
{hidden_inputs}
        </form>
        <script>
            document.getElementById('paymentForm').submit();
        </script>
    </body>
    </html>
    """
    return html

@app.post("/callback")
async def payment_callback(request: Request):
    """
    Handle payment gateway callback
    Verify signature and process payment result
    """
    try:
        form_data = await request.form()
        
        # Extract callback parameters
        result = dict(form_data)
        
        # TODO: Verify callback signature using gateway's public key
        # TODO: Check payment status (RESULT field)
        # TODO: Update order status in your database
        
        # Log the callback for debugging
        print(f"Payment callback received: {result}")
        
        # Example response
        if result.get('RESULT') == '0':  # Success
            return {"status": "success", "message": "Payment completed successfully"}
        else:
            return {"status": "failed", "message": "Payment failed"}
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Callback processing failed: {str(e)}")

@app.get("/")
async def root():
    """Health check endpoint"""
    return {"status": "ok", "service": "Azericard Payment Integration"}

# For testing: Simple payment initiation endpoint
@app.get("/test-payment", response_class=HTMLResponse)
async def test_payment_form():
    """Simple HTML form for testing payments"""
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Test Payment</title>
        <style>
            body { font-family: Arial, sans-serif; max-width: 500px; margin: 50px auto; padding: 20px; }
            input, button { width: 100%; padding: 10px; margin: 10px 0; }
            button { background-color: #4CAF50; color: white; border: none; cursor: pointer; }
        </style>
    </head>
    <body>
        <h2>Test Payment Form</h2>
        <form action="/payment/create" method="post" id="testForm">
            <input type="number" step="0.01" name="amount" placeholder="Amount (e.g., 10.50)" required>
            <input type="email" name="email" placeholder="Email" required>
            <input type="text" name="name" placeholder="Cardholder Name" required>
            <select name="lang">
                <option value="AZ">Azerbaijani</option>
                <option value="EN">English</option>
                <option value="RU">Russian</option>
            </select>
            <button type="submit">Pay Now</button>
        </form>
        <script>
            document.getElementById('testForm').onsubmit = async (e) => {
                e.preventDefault();
                const formData = new FormData(e.target);
                const data = Object.fromEntries(formData);
                data.currency = 'AZN';
                data.trtype = '1';
                
                const response = await fetch('/payment/create', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(data)
                });
                const html = await response.text();
                document.open();
                document.write(html);
                document.close();
            };
        </script>
    </body>
    </html>
    """