from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, FileResponse
from datetime import datetime, timezone
import os, time, secrets
import uvicorn
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from fastapi import Request
from fastapi.responses import PlainTextResponse
from fastapi.responses import JSONResponse
import requests
app = FastAPI()

CONFIG = {
    "private_key_path": os.path.join(os.getcwd(), "security/private_key.pem"),
    "private_key_pass": None, 
    "TERMINAL": "17205200",
    "MERCH_NAME": "bakvista.com",
    "MERCH_URL": "http://162.55.61.229",
    "BACKREF": "http://162.55.61.229/callback",
    "GATEWAY_URL": "https://testmpi.3dsecure.az/cgi-bin/cgi_link",
}


def build_mac_string(values: list[str]) -> str:
    """
    Same logic as PHP:
    $mac_string .= mb_strlen((string)$value, '8bit') . (string)$value;
    """
    parts = []
    for v in values:
        if v is None or v == "":
            parts.append("-")
        else:
            v_str = str(v)
            length = len(v_str.encode("utf-8"))
            parts.append(f"{length}{v_str}")
    return "".join(parts)

def build_mac_string_callback(values: list[str | None]) -> str:
    """
    For callback verification:
    - if value is empty/missing -> add '-' (no length)
    - else -> '<length><value>' (same as request)
    """
    parts = []
    for v in values:
        if v is None or v == "":
            parts.append("-")
        else:
            v_str = str(v)
            length = len(v_str.encode("utf-8"))
            parts.append(f"{length}{v_str}")
    return "".join(parts)



def sign_mac_string(mac_string: str, private_key_path: str, password):
    if not os.path.exists(private_key_path):
        raise FileNotFoundError("Private key file not found")

    with open(private_key_path, "rb") as f:
        key_data = f.read()

    private_key = serialization.load_pem_private_key(
        key_data,
        password=password,
    )

    signature = private_key.sign(
        mac_string.encode("utf-8"),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )

    return signature.hex()


def verify_p_sign(mac_string: str, p_sign_hex: str, public_key_path: str) -> bool:
    with open(public_key_path, "rb") as f:
        key_data = f.read()

    public_key = serialization.load_pem_public_key(key_data)

    signature = bytes.fromhex(p_sign_hex)

    try:
        public_key.verify(
            signature,
            mac_string.encode("utf-8"),
            padding.PKCS1v15(),
            hashes.SHA256(),
        )
        return True
    except Exception:
        return False


