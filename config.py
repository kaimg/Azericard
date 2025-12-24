import os
from dotenv import load_dotenv
import pydantic
from typing import Optional
from pydantic import BaseModel, Field
import json
import base64
from datetime import datetime, timezone, timedelta
import uuid
import secrets
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.serialization import load_pem_private_key, load_pem_public_key
import base64
import binascii
from cryptography import x509

load_dotenv()

AUTH_URL = "https://testmpi.3dsecure.az/cgi-bin/cgi_link"
TEST_MODE = True

TERMINAL_ID = os.getenv("TEST_TERMINAL") or "null"

AZERICARD_API_PRIVATE_KEY = os.getenv("AZERICARD_API_PRIVATE_KEY") or "null"
AZERICARD_API_PUBLIC_KEY = os.getenv("AZERICARD_API_PUBLIC_KEY") or "null"


class AuthConfig(BaseModel):
    private_key_path: str
    public_key_path: str
    mpi_public_key_path: str = ""

auth_config = AuthConfig(
    private_key_path=os.getenv("PRIVATE_KEY_PATH") or "",
    public_key_path=os.getenv("PUBLIC_KEY_PATH") or "",
    mpi_public_key_path=os.getenv("MPI_PUBLIC_KEY_PATH") or "",
)
# PAN	4127208106517948
# EXP_MONTH	06
# EXP_YEAR	30
# CVV	671
# SMS OTP	1111
    
class CardInfo(BaseModel):
    PAN: str
    EXP_MONTH: str
    EXP_YEAR: str
    CVV: str
    SMS_OTP: str

    def to_dict(self):
        return {
            "PAN": self.PAN,
            "EXP_MONTH": self.EXP_MONTH,
            "EXP_YEAR": self.EXP_YEAR,
            "CVV": self.CVV,
            "SMS_OTP": self.SMS_OTP
        }
    
    def default_values(self):
        return {
            "PAN": "4127208106517948",
            "EXP_MONTH": "06",
            "EXP_YEAR": "30",
            "CVV": "671",
            "SMS_OTP": "1111"
        }

# Example of M_INFO encoded in base64
#    "M_INFO"="ewoiYnJvd3NlclNjcmVlbkhlaWdodCI6IjE5MjAiLAoiY
# nJvd3NlclNjcmVlbldpZHRoIjoiMTA4MCIs
# CiJicm93c2VyVFoiOiIwIiw
# KIm1vYmlsZVBob25lIiA6ey AiY2MiOiI5OTQiLCAic3Vic2NyaWJlciI6IjU1Nzc3Nzc3Nzc3IiB9
# Cn0=",
#    "mobilePhone": {
#        "cc": "994",
#        "subscriber": "5077777777"
#    }

def default_m_info():
    return f"""{{
"browserScreenHeight": "1920",
"browserScreenWidth": "1080",
"browserTZ": "0",
"mobilePhone": {{"cc": "994", "subscriber": "5077777777"}}
    }}"""

def encode_m_info(m_info: str):
    return base64.b64encode(m_info.encode()).decode("utf-8")

def prepare_m_info(bSH=1920, bSW=1080, bTZ=0, subscriber="5077777777", cc="994"):
    m_info_str = f"""{{
    "browserScreenHeight":"{bSH}",
    "browserScreenWidth":"{bSW}",
    "browserTZ":"{bTZ}",
    "mobilePhone" :{{"cc": "{cc}", "subscriber": "{subscriber}"}}
}}"""
    # For displaying in HTML: escape " and print pretty json
    #escaped_json = m_info_str.replace('"', '&quot;')
    #print(m_info_str) # pretty json
    # Base64 encode the ORIGINAL (unescaped) JSON
    base64_encoded = base64.b64encode(m_info_str.encode()).decode()

    return base64_encoded
    #return {
    #    "pretty_json_html": m_info_str,
    #    "M_INFO": f'{base64_encoded}'
    #}
    
