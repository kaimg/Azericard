import requests
from config import AUTH_URL, auth_config, payment_config, PaymentConfig, PaymentCallback, PaymentReversal
from fastapi import FastAPI, Request, Form
from fastapi.responses import JSONResponse, HTMLResponse, PlainTextResponse
from datetime import datetime, timezone
import secrets


app = FastAPI()

callback_data = PaymentCallback()


@app.post("/reversal-22")
async def reversal_22(
    # minimum fields you need (from successful callback)
    TERMINAL: str = Form(...),
    ORDER: str = Form(...),
    AMOUNT: str = Form(...),
    CURRENCY: str = Form(...),
    RRN: str = Form(...),
    INT_REF: str = Form(...),

    # allow override but default to TRTYPE=22
    TRTYPE: str = Form("22"),
    TIMESTAMP: str = Form(""),
    NONCE: str = Form(""),
):
    # auto-generate timestamp/nonce if not provided
    if not TIMESTAMP:
        TIMESTAMP = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    if not NONCE:
        NONCE = secrets.token_hex(8)

    rev = PaymentReversal(
        TERMINAL=callback_data.TERMINAL,
        ORDER=callback_data.ORDER,
        AMOUNT=callback_data.AMOUNT,
        CURRENCY=callback_data.CURRENCY,
        RRN=callback_data.RRN,
        INT_REF=callback_data.INT_REF,
        TRTYPE=callback_data.TRTYPE,
        TIMESTAMP=callback_data.TIMESTAMP,
        NONCE=callback_data.NONCE,
        P_SIGN="",   # will be generated
    )

    print("\n================= REVERSAL-22 START =================")
    print(f"[REV22][DBG] input rev model: {rev}")

    # SIGN with MERCHANT private key
    rev.sign(auth_config.private_key_path)

    # SERVER-TO-SERVER POST
    headers = {"Content-Type": "application/x-www-form-urlencoded"}
    data = rev.to_form()

    print("\n[REV22][DBG] ---- POSTING TO GATEWAY ----")
    print("[REV22][DBG] url:", AUTH_URL)
    print("[REV22][DBG] headers:", headers)
    print("[REV22][DBG] data:", data)

    resp = requests.post(AUTH_URL, headers=headers, data=data)

    print("\n[REV22][DBG] ---- GATEWAY RESPONSE ----")
    print("[REV22][DBG] status_code:", resp.status_code)
    print("[REV22][DBG] text (first 1200):", repr(resp.text[:1200]))
    print("================= REVERSAL-22 END ===================\n")

    return JSONResponse(
        content={
            "ok": resp.status_code == 200,
            "http_status": resp.status_code,
            "gateway_text": resp.text,
            "request_form": data,   # helpful while debugging
        }
    )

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
    #callback_data.verify()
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
    ok = callback_data.verify_with_key_path()
    print(f"OK: {ok}")
    if ok:
        return HTMLResponse(content=html)
    else:
        return HTMLResponse(content=f"Invalid signature")

@app.post("/refund")
async def refund(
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
    print(f"Callback data: {callback_data}")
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
        <input name="AMOUNT" value="{AMOUNT}" type="hidden" />
        <input name="CURRENCY" value="{CURRENCY}" type="hidden" />
        <input name="ORDER" value="{ORDER}" type="hidden" />
        <input name="RRN" value="{RRN}" type="hidden" />
        <input name="INT_REF" value="{INT_REF}" type="hidden" />
        <input name="TERMINAL" value="{TERMINAL}" type="hidden" />
        <input name="TRTYPE" value="{TRTYPE}" type="hidden" />
        <input name="TIMESTAMP" value="{TIMESTAMP}" type="hidden" />
        <input name="NONCE" value="{NONCE}" type="hidden" />
        <input name="P_SIGN" value="{P_SIGN}" type="hidden" />
        <noscript>
          <button type="submit">Continue to payment</button>
        </noscript>
      </form>
    </body>
    </html>
    """
    #callback_data.verify()
    #if callback_data.verify():
    #    return HTMLResponse(content=html)
    #else:
    #    return HTMLResponse(content=html)
    
    return HTMLResponse(content=html)
    
    return PlainTextResponse("OK")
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
    print("Verify payment:", callback_data)
    return JSONResponse(content={"data": callback_data, "message": "Verify payment"})

@app.post("/return-payment")
async def return_payment(callback: PaymentCallback):
    print("Return payment:", callback_data)
    return JSONResponse(content={"data": callback_data, "message": "Return payment"})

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