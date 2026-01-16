import requests
from config import AUTH_URL, auth_config, payment_config, PaymentConfig, PaymentCallback, PaymentReversal
from fastapi import FastAPI, Request, Form
from fastapi.responses import JSONResponse, HTMLResponse, PlainTextResponse
from datetime import datetime, timezone
import secrets
from typing import Optional
from db import (
    save_callback_from_pydantic, 
    save_reversal_from_pydantic, 
    save_payment_from_pydantic,
    get_callback_as_dict
)


app = FastAPI()

# Store callback data globally so it can be accessed by refund endpoint
# Also saves to database for persistence
stored_callbacks: dict[str, PaymentCallback] = {}


@app.post("/callback")
async def payment_callback(
    TERMINAL: str = Form(...),
    TRTYPE: str = Form(...),
    ORDER: str = Form(...),
    AMOUNT: str = Form(...),
    CURRENCY: str = Form(...),
    ACTION: str = Form(...),
    RC: str = Form(...),
    TIMESTAMP: str = Form(...),
    NONCE: str = Form(...),
    P_SIGN: str = Form(...),
    APPROVAL: str = Form(""),
    RRN: str = Form(""),
    INT_REF: str = Form(""),
    EMAIL: str = Form(""),
    MASKED_CARD: str = Form(""),
    LANG: str = Form("en"),
):
  
    callback_data = PaymentCallback(
        TERMINAL=TERMINAL,
        TRTYPE=TRTYPE,
        ORDER=ORDER,
        AMOUNT=AMOUNT,
        CURRENCY=CURRENCY,
        ACTION=ACTION,
        RC=RC,
        TIMESTAMP=TIMESTAMP,
        NONCE=NONCE,
        LANG=LANG,
        P_SIGN=P_SIGN,
        APPROVAL=APPROVAL,
        RRN=RRN,
        INT_REF=INT_REF,
        EMAIL=EMAIL,
        MASKED_CARD=MASKED_CARD.strip()
    )
    print(f"Callback data: {callback_data}")
    
    # Store callback data by ORDER for later use (e.g., refund)
    stored_callbacks[ORDER] = callback_data
    print(f"Stored callback for ORDER: {ORDER}")
    
    # Verify signature first, then save to DB
    ok = callback_data.verify_with_key_path()
    
    # Save to database
    save_callback_from_pydantic(callback_data, signature_valid=ok)
    
    html = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
      <meta charset="UTF-8" />
      <title>Callback received</title>
    </head>
    <body>
      <p>Callback received</p>
      <p>Callback data: {callback_data}</p>
    </body>
    </html>
    """
    print(f"Signature valid: {ok}")
    if ok:
        return HTMLResponse(content=html)
    else:
        return HTMLResponse(content=f"Invalid signature")

@app.post("/refund")
async def refund(
    ORDER: str = Form(...),
    AMOUNT: Optional[str] = Form(None),  # Optional: if not provided, use full amount from callback
    TRTYPE: str = Form("21"),  # 21 = refund, 22 = reversal, 24 = reversal advice
):
    """
    Process a refund/reversal for a previous payment.
    
    This endpoint:
    1. Retrieves the original payment callback data by ORDER
    2. Creates a PaymentReversal with proper signing
    3. Makes a server-to-server POST request to Azericard
    4. Returns the response
    
    TRTYPE values:
    - 21: Refund (credit back to card)
    - 22: Reversal (cancel transaction)
    - 24: Reversal advice
    """
    print(f"\n[REFUND] ========== Starting Refund Process ==========")
    print(f"[REFUND] ORDER: {ORDER}, AMOUNT: {AMOUNT}, TRTYPE: {TRTYPE}")
    
    # Get stored callback data for this ORDER
    if ORDER not in stored_callbacks:
        print(f"[REFUND] ERROR: No callback data found for ORDER: {ORDER}")
        return JSONResponse(
            status_code=404,
            content={
                "success": False,
                "error": f"No payment callback found for ORDER: {ORDER}",
                "available_orders": list(stored_callbacks.keys())
            }
        )
    
    callback_data = stored_callbacks[ORDER]
    print(f"[REFUND] Found callback data: {callback_data}")
    
    # Use amount from callback if not provided
    refund_amount = AMOUNT if AMOUNT else callback_data.AMOUNT
    
    # Create PaymentReversal instance with data from callback
    reversal = PaymentReversal(
        AMOUNT=refund_amount,
        CURRENCY=callback_data.CURRENCY,
        ORDER=callback_data.ORDER,
        RRN=callback_data.RRN,
        INT_REF=callback_data.INT_REF,
        TERMINAL=callback_data.TERMINAL,
        TRTYPE=TRTYPE,  # 21 for refund
    )
    
    print(f"[REFUND] PaymentReversal created:")
    print(f"[REFUND]   AMOUNT: {reversal.AMOUNT}")
    print(f"[REFUND]   CURRENCY: {reversal.CURRENCY}")
    print(f"[REFUND]   ORDER: {reversal.ORDER}")
    print(f"[REFUND]   RRN: {reversal.RRN}")
    print(f"[REFUND]   INT_REF: {reversal.INT_REF}")
    print(f"[REFUND]   TERMINAL: {reversal.TERMINAL}")
    print(f"[REFUND]   TRTYPE: {reversal.TRTYPE}")
    print(f"[REFUND]   TIMESTAMP: {reversal.TIMESTAMP}")
    print(f"[REFUND]   NONCE: {reversal.NONCE}")
    
    # Sign the reversal request
    reversal.sign(auth_config.private_key_path)
    print(f"[REFUND] P_SIGN generated: {reversal.P_SIGN[:32]}...{reversal.P_SIGN[-32:]}")
    
    # Prepare form data for server-to-server request
    form_data = reversal.to_form()
    print(f"[REFUND] Form data to send: {form_data}")
    
    # Make server-to-server POST request to Azericard
    headers = {
        "Content-Type": "application/x-www-form-urlencoded"
    }
    
    print(f"[REFUND] Sending POST to: {AUTH_URL}")
    response = requests.post(AUTH_URL, headers=headers, data=form_data)
    
    print(f"[REFUND] Response status: {response.status_code}")
    print(f"[REFUND] Response headers: {dict(response.headers)}")
    print(f"[REFUND] Response body: {response.text}")
    print(f"[REFUND] ========== Refund Process Complete ==========\n")
    
    # Save reversal to database
    save_reversal_from_pydantic(reversal, response_status=response.status_code, response_body=response.text)
    
    return JSONResponse(content={
        "success": True,
        "request": form_data,
        "response_status": response.status_code,
        "response_body": response.text,
    })


@app.get("/refund/{order_id}")
async def refund_by_order_get(
    order_id: str,
    amount: Optional[str] = None,
    trtype: str = "21",
):
    """
    GET endpoint for refund - useful for testing.
    Redirects to POST /refund internally.
    """
    if order_id not in stored_callbacks:
        return JSONResponse(
            status_code=404,
            content={
                "success": False,
                "error": f"No payment callback found for ORDER: {order_id}",
                "available_orders": list(stored_callbacks.keys())
            }
        )
    
    callback_data = stored_callbacks[order_id]
    refund_amount = amount if amount else callback_data.AMOUNT
    
    # Create PaymentReversal instance
    reversal = PaymentReversal(
        AMOUNT=refund_amount,
        CURRENCY="AZN",#callback_data.CURRENCY,
        ORDER=callback_data.ORDER,
        RRN=callback_data.RRN,
        INT_REF=callback_data.INT_REF,
        TERMINAL=callback_data.TERMINAL,
        TRTYPE=trtype,
    )
    
    # Sign the reversal
    reversal.sign(auth_config.private_key_path)
    
    # Make request
    form_data = reversal.to_form()
    response = requests.post(AUTH_URL, headers={"Content-Type": "application/x-www-form-urlencoded"}, data=form_data)
    
    return JSONResponse(content={
        "success": True,
        "request": form_data,
        "response_status": response.status_code,
        "response_body": response.text,
    })


@app.get("/stored-callbacks")
async def get_stored_callbacks():
    """
    Debug endpoint to view all stored callback data.
    """
    return JSONResponse(content={
        "count": len(stored_callbacks),
        "orders": list(stored_callbacks.keys()),
        "callbacks": {k: v.model_dump() for k, v in stored_callbacks.items()}
    })


@app.post("/reversal")
async def reversal(
    ORDER: str = Form(...),
    AMOUNT: Optional[str] = Form(None),  # Optional: if not provided, use full amount from callback
):
    """
    Process a reversal (TRTYPE=22) for a previous payment.
    
    Reversal is used to cancel/void a transaction before settlement.
    This is different from refund (TRTYPE=21) which credits money back after settlement.
    
    This endpoint:
    1. Retrieves the original payment callback data by ORDER
    2. Creates a PaymentReversal with TRTYPE=22 and proper signing
    3. Makes a server-to-server POST request to Azericard
    4. Returns the response
    """
    print(f"\n[REVERSAL] ========== Starting Reversal Process (TRTYPE=22) ==========")
    print(f"[REVERSAL] ORDER: {ORDER}, AMOUNT: {AMOUNT}")
    
    # Get stored callback data for this ORDER
    if ORDER not in stored_callbacks:
        print(f"[REVERSAL] ERROR: No callback data found for ORDER: {ORDER}")
        return JSONResponse(
            status_code=404,
            content={
                "success": False,
                "error": f"No payment callback found for ORDER: {ORDER}",
                "available_orders": list(stored_callbacks.keys())
            }
        )
    
    callback_data = stored_callbacks[ORDER]
    print(f"[REVERSAL] Found callback data: {callback_data}")
    
    # Use amount from callback if not provided
    reversal_amount = AMOUNT if AMOUNT else callback_data.AMOUNT
    
    # Create PaymentReversal instance with TRTYPE=22 (reversal)
    reversal = PaymentReversal(
        AMOUNT=reversal_amount,
        CURRENCY="AZN",#callback_data.CURRENCY,
        ORDER=callback_data.ORDER,
        RRN=callback_data.RRN,
        INT_REF=callback_data.INT_REF,
        TERMINAL=callback_data.TERMINAL,
        TRTYPE="22",  # 22 for reversal
    )
    
    print(f"[REVERSAL] PaymentReversal created:")
    print(f"[REVERSAL]   AMOUNT: {reversal.AMOUNT}")
    print(f"[REVERSAL]   CURRENCY: {reversal.CURRENCY}")
    print(f"[REVERSAL]   ORDER: {reversal.ORDER}")
    print(f"[REVERSAL]   RRN: {reversal.RRN}")
    print(f"[REVERSAL]   INT_REF: {reversal.INT_REF}")
    print(f"[REVERSAL]   TERMINAL: {reversal.TERMINAL}")
    print(f"[REVERSAL]   TRTYPE: {reversal.TRTYPE}")
    print(f"[REVERSAL]   TIMESTAMP: {reversal.TIMESTAMP}")
    print(f"[REVERSAL]   NONCE: {reversal.NONCE}")
    
    # Sign the reversal request
    reversal.sign(auth_config.private_key_path)
    print(f"[REVERSAL] P_SIGN generated: {reversal.P_SIGN[:32]}...{reversal.P_SIGN[-32:]}")
    
    # Prepare form data for server-to-server request
    form_data = reversal.to_form()
    print(f"[REVERSAL] Form data to send: {form_data}")
    
    # Make server-to-server POST request to Azericard
    headers = {
        "Content-Type": "application/x-www-form-urlencoded"
    }
    
    print(f"[REVERSAL] Sending POST to: {AUTH_URL}")
    response = requests.post(AUTH_URL, headers=headers, data=form_data)
    
    print(f"[REVERSAL] Response status: {response.status_code}")
    print(f"[REVERSAL] Response headers: {dict(response.headers)}")
    print(f"[REVERSAL] Form data: {form_data}")
    print(f"[REVERSAL] Response body: {response.text}")
    print(f"[REVERSAL] ========== Reversal Process Complete ==========\n")
    
    # Save reversal to database
    save_reversal_from_pydantic(reversal, response_status=response.status_code, response_body=response.text)
    
    return JSONResponse(content={
        "success": True,
        "request": form_data,
        "response_status": response.status_code,
        "response_body": response.text,
    })


@app.get("/reversal/{order_id}")
async def reversal_by_order_get(
    order_id: str,
    amount: Optional[str] = None,
):
    """
    GET endpoint for reversal (TRTYPE=22) - useful for testing.
    """
    if order_id not in stored_callbacks:
        return JSONResponse(
            status_code=404,
            content={
                "success": False,
                "error": f"No payment callback found for ORDER: {order_id}",
                "available_orders": list(stored_callbacks.keys())
            }
        )
    
    callback_data = stored_callbacks[order_id]
    reversal_amount = amount if amount else callback_data.AMOUNT
    
    # Create PaymentReversal instance with TRTYPE=22
    reversal = PaymentReversal(
        AMOUNT=reversal_amount,
        CURRENCY=callback_data.CURRENCY,
        ORDER=callback_data.ORDER,
        RRN=callback_data.RRN,
        INT_REF=callback_data.INT_REF,
        TERMINAL=callback_data.TERMINAL,
        TRTYPE="22",  # 22 for reversal
    )
    
    # Sign the reversal
    reversal.sign(auth_config.private_key_path)
    
    # Make request
    form_data = reversal.to_form()
    response = requests.post(AUTH_URL, headers={"Content-Type": "application/x-www-form-urlencoded"}, data=form_data)
    
    return JSONResponse(content={
        "success": True,
        "request": form_data,
        "response_status": response.status_code,
        "response_body": response.text,
    })


@app.post("/get-psign")
def get_psign():
    pc = PaymentConfig()
    pc.sign()
    return JSONResponse(content={"data": pc.P_SIGN, "message": "PSIGN received"})

@app.post("/test")
def test(pay: PaymentConfig):
    print(f"Test payment: {pay.to_dict()}")
    return JSONResponse(content={"data": pay.to_dict(), "message": "Test payment"})

@app.get("/start-payment", response_class=HTMLResponse)
def start_payment():
    pc = PaymentConfig()
    pc.sign()  # fills P_SIGN
    print(f"Start payment M_INFO: {pc.m_info}")
    pc.print_m_info()
    pc.print_payment_config()
    
    # Save payment to database
    save_payment_from_pydantic(pc)
    
    html = f"""
    <!DOCTYPE html>
    <html lang="en">
    <head>
      <meta charset="UTF-8" />
      <title>Redirecting to Azericard…</title>
    </head>
    <body onload="document.forms[0].submit()">
      <p>Redirecting to secure payment page…</p>
      <form ACTION="{AUTH_URL}" method="POST" autocomplete="off">
        <input name="TERMINAL" value="{pc.terminal}" type="hidden" />
        <input name="EMAIL" value="{pc.email}" type="hidden" />
        <input name="TRTYPE" value="{pc.trtype}" type="hidden" />
        <input name="COUNTRY" value="{pc.country}" type="hidden" />
        <input name="MERCH_GMT" value="{pc.merch_gmt}" type="hidden" />
        <input name="TIMESTAMP" value="{pc.timestamp}" type="hidden" />
        <input name="NONCE" value="{pc.nonce}" type="hidden" />
        <input name="BACKREF" value="{pc.backref}" type="hidden" />
        <input name="LANG" value="{pc.lang}" type="hidden" />
        <input name="NAME" value="{pc.name}" type="hidden" />
        <input name="M_INFO" value="{pc.m_info}" type="hidden" />
        <input name="P_SIGN" value="{pc.P_SIGN}" type="hidden" />
        <input name="AMOUNT" value="{pc.amount}" type="hidden" />
        <input name="CURRENCY" value="{pc.currency}" type="hidden" />
        <input name="ORDER" value="{pc.order_id}" type="hidden" />
        <input name="DESC" value="{pc.desc}" type="hidden" />
        <input name="MERCH_NAME" value="{pc.merchant_name}" type="hidden" />
        <input name="MERCH_URL" value="{pc.merchant_url}" type="hidden" />
        <input name="CVC2_RC" value="1" type="hidden" />
        <noscript>
          <button type="submit">Continue to payment</button>
        </noscript>
      </form>
    </body>
    </html>
    """
    return HTMLResponse(content=html)

@app.get("/pay")
async def pay(request: Request):
    html = authenticate()
    return HTMLResponse(content=html)

@app.post("/verify-payment")
async def verify_payment(callback: PaymentCallback):
    print("Verify payment:", callback)
    return JSONResponse(content={"data": callback.model_dump(), "message": "Verify payment"})

@app.post("/return-payment")
async def return_payment(callback: PaymentCallback):
    print("Return payment:", callback)
    return JSONResponse(content={"data": callback.model_dump(), "message": "Return payment"})

@app.post("/status-check")
# we need to give the parameters as a form data
async def status_check(TRAN_TRTYPE: str, ORDER: str, TERMINAL: str, TRTYPE: str, TIMESTAMP: str, NONCE: str, P_SIGN: str):
    url = AUTH_URL
    headers = {
        "Content-Type": "application/x-www-form-urlencoded"
    }
    data = {
        "TRAN_TRTYPE": TRAN_TRTYPE,
        "ORDER": ORDER,
        "TERMINAL": TERMINAL,
        "TRTYPE": TRTYPE,
        "TIMESTAMP": TIMESTAMP,
        "NONCE": NONCE,
        "P_SIGN": P_SIGN,
    }
    response = requests.post(url, headers=headers, data=data)
    print("URL:", response.request.url)
    print("Method:", response.request.method)
    print("Headers:", response.request.headers)
    print("Body:", response.request.body)
    return response.text

def status_check():
    """
    Check the status of the payment
    """
    url = AUTH_URL
    headers = {
        "Content-Type": "application/x-www-form-urlencoded"
    }
    data = {
        "TRAN_TRTYPE": payment_config.trtype, 
        "ORDER": payment_config.order_id, 
        "TERMINAL": payment_config.terminal, 
        "TRTYPE": "90", 
        "TIMESTAMP": payment_config.timestamp, 
        "NONCE": payment_config.nonce, 
        "P_SIGN": payment_config.P_SIGN, 
    }
    response = requests.post(url, headers=headers, data=data)
    print("URL:", response.request.url)
    print("Method:", response.request.method)
    print("Headers:", response.request.headers)
    print("Body:", response.request.body)

    return response.text

def authenticate():
    """
    Authenticate the merchant with the API
    """
    url = AUTH_URL
    headers = {
        "Content-Type": "application/x-www-form-urlencoded"
    }
    data = {
        "AMOUNT": payment_config.amount, 
        "CURRENCY": payment_config.currency, 
        "ORDER": payment_config.order_id, 
        "DESC": payment_config.desc, 
        "MERCH_NAME": payment_config.merchant_name, 
        "MERCH_URL": payment_config.merchant_url, 
        "MERCH_GMT": payment_config.merch_gmt, 
        "TERMINAL": payment_config.terminal, 
        "EMAIL": payment_config.email, 
        "TRTYPE": payment_config.trtype, 
        "COUNTRY": payment_config.country, 
        "TIMESTAMP": payment_config.timestamp, 
        "NONCE": payment_config.nonce, 
        "BACKREF": payment_config.backref, 
        "LANG": payment_config.lang, 
        "NAME": payment_config.name, 
        "M_INFO": payment_config.m_info, 
        "P_SIGN": payment_config.P_SIGN
    }
    response = requests.post(url, headers=headers, data=data)
    print("URL:", response.request.url)
    print("Method:", response.request.method)
    print("Headers:", response.request.headers)
    print("Body:", response.request.body)

    return response.text


def payment():
    pass