import requests
from config import AUTH_URL, auth_config, payment_config, PaymentConfig
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, HTMLResponse, PlainTextResponse

app = FastAPI()

@app.post("/callback")
async def payment_callback(request: Request):
    form = await request.form()
    data = dict(form)
    print("Callback receiv  ed:", data)
    for k, v in data.items():
        print(f"{k}: {v}")
    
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