class M_INFO(BaseModel):
    browserScreenHeight: int
    browserScreenWidth: int
    browserTZ: int
    mobilePhone: dict

    def to_dict(self):
        return {
            "browserScreenHeight": self.browserScreenHeight,
            "browserScreenWidth": self.browserScreenWidth,
            "browserTZ": self.browserTZ,
            "mobilePhone": self.mobilePhone
        }
    
    def default_values(self):
        return f"""{{
        "browserScreenHeight": "1920",
        "browserScreenWidth": "1080",
        "browserTZ": "0",
        "mobilePhone": {{"cc": "994", "subscriber": "5077777777"}}
        }}"""

class PaymentReversal(BaseModel):
    """
    TRTYPE=22 reversal (server-to-server).

    MAC rule:
      if value not empty -> "{byte_len}{value}"
      else -> "-" (NO length)

    IMPORTANT: MAC field order must match bank doc.
    This order is the one you currently use in your reversal draft:
      AMOUNT, CURRENCY, ORDER, RRN, INT_REF, TERMINAL, TRTYPE, TIMESTAMP, NONCE
    """

    AMOUNT: str = Field(default="")
    CURRENCY: str = Field(default="AZN")
    ORDER: str = Field(default="")
    RRN: str = Field(default="")
    INT_REF: str = Field(default="")
    TERMINAL: str = Field(default="")

    TRTYPE: str = Field(default="22")
    TIMESTAMP: str = Field(default_factory=lambda: datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S"))
    NONCE: str = Field(default_factory=lambda: secrets.token_hex(8))
    P_SIGN: str = Field(default="")

    def _mac_order(self):
        return ["AMOUNT", "CURRENCY", "TERMINAL", "TRTYPE", "ORDER", "RRN", "INT_REF"]
        #return ["AMOUNT", "CURRENCY", "ORDER", "RRN", "INT_REF", "TERMINAL", "TRTYPE", "TIMESTAMP", "NONCE"]

    def build_mac_string(self) -> str:
        mac = ""
        print("\n[REV22][DBG] ---- Building MAC ----")
        for key in self._mac_order():
            value = getattr(self, key, None)
            if value is not None and value != "":
                if key == "CURRENCY":
                    value_str = "AZN"
                value_str = str(value)
                value_len = len(value_str.encode("utf-8"))
                part = f"{value_len}{value_str}"
                mac += part
                print(f"[REV22][DBG] {key}: value='{value_str}' byte_len={value_len} -> append '{part}'")
            else:
                mac += "-"
                print(f"[REV22][DBG] {key}: value is EMPTY/MISSING -> append '-'")
        print(f"[REV22][DBG] FINAL MAC STRING: {mac}")
        print(f"[REV22][DBG] FINAL MAC HEX: {mac.encode('utf-8').hex()}")
        return mac

    def _read_private_key(self, private_key_path: str):
        print("\n[REV22][DBG] ---- Loading PRIVATE KEY ----")
        print(f"[REV22][DBG] private_key_path: {private_key_path}")
        with open(private_key_path, "rb") as f:
            pem_data = f.read()
        head = pem_data[:80].decode("utf-8", errors="replace")
        print(f"[REV22][DBG] private key head: {head!r}")
        print(f"[REV22][DBG] private key size: {len(pem_data)} bytes")
        return load_pem_private_key(pem_data, password=None)

    def sign(self, private_key_path: str) -> str:
        mac = self.build_mac_string()
        mac_bytes = mac.encode("utf-8")

        private_key = self._read_private_key(private_key_path)

        print("\n[REV22][DBG] ---- Signing (PKCS1v15 + SHA256) ----")
        signature = private_key.sign(
            mac_bytes,
            padding.PKCS1v15(),
            hashes.SHA256()
        )
        psign_hex = binascii.hexlify(signature).decode("utf-8").lower()
        self.P_SIGN = psign_hex

        print(f"[REV22][DBG] signature bytes len: {len(signature)}")
        print(f"[REV22][DBG] P_SIGN hex len: {len(psign_hex)}")
        print(f"[REV22][DBG] P_SIGN start: {psign_hex[:32]}")
        print(f"[REV22][DBG] P_SIGN end  : {psign_hex[-32:]}")
        return psign_hex

    def to_form(self) -> dict:
        return {
            "AMOUNT": self.AMOUNT,
            "CURRENCY": self.CURRENCY,
            "ORDER": self.ORDER,
            "RRN": self.RRN,
            "INT_REF": self.INT_REF,
            "TERMINAL": self.TERMINAL,
            "TRTYPE": self.TRTYPE,
            "TIMESTAMP": self.TIMESTAMP,
            "NONCE": self.NONCE,
            "P_SIGN": self.P_SIGN,
        }

_CALLBACK_MAC_KEYS = ["AMOUNT", "TERMINAL", "APPROVAL", "RRN", "INT_REF"]


class PaymentCallback(BaseModel):
    TERMINAL: str = Field(default="")
    TRTYPE: str = Field(default="")
    ORDER: str = Field(default="")
    AMOUNT: str = Field(default="")
    CURRENCY: str = Field(default="")
    ACTION: str = Field(default="")
    RC: str = Field(default="")
    TIMESTAMP: str = Field(default="")
    NONCE: str = Field(default="")
    P_SIGN: str = Field(default="")
    APPROVAL: str = Field(default="")
    RRN: str = Field(default="")
    INT_REF: str = Field(default="")
    EMAIL: str = Field(default="")
    MASKED_CARD: str = Field(default="")
    LANG: str = Field(default="en")

    def build_mac_string(self) -> str:
        mac = ""
        print("\n[DBG] ---- Building MAC ----")
        for key in _CALLBACK_MAC_KEYS:
            value = getattr(self, key, None)
            if value is not None and value != "":
                value_str = str(value)
                value_len = len(value_str.encode("utf-8"))
                part = f"{value_len}{value_str}"
                mac += part
                print(f"[DBG] {key}: value='{value_str}' byte_len={value_len} -> append '{part}'")
            else:
                mac += "-"
                print(f"[DBG] {key}: value is EMPTY/MISSING -> append '-'")
        print(f"[DBG] FINAL MAC STRING: {mac}")
        print(f"[DBG] FINAL MAC BYTES (hex): {mac.encode('utf-8').hex()}")
        return mac

    @staticmethod
    def _sha256_hex(data: bytes) -> str:
        h = hashes.Hash(hashes.SHA256())
        h.update(data)
        return h.finalize().hex()

    @classmethod
    def _load_public_key_debug(cls, pem_path: str = auth_config.mpi_public_key_path):
        print("\n[DBG] ---- Loading public key ----")
        print(f"[DBG] mpi_public_key_path: {pem_path}")

        with open(pem_path, "rb") as f:
            pem_data = f.read()

        head = pem_data[:80].decode("utf-8", errors="replace")
        print(f"[DBG] pem head: {head!r}")
        print(f"[DBG] pem size: {len(pem_data)} bytes")
        print(f"[DBG] pem sha256: {cls._sha256_hex(pem_data)}")

        if b"BEGIN CERTIFICATE" in pem_data:
            print("[DBG] Detected CERTIFICATE PEM")
            cert = x509.load_pem_x509_certificate(pem_data)
            pub = cert.public_key()
        else:
            print("[DBG] Detected PUBLIC KEY PEM (or other), using load_pem_public_key")
            pub = serialization.load_pem_public_key(pem_data)

        pub_der = pub.public_bytes(
            encoding=serialization.Encoding.DER,
            format=serialization.PublicFormat.SubjectPublicKeyInfo
        )
        print(f"[DBG] public key DER size: {len(pub_der)} bytes")
        print(f"[DBG] public key DER sha256: {cls._sha256_hex(pub_der)}")
        print(f"[DBG] public key type: {type(pub)}")
        return pub

    def verify_with_key_path(self, mpi_public_key_path: str = auth_config.mpi_public_key_path) -> bool:
        print("\n================= VERIFY START =================")
        print(f"[DBG] P_SIGN hex length: {len(self.P_SIGN)}")
        print(f"[DBG] P_SIGN startswith: {self.P_SIGN[:32]}")
        print(f"[DBG] P_SIGN endswith  : {self.P_SIGN[-32:]}")

        mac = self.build_mac_string()
        mac_bytes = mac.encode("utf-8")

        try:
            signature = bytes.fromhex(self.P_SIGN)
            print(f"[DBG] signature bytes length: {len(signature)}")
            print(f"[DBG] signature bytes (first 16 hex): {signature[:16].hex()}")
            print(f"[DBG] signature bytes (last  16 hex): {signature[-16:].hex()}")
        except ValueError as e:
            print(f"[DBG] ERROR: P_SIGN is not valid hex: {e}")
            print("================= VERIFY END (FAIL) =================\n")
            return False

        try:
            public_key = self._load_public_key_debug(mpi_public_key_path)
        except Exception as e:
            print(f"[DBG] ERROR: failed to load public key: {type(e).__name__}: {e}")
            print("================= VERIFY END (FAIL) =================\n")
            return False

        print("\n[DBG] ---- cryptography.verify() ----")
        print(f"[DBG] mac_bytes len: {len(mac_bytes)}")
        print(f"[DBG] mac_bytes hex: {mac_bytes.hex()}")

        try:
            public_key.verify(
                signature,
                mac_bytes,
                padding.PKCS1v15(),
                hashes.SHA256(),
            )
            print("[DBG] VERIFY RESULT: VALID ✅")
            print("================= VERIFY END (OK) =================\n")
            return True
        except InvalidSignature:
            print("[DBG] VERIFY RESULT: INVALID SIGNATURE ❌")
            print("================= VERIFY END (FAIL) =================\n")
            return False
        except Exception as e:
            print(f"[DBG] VERIFY ERROR: {type(e).__name__}: {e}")
            print("================= VERIFY END (FAIL) =================\n")
            return False



class PaymentConfig(BaseModel):
    private_key_path: str = auth_config.private_key_path
    public_key_path: str = auth_config.public_key_path
    amount: str = "11.48"
    currency: str = "AZN"
    order_id: str = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")#"9"
    desc: str = "Test"
    merchant_name: str = "bakvista.com"
    merchant_url: str = "http://162.55.61.229"
    terminal: str = TERMINAL_ID
    email: str = "info@bakvista.az"
    trtype: str = "1" # That is the type of operation, 1 - Authorization and checkout, 0 - Authorization  block amount	
    country: str = "AZ"
    merch_gmt: str = "+4"
    backref: str = "http://162.55.61.229:8000/api/callback" 
    timestamp: str = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")#.astimezone(timezone(timedelta(hours=4))).strftime("%Y%m%d%H%M%S")
    nonce: str = secrets.token_hex(8)  # 16 hex chars (8 bytes) - matches working PHP implementation
    lang: str = "en"  # CRITICAL: lowercase 'az' is language code (ISO 639-1), 'AZ' is country code!
    MAC: str = ""
    P_SIGN: str = ""
    name: str = "Test Testov"
    m_info: str = prepare_m_info()#"#encode_m_info(default_m_info())

    def model_post_init(self, __context):   
        # Build MAC and signature AFTER object is fully created
        self.MAC = self.build_mac_string()
        print(f"M_INFO: {self.m_info}")
        print(f"MAC: {self.MAC}")
        self.P_SIGN = self.sign()
        print(f"P_SIGN: {self.P_SIGN}")

    def read_private_key(self):
        with open(auth_config.private_key_path, "rb") as key_file:
            private_key = load_pem_private_key(key_file.read(), password=None)
        return private_key

    def read_public_key(self):
        with open(auth_config.public_key_path, "rb") as key_file:
            public_key = load_pem_public_key(key_file.read())
        return public_key

    def sign(self):
        mac = self.build_mac_string()
        private_key = self.read_private_key()

        signature = private_key.sign(
            mac.encode("utf-8"),
            padding.PKCS1v15(),
            hashes.SHA256()
        )

        p_sign_hex = binascii.hexlify(signature).decode("utf-8").lower()
        self.P_SIGN = p_sign_hex
        return p_sign_hex

    def verify(self):
        public_key = self.read_public_key()
        signature = bytes.fromhex(p_sign_hex)
        mac = self.build_mac_string()
        try:
            public_key.verify(
                signature,
                mac.encode("utf-8"),
                padding.PKCS1v15(),
                hashes.SHA256()
            )
            return True
        except Exception:
            return False
    
    def build_mac_string(self):
        # CRITICAL: Use byte length (encode to UTF-8 then get length) as per Azericard PHP implementation
        amount_bytes = len(self.amount.encode('utf-8'))
        currency_bytes = len(self.currency.encode('utf-8'))
        terminal_bytes = len(self.terminal.encode('utf-8'))
        trtype_bytes = len(self.trtype.encode('utf-8'))
        timestamp_bytes = len(self.timestamp.encode('utf-8'))
        nonce_bytes = len(self.nonce.encode('utf-8'))
        merchant_url_bytes = len(self.merchant_url.encode('utf-8'))
        
        if self.trtype == "1" or self.trtype == "0":
            to_sign = f"{amount_bytes}{self.amount}{currency_bytes}{self.currency}{terminal_bytes}{self.terminal}{trtype_bytes}{self.trtype}{timestamp_bytes}{self.timestamp}{nonce_bytes}{self.nonce}{merchant_url_bytes}{self.merchant_url}"
            print(f"To sign: {to_sign}")
            self.MAC = to_sign
            #self.P_SIGN = hashlib.sha256(to_sign.encode("utf-8")).hexdigest()
        elif self.trtype == "21" or self.trtype == "22" or self.trtype == "24":
            to_sign = f"{amount_bytes}{self.amount}{terminal_bytes}{self.terminal}{approval_bytes}{self.approval}{rrn_bytes}{self.rrn}{int_ref_bytes}{self.int_ref}"
            print(f"To sign: {to_sign}")
            self.MAC = to_sign
            #self.P_SIGN = hashlib.sha256(to_sign.encode("utf-8")).hexdigest()
        else:
            raise ValueError(f"Invalid trtype: {self.trtype}")
        
        return self.MAC

    def print_payment_config(self):
        # need to print the payment config in a pretty format
        print(json.dumps(self.to_dict(), indent=4))
        
    def print_terminal(self):
        print(self.terminal)
    
    def print_to_sign(self):
        print(self.calculate_to_sign())

    def print_m_info(self):
        print(f"M_INFO: {self.m_info}")
        print(f"M_INFO Base64: {encode_m_info(self.m_info)}")

    def to_dict(self):
        return {
            "amount": self.amount,
            "currency": self.currency,
            "order_id": self.order_id,
            "desc": self.desc,
            "merchant_name": self.merchant_name,
            "merchant_url": self.merchant_url,
            "terminal": self.terminal,
            "email": self.email,
            "trtype": self.trtype,
            "country": self.country,
            "merch_gmt": self.merch_gmt,
            "backref": self.backref,
            "timestamp": self.timestamp,
            "nonce": self.nonce,
            "lang": self.lang,
            "P_SIGN": self.P_SIGN,
            "name": self.name,
            "M_INFO": self.m_info, #encode_m_info(self.m_info),
        }


payment_config = PaymentConfig()

if __name__ == "__main__":
    print(prepare_m_info())