@app.get("/test-payment", response_class=HTMLResponse)
async def test_payment():
    """
    Very simple test:
    - static amount: 1.00 AZN
    - fake email
    - auto redirect to Azericard test gateway
    """
    total_amount = 1.00  # STATIC TEST AMOUNT

    # order_ref: same style as your PHP: substr(time(), -4) . random_int(1000, 9999)
    timestamp = str(int(time.time()))
    order_ref = timestamp[-4:] + f"{secrets.randbelow(9000) + 1000:04d}"

    description = f"Test Sifaris No {order_ref}"
    nonce = secrets.token_hex(8)
    timestamp_str = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    print(f"Order ref: {order_ref}")
    print(f"Timestamp: {timestamp_str}")
    print(f"Nonce: {nonce}")
    print(f"Timestamp str: {timestamp_str}")

    request_params = {
        "AMOUNT": f"{total_amount:.2f}",
        "CURRENCY": "AZN",
        "ORDER": order_ref,
        "DESC": description,
        "MERCH_URL": CONFIG["MERCH_URL"],
        "TERMINAL": CONFIG["TERMINAL"],
        "EMAIL": "info@bakvista.az",
        "TRTYPE": "1",
        "COUNTRY": "AZ",
        "MERCH_GMT": "+4",
        "BACKREF": CONFIG["BACKREF"],
        "LANG": "az",
        "TIMESTAMP": timestamp_str,
        "NONCE": nonce,
        "MERCH_NAME": CONFIG["MERCH_NAME"],
        "NAME": "Test Testov",
        "M_INFO": "ewoiYnJvd3NlclNjcmVlbkhlaWdodCI6IjE5MjAiLAoiYnJvd3NlclNjcmVlbldpZHRoIjoiMTA4MCIsCiJicm93c2VyVFoiOiIwIiwKIm1vYmlsZVBob25lIiA6eyAiY2MiOiI5OTQiLCAic3Vic2NyaWJlciI6IjU1Nzc3Nzc3Nzc3IiB9Cn0=",
    }

    # Fields used for MAC (same as your PHP snippet)
    mac_fields_for_request = [
        request_params["AMOUNT"],
        request_params["CURRENCY"],
        request_params["TERMINAL"],
        request_params["TRTYPE"],
        request_params["TIMESTAMP"],
        request_params["NONCE"],
        request_params["MERCH_URL"],
    ]

    mac_string = build_mac_string(mac_fields_for_request)

    try:
        p_sign = sign_mac_string(
            mac_string,
            private_key_path=CONFIG["private_key_path"],
            password=CONFIG["private_key_pass"],
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=500, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Signing error: {e}")

    request_params["P_SIGN"] = p_sign


    print(f"Request params: {request_params}")
    # Build HTML form
    inputs_html = "\n".join(
        f'<input type="hidden" name="{k}" value="{v}"/>'
        for k, v in request_params.items()
    )

    html = f"""
<!DOCTYPE html>
<html lang="az">
<head>
    <meta charset="UTF-8">
    <title>Bank səhifəsinə yönləndirilir...</title>
</head>
<body onload="document.getElementById('paymentForm').submit();">
    <p>Zəhmət olmasa, gözləyin, siz təhlükəsiz ödəniş səhifəsinə yönləndirilirsiniz...</p>
    <form id="paymentForm" action="{CONFIG['GATEWAY_URL']}" method="post">
        {inputs_html}
    </form>
</body>
</html>
"""
    return HTMLResponse(content=html)

@app.post("/callback")
async def payment_callback(request: Request):
    form = await request.form()
    data = dict(form)
    print("Callback received:", data)

    amount   = data.get("AMOUNT")
    terminal = data.get("TERMINAL")
    approval = data.get("APPROVAL")
    rrn      = data.get("RRN")
    int_ref  = data.get("INT_REF")
    p_sign   = data.get("P_SIGN")

    mac_fields = [amount, terminal, approval, rrn, int_ref]
    mac_string = build_mac_string_callback(mac_fields)

    is_valid = verify_p_sign(mac_string, p_sign, "AZERICARDpublic.pem")

    if not is_valid:
        print("❌ P_SIGN verification FAILED")
        return PlainTextResponse("INVALID SIGNATURE", status_code=400)

    print("✅ P_SIGN verification OK")
    # here you can mark payment as paid in DB etc.
    return PlainTextResponse("OK")

@app.post("/status-check")
async def status_check(request: Request):
    form = await request.form()
    data = dict(form)
    print("Status check:", data)
    terminal = data.get("TERMINAL")
    tran_trtype = data.get("TRAN_TRTYPE")
    order = data.get("ORDER")
    trtype = data.get("TRTYPE")
    timestamp = data.get("TIMESTAMP")
    nonce = data.get("NONCE")
    # For TRTYPE=90, MAC fields are: ORDER, TERMINAL, TRTYPE, TIMESTAMP, NONCE (per docs section 6.3)
    mac_fields = [order, terminal, trtype, timestamp, nonce]
    mac_string = build_mac_string_callback(mac_fields)
    p_sign = sign_mac_string(mac_string, private_key_path=CONFIG["private_key_path"], password=CONFIG["private_key_pass"])
    request_params = {
        "TERMINAL": terminal,
        "TRAN_TRTYPE": tran_trtype,
        "ORDER": order,
        "TRTYPE": trtype,
        "TIMESTAMP": timestamp,
        "NONCE": nonce,
        "P_SIGN": p_sign,
    }
    headers = {
        "Content-Type": "application/x-www-form-urlencoded"
    }
    response = requests.post(CONFIG["GATEWAY_URL"], headers=headers, data=request_params)
    print("Response:", response.text)
    return JSONResponse(content={"data": response.text, "message": "Status check"})

@app.get("/")
def home():
    html = """
<!DOCTYPE html>
    <body>
        <a href="/test-payment">
            <button type="button">Pay now</button>
          </a>
    </body>
</html>
"""
    return HTMLResponse(content=html)

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)